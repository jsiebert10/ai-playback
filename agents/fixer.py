"""Fixer (issue #8): fix-and-retest loop across all 3 devices. Generator/Critic.

Generator: the LLM plans one set of changes meant to pass on every device and writes it as
audio code (process(audio, sr) -> audio) plus a recipe in producer terms.
Critic: deterministic. The code runs in the sandbox on the ORIGINAL beat, a do-no-harm
guardrail checks the beat survived (agents/guardrails.py), then every device is measured
again. Whatever still fails (or the code's error, or the damage) goes back to the generator.

Stops as soon as one version passes everywhere, or after MAX_ROUNDS. If nothing passes, it
returns the two best versions that fail in different ways, each with its tradeoff spelled out.
"""

import asyncio
import logging
import os
from dataclasses import dataclass

import numpy as np
from pydantic import BaseModel, Field

from agents import progress
from agents.guardrails import damage, headroom
from agents.llm import structured
from contracts import DEVICES, Finding, FixOption, Measurement
from sandbox import run_fix
from sim import measure
from sim.measure import phone_808_level

log = logging.getLogger(__name__)

MAX_ROUNDS = int(os.getenv("FIXER_MAX_ROUNDS", "4"))
SANDBOX_TIMEOUT_S = float(os.getenv("FIXER_SANDBOX_TIMEOUT_S", "60"))
# A fix may not make the 808 quieter on the phone, even if the phone still passes: cutting lows
# for the car thins a sub-heavy 808 that was already borderline to the ear.
MAX_PHONE_808_DROP_DB = 1.0
# The generator picks the kind of fix; code dials in the amount, like a wet/dry knob. The fix is
# tried at these strengths (blend of original and fixed) and the gentlest one that passes every
# device without harm wins. Above 2x an EQ cut would start to invert the band, so stop there.
STRENGTHS = (0.5, 0.75, 1.0, 1.25, 1.5, 2.0)

# What each metric means, so the generator knows what to change. Unknown metrics still work,
# the model just gets less help. Source: docs/AUDIO_INTEGRATION.md (audio workstream).
METRIC_HELP = {
    "808_energy_survival": "phone: bass level (70-250 Hz) vs everything else the phone plays; "
    "higher is better. The phone high-passes at 200 Hz, so a pure sub 808 disappears.",
    "808_note_survival": "phone: how much of the beat's own 808 the phone still plays (its "
    "harmonics on the phone vs the 808 note itself); higher is better. A clean sub has no "
    "harmonics above ~200 Hz and vanishes: band-limited saturation adds them.",
    "harsh_peak_3_6khz": "earbuds: loudest 3-6 kHz band vs the 1-2 kHz level; lower is better.",
    "low_end_over_kick": "car: 40-80 Hz vs 200 Hz-2 kHz; lower is better.",
}

SYSTEM = """You are a mixing engineer fixing a reggaeton or trap beat so it translates to the three
devices an artist will first play it on: phone speaker, earbuds and car.

Write Python that defines exactly:

    def process(audio, sr):
        # audio: np.ndarray float32, shape (n_samples, 2), values in [-1, 1]; sr: int
        return fixed  # same shape, float32, finite, peak <= 1.0

Rules:
- Available: numpy (as np), scipy (scipy.signal etc.), pyloudnorm. No files, no network.
- Your code always receives the ORIGINAL beat, so write the whole chain every time.
- Change as little as possible: fix what fails without breaking devices that already pass.
- Never remove or replace musical content: no deleting the 808 or the sub, no silence, no new
  sounds. Your output is compared with the original and rejected if a band or the rhythm is
  gone, even when every device check passes.
- Whenever you cut or shelve the low end, also add light band-limited saturation to the 808
  (harmonics above ~200 Hz) so it stays audible on the phone. The 808 may not get quieter on
  the phone than in the original; a version that does is rejected.
- To bring an 808 back on the phone: low-pass the source around 150 Hz, saturate it with
  enough drive to make clear harmonics (tanh drive 6-10), band-pass them to ~200-1200 Hz and
  blend them in so they are clearly audible. Make the effect clearly strong enough: the app
  then dials the blend down to the gentlest amount that passes every device, and rejects any
  version where a band that was already strong rises more than 7 dB (that crunches the kick
  and sounds like clipping).
- If the producer left notes, they come first: change what they asked for. A version that
  ignores a note is wrong even if every check passes.
- Prefer musical, targeted moves (band-limited saturation for phone translation, narrow EQ
  cuts) over global ones.
- End with a safety gain so the peak stays at or below 0.98.
- recipe: 2-5 short steps in producer terms, e.g. "saturate the 808 above 200 Hz, low drive",
  "-3 dB at 4.5 kHz on the hats bus", "-2 dB shelf below 80 Hz on the 808".
- Be honest about why each step is there. Only say a step fixes a device that FAILS on the
  original. A step that protects a device that already passes says so, e.g. "+2 dB at 180 Hz
  to keep the 808 audible on phone after the low cut". No hype words like "dramatically"."""


