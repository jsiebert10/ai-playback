"""Device agents (issue #6): one per device, all four run in parallel.

Each agent measures the beat on its device (deterministic, in code), groups the failing
windows into time ranges, and asks the LLM to turn those ranges into findings a producer
understands. If the LLM fails, the agent falls back to plain findings built from the ranges.
"""

import asyncio
import logging

import numpy as np
from pydantic import BaseModel

from agents.llm import structured
from contracts import Device, Finding, Measurement, Severity
from sim import measure

log = logging.getLogger(__name__)

WHAT_EACH_DEVICE_HEARS = {
    "phone": "a small phone speaker: almost no bass below ~150 Hz, so 808s and kicks can vanish",
    "earbuds": "earbuds: close to the ear, so harsh 3-6 kHz peaks (hi-hats, snares) hurt",
    "car": "a car: cabin resonance boosts the low end, so bass can get boomy and bury the kick",
    "club": "a mono club system: stereo parts can cancel out and the bass can mask the kick",
}

SYSTEM = """You are the {device} agent. You check how a reggaeton or trap beat sounds on {hears}.

You get measurements that already failed their threshold, grouped into time ranges.
Report each real problem as one finding:
- Only report problems backed by the ranges given. Never invent a range, a value or a metric.
- Merge ranges of the same metric that are the same problem (e.g. gaps of 1-2 s).
- severity: high if a listener clearly notices it (far past the limit or long), low if barely.
- description: one short sentence in producer terms, e.g. "808 vanishes on the phone speaker".
- If nothing is worth reporting, return an empty list."""


class FailingRange(BaseModel):
    """Consecutive failing windows of one metric."""

    metric: str
    unit: str
    limit: float
    direction: str
    start_s: float
    end_s: float
    worst: float


class DeviceReport(BaseModel):
    """The LLM's structured output."""

    findings: list[Finding]


def worst_value(values: list[float], direction: str) -> float:
    """Furthest past the limit: lowest for a 'min' rule, highest for a 'max' rule."""
    return min(values) if direction == "min" else max(values)


def failing_ranges(measurements: list[Measurement]) -> list[FailingRange]:
    ranges = []
    for m in measurements:
        th, run = m.threshold, []
        for w in m.windows + [None]:  # None flushes the last run
            if w is not None and not th.passes(w.value):
                run.append(w)
                continue
            if run:
                ranges.append(
                    FailingRange(
                        metric=th.metric,
                        unit=th.unit,
                        limit=th.limit,
                        direction=th.direction,
                        start_s=run[0].start_s,
                        end_s=run[-1].end_s,
                        worst=worst_value([r.value for r in run], th.direction),
                    )
                )
                run = []
    return ranges


def severity_of(value: float, limit: float) -> Severity:
    """Severity from how many dB the value is past the limit. Deterministic, so the same
    problem always gets the same severity (the skeptic overrides the LLM's with this)."""
    excess = abs(value - limit)
    return "high" if excess >= 10 else "medium" if excess >= 4 else "low"


def fallback_findings(device: Device, ranges: list[FailingRange]) -> list[Finding]:
    return [
        Finding(
            device=device,
            start_s=r.start_s,
            end_s=r.end_s,
            metric=r.metric,
            value=r.worst,
            threshold=r.limit,
            severity=severity_of(r.worst, r.limit),
            description=f"{r.metric} out of range on the {device}",
        )
        for r in ranges
    ]


async def run_device_agent(
    device: Device, audio: np.ndarray, sr: int
) -> tuple[list[Finding], list[Measurement]]:
    measurements = await asyncio.to_thread(measure, device, audio, sr)
    ranges = failing_ranges(measurements)
    if not ranges:
        return [], measurements  # everything passes: no need to ask the LLM

    system = SYSTEM.format(device=device, hears=WHAT_EACH_DEVICE_HEARS[device])
    user = "Failing ranges:\n" + "\n".join(r.model_dump_json() for r in ranges)
    try:
        report = await structured(system, user, DeviceReport)
        findings = [f for f in report.findings if f.device == device]
    except Exception:
        log.exception("%s agent: LLM failed, using plain findings", device)
        findings = fallback_findings(device, ranges)
    return findings, measurements
