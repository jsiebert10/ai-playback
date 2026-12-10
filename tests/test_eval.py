"""Eval scoring, dataset and tracing (issue #11). No model calls."""

import asyncio
from types import SimpleNamespace

import pytest

from contracts import Finding, FixOption, Measurement, Threshold, WindowValue
from eval import trace
from eval.cases import synthetic_cases
from eval.scoring import (
    RunResult,
    check_detection,
    check_fix,
    pass_at_k,
    summarize,
    to_markdown,
)


def finding(device):
    return Finding(
        device=device,
        start_s=0,
        end_s=1,
        metric="m",
        value=0,
        threshold=1,
        severity="low",
        description="x",
    )


def measurement(device, passed):
    th = Threshold(metric="m", unit="dB", limit=0, direction="min")
    return Measurement(
        device=device,
        threshold=th,
        windows=[WindowValue(start_s=0, end_s=1, value=1 if passed else -1)],
    )


def run(case="c", expected=("phone",), **kw) -> RunResult:
    base = {
        "case": case,
        "expected": list(expected),
        "detection_ok": True,
        "caught": list(expected),
        "missed": [],
        "false_positives": [],
        "collateral": [],
        "measured": list(expected),
        "dropped": [],
        "fix_attempted": bool(expected),
        "fix_ok": True if expected else None,
        "still_failing": [],
        "regressions": [],
        "harm": [],
        "error": None,
        "analyze_s": 1.0,
        "fix_s": 10.0 if expected else 0.0,
        "rounds": 1 if expected else 0,
        "round_outcomes": ["passed"] if expected else [],
        "llm_calls": 2,
        "llm_failures": 0,
        "tokens_in": 1000,
        "tokens_out": 200,
        "cost_usd": 0.01,
    }
    return RunResult(**{**base, **kw})


# --- dataset ---


def test_dataset_has_every_flaw_set_for_both_styles():
    cases = synthetic_cases()
    assert len(cases) == 12
    assert len({c.name for c in cases}) == 12
    by_name = {c.name: c for c in cases}
    assert by_name["trap/clean"].expected == frozenset()
    assert by_name["trap/pure_808"].expected == {"phone"}
    assert by_name["reggaeton/pure_808+boomy_low_end"].expected == {"phone", "car"}


@pytest.mark.parametrize("name", ["trap/pure_808", "reggaeton/harsh_hats"])
def test_cases_fail_where_their_label_says(name):
    """The silver labels must agree with the real measurements, or the eval is meaningless."""
    from sim import measure

    case = next(c for c in synthetic_cases() if c.name == name)
    audio, sr = case.load()
    failing = {
        m.device
        for d in ("phone", "earbuds", "car")
        for m in measure(d, audio, sr)
        if not m.passed
    }
    assert case.expected <= failing


# --- checks ---


def test_detection():
    d = check_detection([finding("phone"), finding("earbuds")], {"phone", "car"}, [])
    assert d.caught == {"phone"} and d.missed == {"car"} and d.false_positives == {"earbuds"}
    assert not d.ok
    assert check_detection([], set(), []).ok  # clean beat, nothing flagged


def test_a_measured_failure_outside_the_label_is_collateral_not_a_false_positive():
    """boomy_low_end is labeled car, but on a sub-heavy beat it also fails the phone for real."""
    before = [measurement("car", False), measurement("phone", False), measurement("earbuds", True)]
    d = check_detection([finding("car"), finding("phone")], {"car"}, before)
    assert d.ok and d.collateral == {"phone"} and not d.false_positives


def test_measured_failures_the_agent_left_out_are_dropped():
    before = [measurement("car", False), measurement("earbuds", False)]
    d = check_detection([finding("car")], {"car"}, before)
    assert d.ok and d.dropped == {"earbuds"} and d.measured == {"car", "earbuds"}


def test_fix_check_spots_regressions_and_harm():
    before = [measurement("phone", False), measurement("car", True)]
    after = FixOption(
        version_id="v1", recipe=[], retest=[measurement("phone", True), measurement("car", False)]
    )
    c = check_fix(before, after, harm=[])
    assert not c.passes_everywhere and c.regressions == {"car"} and not c.ok

    good = FixOption(version_id="v1", recipe=[], retest=[measurement("phone", True)])
    assert check_fix(before, good, harm=[]).ok
    assert not check_fix(before, good, harm=["808 removed"]).ok