class FixPlan(BaseModel):
    """The generator's structured output."""

    recipe: list[str] = Field(description="2-5 steps in producer terms")
    code: str = Field(description="Python source defining process(audio, sr)")


@dataclass
class Attempt:
    plan: FixPlan
    audio: np.ndarray | None = None
    retest: list[Measurement] | None = None
    error: str | None = None
    room: str | None = None  # how much the strong bands rose vs the overdone limit

    @property
    def failing(self) -> list[Measurement]:
        return [m for m in self.retest or [] if not m.passed]

    @property
    def score(self) -> tuple[int, float]:
        """Lower is better: number of failing metrics, then total dB past the limits."""
        return len(self.failing), sum(excess(m) for m in self.failing)


def excess(m: Measurement) -> float:
    """How many dB the worst window is past the limit (0 if it passes)."""
    th = m.threshold
    gaps = [
        (th.limit - w.value) if th.direction == "min" else (w.value - th.limit) for w in m.windows
    ]
    return max([0.0, *gaps])


def describe(m: Measurement) -> str:
    th = m.threshold
    rule = ">=" if th.direction == "min" else "<="
    if m.passed:
        return f"{m.device} {m.metric}: passes ({rule} {th.limit:g} {th.unit})"
    spans = ", ".join(f"{w.start_s:g}-{w.end_s:g}s" for w in m.failing_windows[:6])
    return (
        f"{m.device} {m.metric}: FAILS, needs {rule} {th.limit:g} {th.unit}, "
        f"{excess(m):.1f} dB past the limit at worst ({spans})"
    )


Feedback = tuple[list[str], str]  # (recipe of a version the producer rejected, their note)


def build_prompt(
    findings: list[Finding],
    before: list[Measurement],
    attempts: list[Attempt],
    feedback: list[Feedback],
) -> str:
    metrics = sorted({m.metric for m in before})
    parts = []
    if feedback:
        parts += [
            "THE PRODUCER LISTENED AND REJECTED EARLIER VERSIONS. Their notes come first: change",
            "what they ask for, while still passing every device.",
            *(
                f"- Rejected version: {'; '.join(recipe) or '(recipe unknown)'}\n"
                f'  Producer\'s note: "{note}"'
                for recipe, note in feedback
            ),
            "",
        ]
    parts += [
        "Problems found on the original beat:",
        *(
            f"- {f.device}, {f.start_s:g}-{f.end_s:g}s: {f.description} "
            f"({f.metric} = {f.value:.1f}, limit {f.threshold:g})"
            for f in findings
        ),
        "",
        "Every check on the original beat:",
        *(f"- {describe(m)}" for m in before),
        "",
        "What the metrics mean:",
        *(f"- {name}: {METRIC_HELP.get(name, 'no description')}" for name in metrics),
    ]
    for i, a in enumerate(attempts, 1):
        parts += [
            "",
            f"Attempt {i}:",
            "Recipe: " + "; ".join(a.plan.recipe),
            "```python",
            a.plan.code,
            "```",
        ]
        if a.error:
            parts.append(f"It was rejected:\n{a.error}")
        else:
            parts.append("Re-test after it:")
            parts += [f"- {describe(m)}" for m in a.retest or []]
            if a.room:
                parts.append(a.room)
    if attempts:
        parts += ["", "Write a new version that fixes what still fails. Keep what worked."]
    return "\n".join(parts)


async def measure_all(audio: np.ndarray, sr: int) -> list[Measurement]:
    per_device = await asyncio.gather(*(asyncio.to_thread(measure, d, audio, sr) for d in DEVICES))
    return [m for ms in per_device for m in ms]


def at_strength(original: np.ndarray, fixed: np.ndarray, k: float) -> np.ndarray:
    """The fix at k times its strength: original + k * (fixed - original), peak kept <= 0.98."""
    if k == 1.0:
        return fixed
    out = original.astype(np.float64) + k * (fixed.astype(np.float64) - original)
    peak = float(np.max(np.abs(out)))
    if peak > 0.98:
        out *= 0.98 / peak
    return out.astype(np.float32)


async def dial_in(
    audio: np.ndarray, sr: int, fixed: np.ndarray, phone_808_before: float | None
) -> tuple[float, np.ndarray, list[Measurement]] | None:
    """The gentlest strength of the fix that passes every device without harm, or None."""
    for k in STRENGTHS:
        candidate = await asyncio.to_thread(at_strength, audio, fixed, k)
        if await asyncio.to_thread(damage, audio, candidate, sr):
            continue
        drop = await asyncio.to_thread(phone_808_drop, phone_808_before, candidate, sr)
        if drop > MAX_PHONE_808_DROP_DB:
            continue
        retest = await measure_all(candidate, sr)
        if all(m.passed for m in retest):
            return k, candidate, retest
    return None


def phone_808_drop(before_level: float | None, audio: np.ndarray, sr: int) -> float:
    """How many dB quieter the 808 comes out of the phone after the fix (0 if not measurable)."""
    after = phone_808_level(audio, sr)
    if before_level is None or after is None:
        return 0.0
    return before_level - after


