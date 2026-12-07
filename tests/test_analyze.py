import asyncio

import numpy as np
import pytest

from agents import analyze, skeptic
from agents.device import DeviceReport, failing_ranges, run_device_agent
from contracts import Finding, Measurement, Threshold, WindowValue

SR = 44100
BEAT = np.zeros((SR * 10, 2), dtype=np.float32)  # content is irrelevant: measure is faked

TH_MIN = Threshold(metric="808_energy_survival", unit="dB", limit=-12, direction="min")


def phone_measurement(values):
    windows = [WindowValue(start_s=i, end_s=i + 1, value=v) for i, v in enumerate(values)]
    return Measurement(device="phone", threshold=TH_MIN, windows=windows)


@pytest.fixture
def fake_measure(monkeypatch):
    """Phone fails between 4 and 8 s, every other device passes. Independent of sim/."""

    def measure(device, audio, sr):
        if device == "phone":
            return [phone_measurement([-5] * 4 + [-30] * 4 + [-5] * 2)]
        th = Threshold(metric=f"{device}_metric", unit="dB", limit=6, direction="max")
        windows = [WindowValue(start_s=i, end_s=i + 1, value=0) for i in range(10)]
        return [Measurement(device=device, threshold=th, windows=windows)]

    monkeypatch.setattr("agents.device.measure", measure)


def finding(**kw):
    base = {
        "device": "phone",
        "start_s": 0,
        "end_s": 1,
        "metric": "808_energy_survival",
        "value": 0,
        "threshold": 0,
        "severity": "high",
        "description": "808 vanishes",
    }
    return Finding(**base | kw)


def test_failing_ranges_groups_consecutive_windows():
    m = phone_measurement([-5, -20, -30, -5, -15, -5])
    ranges = failing_ranges([m])
    assert [(r.start_s, r.end_s, r.worst) for r in ranges] == [(1, 3, -30), (4, 5, -15)]


def test_skeptic_drops_findings_without_a_failing_measurement():
    m = phone_measurement([-5, -20, -5])
    invented_metric = finding(metric="made_up")
    wrong_time = finding(start_s=2, end_s=3)
    wrong_device = finding(device="club")
    assert skeptic.check([invented_metric, wrong_time, wrong_device], [m]) == []


def test_skeptic_rewrites_numbers_from_the_measurement():
    m = phone_measurement([-5, -20, -30, -5])
    kept = skeptic.check([finding(start_s=0.5, end_s=4, value=99, threshold=99)], [m])
    assert len(kept) == 1
    assert (kept[0].start_s, kept[0].end_s, kept[0].value, kept[0].threshold) == (1, 3, -30, -12)


def test_skeptic_sets_severity_from_the_measurement():
    m = phone_measurement([-5, -30, -14, -5])
    llm_says = [finding(start_s=1, end_s=2, severity="low"), finding(start_s=2, end_s=3)]
    assert [f.severity for f in skeptic.check(llm_says, [m])] == ["high", "low"]


def test_device_agent_falls_back_when_llm_fails(fake_measure):
    findings, _ = asyncio.run(run_device_agent("phone", BEAT, SR))
    assert [(f.start_s, f.end_s, f.value) for f in findings] == [(4, 8, -30)]


def test_analyze_uses_llm_findings_and_skeptic_filters_them(monkeypatch, fake_measure):
    async def fake_llm(system, user, schema):
        return DeviceReport(
            findings=[
                finding(start_s=4, end_s=8, description="808 vanishes on the phone speaker"),
                finding(start_s=0, end_s=2, description="hallucinated: nothing fails here"),
            ]
        )

    monkeypatch.setattr("agents.device.structured", fake_llm)
    findings, measurements = asyncio.run(analyze(BEAT, SR))
    assert [f.description for f in findings] == ["808 vanishes on the phone speaker"]
    assert len({m.device for m in measurements}) == 4
