"""Deterministic checks and pass@k for the eval (issue #11). Pure functions, no LLM, no I/O.

One run = one case through analyze and fix. A run succeeds end to end when:
  - detection: every expected device got a finding, and no device was flagged without a
    failing measurement behind it
  - fix (only when something was expected): the first option passes on every device and the
    do-no-harm check finds nothing wrong with its audio
For a clean beat, success is simply "no unbacked findings".

Two references, two questions:
  - the flaw label (expected): did the system find the flaw that was injected?
  - the measurements: did the device agents (the LLM) report every measured failure, and only
    those? A flaw can legitimately fail one more device than its label (boomy_low_end on a
    sub-heavy beat also fails the phone's 808_note_survival): that is "collateral", not a false positive.
"""

from collections.abc import Iterable
from dataclasses import dataclass, field
from statistics import mean

from contracts import Device, Finding, FixOption, Measurement


@dataclass
class Detection:
    caught: set[Device]  # expected devices with at least one finding
    missed: set[Device]  # expected devices with none
    collateral: set[Device]  # flagged, not in the label, but the measurement does fail
    false_positives: set[Device]  # flagged with no failing measurement behind it
    measured: set[Device]  # devices whose measurement fails (what the agents should report)
    dropped: set[Device]  # measured failing but not reported (the LLM left it out)

    @property
    def ok(self) -> bool:
        return not self.missed and not self.false_positives


def failing_devices(measurements: Iterable[Measurement]) -> set[Device]:
    return {m.device for m in measurements if not m.passed}


def check_detection(
    findings: Iterable[Finding], expected: Iterable[Device], before: Iterable[Measurement]
) -> Detection:
    expected, flagged = set(expected), {f.device for f in findings}
    measured = failing_devices(before)
    extra = flagged - expected
    return Detection(
        caught=expected & flagged,
        missed=expected - flagged,
        collateral=extra & measured,
        false_positives=extra - measured,
        measured=measured,
        dropped=measured - flagged,
    )


@dataclass
class FixCheck:
    passes_everywhere: bool
    still_failing: set[Device]
    regressions: set[Device]  # passed before the fix, fail after it
    harm: list[str] = field(default_factory=list)  # do-no-harm problems with the fixed audio

    @property
    def ok(self) -> bool:
        return self.passes_everywhere and not self.harm


def check_fix(before: list[Measurement], option: FixOption, harm: list[str]) -> FixCheck:
    """`option` is the first one the fixer returned (the one the screen preselects)."""
    after = failing_devices(option.retest)
    return FixCheck(
        passes_everywhere=option.passes_everywhere,
        still_failing=after,
        regressions=after - failing_devices(before),
        harm=harm,
    )


@dataclass
class RunResult:
    """Everything one run produced, flattened for scoring and for the JSON dump."""

    case: str
    expected: list[str]
    detection_ok: bool
    caught: list[str]
    missed: list[str]
    false_positives: list[str]
    collateral: list[str]
    measured: list[str]
    dropped: list[str]
    fix_attempted: bool
    fix_ok: bool | None  # None when no fix was needed (clean beat)
    still_failing: list[str]
    regressions: list[str]
    harm: list[str]
    error: str | None  # the run crashed (exception text)
    analyze_s: float
    fix_s: float
    rounds: int
    round_outcomes: list[str]  # per fixer round: passed | fails | code_error | harm | llm_error
    llm_calls: int
    llm_failures: int
    tokens_in: int
    tokens_out: int
    cost_usd: float

    @property
    def success(self) -> bool:
        if self.error:
            return False
        return self.detection_ok and (self.fix_ok is not False)


def pass_at_k(successes: list[bool]) -> dict[str, float]:
    """n runs of one case: pass@1 is the mean, pass@n means at least one run worked and
    pass^n means every run worked (capable vs reliable)."""
    n = len(successes)
    return {
        "pass@1": sum(successes) / n,
        f"pass@{n}": float(any(successes)),
        f"pass^{n}": float(all(successes)),
    }


