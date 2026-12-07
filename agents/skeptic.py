"""Skeptic (issue #6): drops findings that no measurement backs up.

Deterministic on purpose: a finding survives only if its device and metric were measured and
at least one window in its time range actually failed. Survivors get their numbers and their
severity rewritten from the measurements, so the UI never shows a value the LLM made up and
the same problem gets the same severity on every run.
"""

import logging

from agents.device import severity_of, worst_value
from contracts import Finding, Measurement

log = logging.getLogger(__name__)


def check(findings: list[Finding], measurements: list[Measurement]) -> list[Finding]:
    by_key = {(m.device, m.metric): m for m in measurements}
    kept: dict[tuple, Finding] = {}
    for f in findings:
        m = by_key.get((f.device, f.metric))
        failing = [
            w
            for w in (m.failing_windows if m else [])
            if w.start_s < f.end_s and w.end_s > f.start_s  # overlaps the finding
        ]
        if not failing:
            log.info("skeptic dropped (no failing measurement): %s", f.model_dump())
            continue
        value = worst_value([w.value for w in failing], m.threshold.direction)
        backed = f.model_copy(
            update={
                "start_s": failing[0].start_s,
                "end_s": failing[-1].end_s,
                "value": value,
                "threshold": m.threshold.limit,
                "severity": severity_of(value, m.threshold.limit),
            }
        )
        kept.setdefault((backed.device, backed.metric, backed.start_s, backed.end_s), backed)
    return sorted(kept.values(), key=lambda f: (f.start_s, f.device))