async def run_round(
    audio: np.ndarray, sr: int, prompt: str, phone_808_before: float | None = None
) -> Attempt:
    try:
        plan = await structured(SYSTEM, prompt, FixPlan)
    except Exception as e:
        log.exception("fixer: generator failed")
        return Attempt(plan=FixPlan(recipe=[], code=""), error=f"generator failed: {e}")
    progress.report(stage="testing")
    result = await asyncio.to_thread(run_fix, plan.code, audio, sr, SANDBOX_TIMEOUT_S)
    if not result.ok:
        return Attempt(plan=plan, error=result.error)
    if dialed := await dial_in(audio, sr, result.audio, phone_808_before):
        k, fixed, retest = dialed
        if k != 1.0:
            step = (
                f"Applied at {k:g}x the strength above (set automatically: the gentlest amount "
                "that passes every device)"
            )
            plan = plan.model_copy(update={"recipe": [*plan.recipe, step]})
        room = await asyncio.to_thread(headroom, audio, fixed, sr)
        return Attempt(plan=plan, audio=fixed, retest=retest, room=room)
    if problems := damage(audio, result.audio, sr):
        reasons = "\n".join(f"- {p}" for p in problems)
        return Attempt(
            plan=plan, error=f"do-no-harm check failed, the beat did not survive:\n{reasons}"
        )
    retest = await measure_all(result.audio, sr)
    drop = await asyncio.to_thread(phone_808_drop, phone_808_before, result.audio, sr)
    if drop > MAX_PHONE_808_DROP_DB:
        return Attempt(
            plan=plan,
            error=f"the 808 got {drop:.1f} dB quieter on the phone than in the original. "
            "Keep the low cut, but add band-limited saturation so the 808's harmonics come through.",
        )
    room = await asyncio.to_thread(headroom, audio, result.audio, sr)
    room += (
        f" The app also tried this fix at {min(STRENGTHS):g}x-{max(STRENGTHS):g}x strength and none"
        " passed every device, so change WHAT the fix does, not just how much."
    )
    return Attempt(plan=plan, audio=result.audio, retest=retest, room=room)


def tradeoff_text(a: Attempt) -> str:
    still = "; ".join(describe(m) for m in a.failing)
    passing = sorted({m.device for m in a.retest or []} - {m.device for m in a.failing})
    return f"Still fails: {still}. Passes on: {', '.join(passing) or 'nothing'}."


def pick_tradeoff(ran: list[Attempt]) -> list[Attempt]:
    """The best version, plus the best one that fails in a different way (if any)."""
    ranked = sorted(ran, key=lambda a: a.score)
    best = ranked[0]
    fails = {(m.device, m.metric) for m in best.failing}
    other = next(
        (a for a in ranked[1:] if {(m.device, m.metric) for m in a.failing} != fails), None
    )
    return [best, other] if other else [best]


async def fix(
    audio: np.ndarray,
    sr: int,
    findings: list[Finding],
    note: str | None = None,
    feedback: list[Feedback] | None = None,
) -> list[tuple[FixOption, np.ndarray]]:
    """Fix-and-retest loop. 1 option if it passes everywhere, else up to 2 with a tradeoff.

    `feedback`: every version the producer rejected (its recipe) with their note, oldest first.
    `note` alone (no recipe) is still accepted and added to it.
    """
    feedback = list(feedback or [])
    if note and not any(n == note for _, n in feedback):
        feedback.append(([], note))
    before = await measure_all(audio, sr)
    phone_808 = await asyncio.to_thread(phone_808_level, audio, sr)
    attempts: list[Attempt] = []
    for round_no in range(1, MAX_ROUNDS + 1):
        progress.report(round=round_no, max_rounds=MAX_ROUNDS, stage="writing")
        attempt = await run_round(
            audio, sr, build_prompt(findings, before, attempts, feedback), phone_808
        )
        attempts.append(attempt)
        log.info("fixer round %d: %s", round_no, attempt.error or f"score {attempt.score}")
        progress.report(
            stage="checked",
            outcome="error" if attempt.error else "passed" if not attempt.failing else "fails",
            failing=sorted({m.device for m in attempt.failing}),
        )
        if attempt.retest is not None and not attempt.failing:
            option = FixOption(version_id="v1", recipe=attempt.plan.recipe, retest=attempt.retest)
            return [(option, attempt.audio)]

    ran = [a for a in attempts if a.retest is not None]
    if not ran:  # every round errored or damaged the beat: hand back the original, and say why
        last = attempts[-1].error or "unknown error"
        option = FixOption(
            version_id="v1",
            recipe=["no change: no attempt produced a usable fix"],
            retest=before,
            tradeoff=f"No fix after {MAX_ROUNDS} rounds. Last error: {last[-500:]}",
        )
        return [(option, audio.copy())]

    return [
        (
            FixOption(
                version_id=f"v{i}",
                recipe=a.plan.recipe,
                retest=a.retest,
                tradeoff=tradeoff_text(a),
            ),
            a.audio,
        )
        for i, a in enumerate(pick_tradeoff(ran), 1)
    ]