def summarize(runs: list[RunResult]) -> dict:
    """Per-case and overall numbers. Every case must have the same number of runs."""
    by_case: dict[str, list[RunResult]] = {}
    for r in runs:
        by_case.setdefault(r.case, []).append(r)
    k = len(next(iter(by_case.values())))

    cases = {}
    for name, rs in by_case.items():
        fixes = [r for r in rs if r.fix_attempted]
        cases[name] = {
            "expected": rs[0].expected,
            "runs": len(rs),
            "caught": sum(not r.missed and not r.error for r in rs),
            "false_positive_runs": sum(bool(r.false_positives) for r in rs),
            "collateral": sorted({d for r in rs for d in r.collateral}),
            "fixed": sum(bool(r.fix_ok) for r in fixes),
            "fix_runs": len(fixes),
            **pass_at_k([r.success for r in rs]),
            "rounds": _avg(r.rounds for r in fixes),
            "cost_usd": _avg(r.cost_usd for r in rs),
            "seconds": _avg(r.analyze_s + r.fix_s for r in rs),
        }

    flawed = [r for r in runs if r.expected and not r.error]
    expected_total = sum(len(r.expected) for r in flawed)
    fixes = [r for r in runs if r.fix_attempted]
    outcomes = [o for r in fixes for o in r.round_outcomes]
    per_case = list(cases.values())
    overall = {
        "cases": len(cases),
        "runs_per_case": k,
        "runs": len(runs),
        "crashed_runs": sum(bool(r.error) for r in runs),
        "detection_recall": _ratio(sum(len(r.caught) for r in flawed), expected_total),
        "false_positive_rate": _ratio(sum(bool(r.false_positives) for r in runs), len(runs)),
        "agent_reported_measured": _ratio(
            sum(len(r.measured) - len(r.dropped) for r in runs if not r.error),
            sum(len(r.measured) for r in runs if not r.error),
        ),
        "collateral_runs": sum(bool(r.collateral) for r in runs),
        "clean_beats_clean": _ratio(
            sum(not r.false_positives for r in runs if not r.expected),
            sum(not r.expected for r in runs),
        ),
        "fix_rate": _ratio(sum(bool(r.fix_ok) for r in fixes), len(fixes)),
        "fix_regressions": sum(bool(r.regressions) for r in fixes),
        "fix_harm_caught_by_eval": sum(bool(r.harm) for r in fixes),
        "pass@1": mean(c["pass@1"] for c in per_case),
        f"pass@{k}": mean(c[f"pass@{k}"] for c in per_case),
        f"pass^{k}": mean(c[f"pass^{k}"] for c in per_case),
        "rounds_per_fix": _avg(r.rounds for r in fixes),
        "round_outcomes": {o: outcomes.count(o) for o in sorted(set(outcomes))},
        "llm_calls_per_beat": _avg(r.llm_calls for r in runs),
        "llm_failures": sum(r.llm_failures for r in runs),
        "tokens_in_per_beat": _avg(r.tokens_in for r in runs),
        "tokens_out_per_beat": _avg(r.tokens_out for r in runs),
        "cost_usd_per_beat": _avg(r.cost_usd for r in runs),
        "cost_usd_max": max((r.cost_usd for r in runs), default=0.0),
        "cost_usd_total": sum(r.cost_usd for r in runs),
        "analyze_s": _avg(r.analyze_s for r in runs),
        "fix_s": _avg(r.fix_s for r in fixes),
        "fix_s_max": max((r.fix_s for r in fixes), default=0.0),
    }
    return {"overall": overall, "cases": cases}


def to_markdown(summary: dict) -> str:
    """Short report: the three pass metrics first, then what DESIGN.md cites. The JSON has the rest."""
    o, k = summary["overall"], summary["overall"]["runs_per_case"]
    lines = [
        f"## Eval: {o['cases']} cases x {k} runs ({o['runs']} runs, {o['crashed_runs']} crashed)",
        "",
    ]
    if k > 1:
        lines += [
            f"| pass@1 | pass@{k} | pass^{k} |",
            "|:---:|:---:|:---:|",
            f"| **{_pct(o['pass@1'])}** | **{_pct(o[f'pass@{k}'])}** | **{_pct(o[f'pass^{k}'])}** |",
            f"| a single run works | at least 1 of {k} runs works | all {k} runs work |",
        ]
    else:
        lines.append(f"**pass@1: {_pct(o['pass@1'])}**")
    lines += [
        "",
        (
            "A run works when the flawed device is flagged, nothing unbacked is flagged, and the "
            "approved fix passes on every device without damaging the beat."
        ),
        "",
        "| Detail | Value |",
        "|---|---|",
        f"| Detection recall | {_pct(o['detection_recall'])} |",
        f"| Findings with no measurement behind them | {_pct(o['false_positive_rate'])} |",
        f"| Clean beats left clean | {_pct(o['clean_beats_clean'])} |",
        f"| Fix passes on every device | {_pct(o['fix_rate'])} |",
        f"| Fixes that broke a passing device | {o['fix_regressions']} |",
        f"| Fixer rounds blocked by the do-no-harm guardrail | {o['round_outcomes'].get('harm', 0)} |",
        f"| Cost per beat (mean / max) | ${o['cost_usd_per_beat']:.2f} / ${o['cost_usd_max']:.2f} |",
        f"| Fix time (mean / max) | {o['fix_s']:.0f} s / {o['fix_s_max']:.0f} s |",
        "",
        f"| Case | Flawed device | Fixed | pass@1 | pass@{k} | pass^{k} | Cost |",
        "|---|---|---|---|---|---|---|",
    ]
    for name, c in summary["cases"].items():
        fixed = f"{c['fixed']}/{c['fix_runs']}" if c["fix_runs"] else "-"
        lines.append(
            f"| {name} | {', '.join(c['expected']) or '-'} | {fixed} | {_pct(c['pass@1'])} "
            f"| {_pct(c[f'pass@{k}'])} | {_pct(c[f'pass^{k}'])} | ${c['cost_usd']:.2f} |"
        )
    return "\n".join(lines) + "\n"


def _avg(values: Iterable[float]) -> float:
    values = list(values)
    return mean(values) if values else 0.0


def _ratio(num: int, den: int) -> float | None:
    """None when there is nothing to divide by (e.g. no clean beats in a --only run)."""
    return num / den if den else None


def _pct(x: float | None) -> str:
    return "-" if x is None else f"{100 * x:.0f}%"