def test_pass_at_k():
    assert pass_at_k([True, False, True]) == {"pass@1": 2 / 3, "pass@3": 1.0, "pass^3": 0.0}
    assert pass_at_k([True] * 3)["pass^3"] == 1.0
    assert pass_at_k([False] * 3)["pass@3"] == 0.0


def test_run_success():
    assert run().success
    assert run(expected=(), fix_ok=None).success  # clean beat, no findings
    assert not run(detection_ok=False).success
    assert not run(fix_ok=False).success
    assert not run(error="boom").success


# --- summary ---


def test_summary_numbers():
    runs = [
        run("a"),
        run("a", fix_ok=False, round_outcomes=["code_error", "fails"], rounds=2),
        run("a"),
        run("clean", expected=(), fix_ok=None),
        run("clean", expected=(), fix_ok=None, false_positives=["car"], detection_ok=False),
        run("clean", expected=(), fix_ok=None),
    ]
    s = summarize(runs)
    a, clean, o = s["cases"]["a"], s["cases"]["clean"], s["overall"]
    assert a["pass@1"] == pytest.approx(2 / 3) and a["pass@3"] == 1.0 and a["pass^3"] == 0.0
    assert a["fixed"] == 2 and a["fix_runs"] == 3
    assert clean["false_positive_runs"] == 1 and clean["fix_runs"] == 0
    assert o["detection_recall"] == 1.0
    assert o["clean_beats_clean"] == pytest.approx(2 / 3)
    assert o["fix_rate"] == pytest.approx(2 / 3)
    assert o["round_outcomes"] == {"code_error": 1, "fails": 1, "passed": 2}
    assert o["cost_usd_total"] == pytest.approx(0.06)
    md = to_markdown(s)
    assert "| a | phone | 2/3 | 67% | 100% | 0% |" in md
    assert "| **" in md and "pass^3" in md


def test_a_flagged_beat_that_was_never_fixed_counts_as_a_failed_fix():
    missed = run(detection_ok=False, caught=[], missed=["phone"], fix_attempted=False, fix_ok=False)
    assert not missed.success
    assert summarize([missed])["overall"]["detection_recall"] == 0.0


# --- tracing ---


def test_round_outcome():
    a = SimpleNamespace(error=None, failing=[])
    assert trace.round_outcome(a) == "passed"
    assert trace.round_outcome(replace_ns(a, failing=[1])) == "fails"
    assert trace.round_outcome(replace_ns(a, error="generator failed: x")) == "llm_error"
    assert trace.round_outcome(replace_ns(a, error="do-no-harm check failed")) == "harm"
    assert trace.round_outcome(replace_ns(a, error="Traceback ...")) == "code_error"


def replace_ns(ns, **kw):
    return SimpleNamespace(**{**vars(ns), **kw})


def test_traces_stay_apart_between_parallel_runs(monkeypatch):
    calls = []

    async def fake_completion(**kwargs):
        calls.append(kwargs)
        usage = SimpleNamespace(prompt_tokens=100, completion_tokens=10)
        return SimpleNamespace(usage=usage)

    monkeypatch.setattr(trace.litellm, "acompletion", fake_completion)
    monkeypatch.setattr(trace.litellm, "completion_cost", lambda **_: 0.5)
    monkeypatch.setattr(trace, "_installed", False)
    monkeypatch.setattr(trace.fixer, "run_round", trace.fixer.run_round)
    trace.install()

    class Schema:
        pass

    async def one_run(n_calls):
        t = trace.Trace()
        trace.current.set(t)
        for _ in range(n_calls):
            await trace.litellm.acompletion(response_format=Schema)
            await asyncio.sleep(0)  # interleave with the other run
        return t

    async def both():
        return await asyncio.gather(one_run(1), one_run(3))

    a, b = asyncio.run(both())
    assert len(a.llm) == 1 and len(b.llm) == 3
    assert b.llm[0].schema == "Schema" and b.llm[0].tokens_in == 100
    assert b.cost_usd == pytest.approx(1.5)
    assert len(calls) == 4
