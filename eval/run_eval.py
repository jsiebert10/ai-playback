"""Offline eval (issue #11): run every case through analyze and fix k times, score it.

    uv run python -m eval.run_eval                      # 14 synthetic cases x 3 runs
    uv run python -m eval.run_eval --k 1 --only pure_808
    uv run python -m eval.run_eval --real               # + real beats found in beats/
    uv run python -m eval.run_eval --no-fix             # detection only (cheap, fast)

Calls the real model (Vertex AI credentials needed). Writes eval/results/<timestamp>.json
(every run) and .md (the tables for DESIGN.md), and prints the markdown.
"""

import argparse
import asyncio
import json
import logging
import time
from dataclasses import asdict
from datetime import datetime
from pathlib import Path

import agents
from agents.guardrails import damage
from eval import trace
from eval.cases import Case, real_cases, synthetic_cases
from eval.scoring import RunResult, check_detection, check_fix, summarize, to_markdown

RESULTS_DIR = Path(__file__).resolve().parent / "results"
log = logging.getLogger("eval")


async def run_case(case: Case, run_no: int, do_fix: bool) -> RunResult:
    t = trace.Trace()
    trace.current.set(t)  # this task's context only
    audio, sr = case.load()
    analyze_s = fix_s = 0.0
    detection = check_detection([], case.expected, [])
    fixed = None
    error = None
    fix_attempted = False
    try:
        t0 = time.perf_counter()
        findings, before = await agents.analyze(audio, sr)
        analyze_s = time.perf_counter() - t0
        detection = check_detection(findings, case.expected, before)

        # Fix only when there is something to fix; a clean beat is done after analyze.
        if do_fix and case.expected and findings:
            fix_attempted = True
            t0 = time.perf_counter()
            options = await agents.fix(audio, sr, findings)
            fix_s = time.perf_counter() - t0
            option, fixed_audio = options[0]
            harm = await asyncio.to_thread(damage, audio, fixed_audio, sr)
            fixed = check_fix(before, option, harm)
    except Exception as e:  # a crash is a failed run, not a crashed eval
        log.exception("%s run %d crashed", case.name, run_no)
        error = f"{type(e).__name__}: {e}"

    needs_fix = do_fix and bool(case.expected)
    return RunResult(
        case=case.name,
        expected=sorted(case.expected),
        detection_ok=detection.ok,
        caught=sorted(detection.caught),
        missed=sorted(detection.missed),
        false_positives=sorted(detection.false_positives),
        collateral=sorted(detection.collateral),
        measured=sorted(detection.measured),
        dropped=sorted(detection.dropped),
        fix_attempted=fix_attempted,
        # Expected a fix but none ran (nothing was flagged): that's a failed fix.
        fix_ok=(fixed.ok if fixed else False) if needs_fix else None,
        still_failing=sorted(fixed.still_failing) if fixed else [],
        regressions=sorted(fixed.regressions) if fixed else [],
        harm=fixed.harm if fixed else [],
        error=error,
        analyze_s=analyze_s,
        fix_s=fix_s,
        rounds=len(t.rounds),
        round_outcomes=t.rounds,
        llm_calls=len(t.llm),
        llm_failures=sum(not c.ok for c in t.llm),
        tokens_in=sum(c.tokens_in for c in t.llm),
        tokens_out=sum(c.tokens_out for c in t.llm),
        cost_usd=t.cost_usd,
    )


async def run_all(cases: list[Case], k: int, concurrency: int, do_fix: bool) -> list[RunResult]:
    trace.install()
    gate = asyncio.Semaphore(concurrency)
    done = 0

    async def one(case: Case, run_no: int) -> RunResult:
        nonlocal done
        async with gate:
            result = await run_case(case, run_no, do_fix)
        done += 1
        status = "ok" if result.success else "FAIL"
        print(f"[{done}/{len(cases) * k}] {case.name} run {run_no}: {status}", flush=True)
        return result

    jobs = [one(c, i) for c in cases for i in range(1, k + 1)]
    return await asyncio.gather(*jobs)  # each job runs in its own task (own trace)


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawTextHelpFormatter)
    p.add_argument("--k", type=int, default=3, help="runs per case (default 3)")
    p.add_argument("--only", help="only cases whose name contains this text")
    p.add_argument("--real", action="store_true", help="add real beats found in beats/")
    p.add_argument("--no-fix", action="store_true", help="detection only")
    p.add_argument("--concurrency", type=int, default=4, help="runs in parallel (default 4)")
    p.add_argument("--out", type=Path, default=RESULTS_DIR)
    args = p.parse_args()

    logging.basicConfig(level=logging.WARNING)
    cases = synthetic_cases() + (real_cases() if args.real else [])
    if args.only:
        cases = [c for c in cases if args.only in c.name]
    if not cases:
        raise SystemExit("no cases match")

    started = time.perf_counter()
    runs = asyncio.run(run_all(cases, args.k, args.concurrency, not args.no_fix))
    summary = summarize(runs)
    summary["overall"]["wall_clock_s"] = time.perf_counter() - started
    summary["overall"]["model"] = agents.llm.MODEL

    args.out.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
    md = to_markdown(summary)
    (args.out / f"{stamp}.json").write_text(
        json.dumps({"summary": summary, "runs": [asdict(r) for r in runs]}, indent=2)
    )
    (args.out / f"{stamp}.md").write_text(md)
    print("\n" + md)
    print(f"Saved {args.out / stamp}.json and .md")


if __name__ == "__main__":
    main()
