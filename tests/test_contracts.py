"""The stubs must honor the contracts. Keep these passing when replacing them."""

import asyncio

import numpy as np
import pytest
from pydantic import ValidationError

from agents import analyze, fix
from contracts import DEVICES, Threshold
from sim import THRESHOLDS, measure, simulate

SR = 44100
BEAT = np.zeros((SR * 10, 2), dtype=np.float32)  # 10 s of stereo silence


def test_threshold_direction():
    assert Threshold(metric="m", unit="dB", limit=3, direction="max").passes(2)
    assert not Threshold(metric="m", unit="dB", limit=3, direction="max").passes(4)
    assert Threshold(metric="m", unit="dB", limit=-12, direction="min").passes(-6)


def test_simulate_keeps_shape():
    for device in DEVICES:
        out = simulate(BEAT, SR, device)
        assert out.shape == BEAT.shape and out.dtype == np.float32


def test_measure_covers_every_metric_and_the_whole_beat():
    for device in DEVICES:
        ms = measure(device, BEAT, SR)
        assert [m.metric for m in ms] == [t.metric for t in THRESHOLDS[device]]
        for m in ms:
            assert m.windows[0].start_s == 0 and m.windows[-1].end_s == 10


def test_analyze_and_fix_shapes():
    findings, measurements = asyncio.run(analyze(BEAT, SR))
    assert {m.device for m in measurements} == set(DEVICES)
    options = asyncio.run(fix(BEAT, SR, findings))
    assert 1 <= len(options) <= 2
    for option, audio in options:
        assert audio.shape == BEAT.shape
        assert {m.device for m in option.retest} == set(DEVICES)


def test_threshold_definition():
    with pytest.raises(ValidationError):
        Threshold(metric="m", unit="dB", limit=3, direction="ceil")


def test_threshold_accepts_valid_direction():
    t = Threshold(metric="m", unit="dB", limit=3, direction="max")
    assert t.direction == "max"
