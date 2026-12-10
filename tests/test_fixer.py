"""Fixer loop with a fake generator and a fake measure; the sandbox runs for real.

The fake measure reads the beat's first sample as a code for which devices pass:
0.3 -> everything passes, 0.1 -> only the car fails, 0.2 -> only the phone fails,
anything else (e.g. the original, 0.05) -> phone and car fail. The fake fixes only touch
that first sample, so the do-no-harm guardrail sees the beat intact.
"""

import asyncio

import numpy as np
import pytest

from agents import fixer, progress
from agents.fixer import FixPlan
from contracts import Finding, Measurement, Threshold, WindowValue

SR = 8000


def make_beat() -> np.ndarray:
    """2 s of rhythm: a 60 Hz "808" and noise "hats", pulsing 4 times a second."""
    t = np.arange(SR * 2) / SR
    pulse = (np.sin(2 * np.pi * 4 * t) > 0).astype(np.float32)
    noise = np.random.default_rng(0).standard_normal(len(t))
    mono = pulse * (0.4 * np.sin(2 * np.pi * 60 * t) + 0.05 * noise)
    beat = np.stack([mono, mono], axis=1).astype(np.float32)
    beat[0] = 0.05  # the fake measure's "original" code
    return beat


BEAT = make_beat()
FINDINGS = [
    Finding(
        device="phone",
        start_s=0,
        end_s=2,
        metric="808_energy_survival",
        value=-30,
        threshold=-20,
        severity="high",
        description="808 vanishes on the phone speaker",
    )
]


def set_to(level: float) -> FixPlan:
    code = f"def process(audio, sr):\n    audio[0] = {level}\n    return audio\n"
    return FixPlan(recipe=[f"set everything to {level}"], code=code)


# Passes every fake device check (first sample 0.3) but deletes the beat.
SILENCE = FixPlan(
    recipe=["mute"],
    code="import numpy as np\ndef process(audio, sr):\n    out = np.zeros_like(audio)\n"
    "    out[0] = 0.3\n    return out\n",
)
BROKEN = FixPlan(recipe=["broken"], code="def process(audio, sr):\n    return audio.nope()\n")


def fake_measure(device, audio, sr):
    code = round(float(audio[0, 0]), 2)
    fails = {0.3: set(), 0.1: {"car"}, 0.2: {"phone"}}.get(code, {"phone", "car"})
    value = -30.0 if device in fails else 0.0
    th = Threshold(metric=f"{device}_m", unit="dB", limit=-20, direction="min")
    windows = [WindowValue(start_s=0, end_s=2, value=value)]
    return [Measurement(device=device, threshold=th, windows=windows)]


@pytest.fixture
def generator(monkeypatch):
    """Answers each round with the next plan in `generator.plans`; records every prompt."""

    class Fake:
        def __init__(self):
            self.plans: list[FixPlan] = []
            self.prompts: list[str] = []

        async def __call__(self, system, prompt, schema):
            self.prompts.append(prompt)
            return self.plans[len(self.prompts) - 1]

    fake = Fake()
    monkeypatch.setattr("agents.fixer.structured", fake)
    monkeypatch.setattr("agents.fixer.measure", fake_measure)
    monkeypatch.setattr("agents.fixer.MAX_ROUNDS", 3)
    return fake


def run(note=None):
    return asyncio.run(fixer.fix(BEAT, SR, FINDINGS, note=note))


def test_stops_at_the_first_version_that_passes_everywhere(generator):
    generator.plans = [set_to(0.3), set_to(0.1)]
    [(option, audio)] = run()
    assert option.passes_everywhere and option.tradeoff is None
    assert option.recipe == ["set everything to 0.3"]
    assert float(audio[0, 0]) == pytest.approx(0.3)
    assert len(generator.prompts) == 1


def test_code_errors_go_back_to_the_generator(generator):
    generator.plans = [BROKEN, set_to(0.3)]
    [(option, _)] = run()
    assert option.passes_everywhere
    assert "AttributeError" in generator.prompts[1]


def test_retest_failures_go_back_to_the_generator(generator):
    generator.plans = [set_to(0.1), set_to(0.3)]
    run()
    assert "car car_m: FAILS" in generator.prompts[1]
    assert "phone phone_m: passes" in generator.prompts[1]


def test_no_convergence_gives_two_options_that_fail_differently(generator):
    generator.plans = [set_to(0.1), set_to(0.05), set_to(0.2)]
    options = run()
    assert len(options) == 2
    (a, _), (b, _) = options
    assert {m.device for m in a.retest if not m.passed} != {
        m.device for m in b.retest if not m.passed
    }
    assert all(o.tradeoff and "Still fails" in o.tradeoff for o, _ in options)
    assert [a.version_id, b.version_id] == ["v1", "v2"]


def test_every_round_broken_returns_the_original_untouched(generator):
    generator.plans = [BROKEN] * 3
    [(option, audio)] = run()
    np.testing.assert_array_equal(audio, BEAT)
    assert "no attempt produced a usable fix" in option.recipe[0]
    assert "AttributeError" in option.tradeoff


def test_the_producer_note_reaches_the_generator(generator):
    generator.plans = [set_to(0.3)]
    run(note="too distorted")
    assert '"too distorted"' in generator.prompts[0]


def test_rejected_recipe_and_note_come_first_in_the_prompt(generator):
    generator.plans = [set_to(0.3)]
    feedback = [(["saturate the 808, drive 12"], "the kick sounds like it's clipping")]
    asyncio.run(fixer.fix(BEAT, SR, FINDINGS, feedback=feedback))
    prompt = generator.prompts[0]
    assert prompt.startswith("THE PRODUCER LISTENED")
    assert "saturate the 808, drive 12" in prompt
    assert "the kick sounds like it's clipping" in prompt
    assert prompt.index("clipping") < prompt.index("Problems found on the original beat")


def test_never_modifies_the_input(generator):
    generator.plans = [set_to(0.3)]
    before = BEAT.copy()
    run()
    np.testing.assert_array_equal(BEAT, before)


def test_a_fix_that_destroys_the_beat_is_rejected_and_explained(generator):
    generator.plans = [SILENCE, set_to(0.3)]
    [(option, audio)] = run()
    assert option.recipe == ["set everything to 0.3"]
    assert "do-no-harm check failed" in generator.prompts[1]
    assert np.abs(audio[1:]).max() > 0.1  # the beat is still there


def test_only_destructive_fixes_returns_the_original(generator):
    generator.plans = [SILENCE] * 3
    [(option, audio)] = run()
    np.testing.assert_array_equal(audio, BEAT)
    assert "do-no-harm" in option.tradeoff


def test_reports_each_round_to_whoever_listens(generator):
    generator.plans = [BROKEN, set_to(0.1), set_to(0.3)]
    events = []
    with progress.reporting(events.append):
        run()
    rounds = [e for e in events if e.get("stage") == "writing"]
    checked = [e for e in events if e.get("stage") == "checked"]
    assert [e["round"] for e in rounds] == [1, 2, 3]
    assert all(e["max_rounds"] == 3 for e in rounds)
    assert [(e["outcome"], e["failing"]) for e in checked] == [
        ("error", []),
        ("fails", ["car"]),
        ("passed", []),
    ]


def test_reporting_is_off_by_default(generator):
    generator.plans = [set_to(0.3)]
    run()  # no listener: report() must be a no-op


def test_at_strength_blends_between_original_and_fix():
    original = np.full((4, 2), 0.1, np.float32)
    fixed = np.full((4, 2), 0.3, np.float32)
    assert np.allclose(fixer.at_strength(original, fixed, 0.5), 0.2)
    assert fixer.at_strength(original, fixed, 1.0) is fixed
    assert np.allclose(fixer.at_strength(original, fixed, 2.0), 0.5)
    loud = fixer.at_strength(original, np.full((4, 2), 0.9, np.float32), 2.0)
    assert np.max(np.abs(loud)) <= 0.98 + 1e-6  # never clips


def test_dial_in_picks_the_gentlest_strength_that_passes(monkeypatch):
    original = np.zeros((10, 2), np.float32)
    fixed = np.full((10, 2), 0.1, np.float32)

    async def fake_measure_all(audio, sr):  # passes once the fix is at >= 1.25x
        ok = float(audio[0, 0]) >= 0.124
        th = Threshold(metric="m", unit="dB", limit=0, direction="min")
        return [
            Measurement(
                device="phone",
                threshold=th,
                windows=[WindowValue(start_s=0, end_s=1, value=1.0 if ok else -1.0)],
            )
        ]

    monkeypatch.setattr(fixer, "measure_all", fake_measure_all)
    monkeypatch.setattr(fixer, "damage", lambda *a: [])
    k, audio, retest = asyncio.run(fixer.dial_in(original, SR, fixed, None))
    assert k == 1.25 and np.allclose(audio, 0.125) and retest[0].passed
