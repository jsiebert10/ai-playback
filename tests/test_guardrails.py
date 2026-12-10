"""The do-no-harm guardrail: real fixes pass, the ways to game the device checks don't."""

import numpy as np
import pytest
from scipy.signal import butter, sosfilt

from agents.guardrails import damage, headroom

SR = 44100
t = np.arange(SR * 4) / SR
_pulse = (np.sin(2 * np.pi * 2 * t) > 0).astype(np.float32)  # 2 hits a second
_808 = 0.5 * np.sin(2 * np.pi * 55 * t) * _pulse
_hats = 0.05 * np.random.default_rng(0).standard_normal(len(t)) * np.roll(_pulse, SR // 4)
BEAT = np.stack([_808 + _hats] * 2, axis=1).astype(np.float32)


def filtered(audio, freq, kind):
    sos = butter(4, freq, kind, fs=SR, output="sos")
    return sosfilt(sos, audio, axis=0).astype(np.float32)


def saturate_808(audio):
    """The real phone fix: add harmonics of the 808 above 200 Hz."""
    harmonics = filtered(np.tanh(8 * filtered(audio, 150, "low")), 200, "high")
    out = audio + 0.5 * harmonics
    return (out / np.abs(out).max() * 0.98).astype(np.float32)


@pytest.mark.parametrize(
    "fixed",
    [
        BEAT * 0.5,  # plain gain
        saturate_808(BEAT),  # adds energy above 200 Hz
        filtered(BEAT, 30, "high"),  # rumble filter below 40 Hz
        BEAT - (1 - 10 ** (-8 / 20)) * filtered(BEAT, [3000, 6000], "bandpass"),  # -8 dB EQ
    ],
    ids=["gain", "saturate 808", "rumble filter", "de-harsh EQ"],
)
def test_real_fixes_pass(fixed):
    assert damage(BEAT, fixed, SR) == []


@pytest.mark.parametrize(
    ("fixed", "reason"),
    [
        (np.zeros_like(BEAT), "quieter"),
        (BEAT * 0.001, "quieter"),
        (filtered(BEAT, 150, "high"), "Hz lost"),  # 808 deleted
        (0.1 * np.random.default_rng(1).standard_normal(BEAT.shape).astype(np.float32), "rhythm"),
        (np.stack([0.3 * np.sin(2 * np.pi * 440 * t)] * 2, axis=1).astype(np.float32), "rhythm"),
    ],
    ids=["silence", "near silence", "808 deleted", "white noise", "sine"],
)
def test_destroyed_beats_are_caught(fixed, reason):
    problems = damage(BEAT, fixed, SR)
    assert any(reason in p for p in problems), problems


def test_overdriven_band_is_caught_but_new_harmonics_are_not():
    """A strong band pushed way up (a crunched kick) is overdone; harmonics out of silence aren't."""
    body = 0.3 * np.sin(2 * np.pi * 220 * t) * _pulse  # a kick body that's already in the mix
    beat = np.stack([_808 + body + _hats] * 2, axis=1).astype(np.float32)
    crunched = np.stack([_808 + 4 * body + _hats] * 2, axis=1)  # +12 dB on 160-320 Hz
    crunched = (crunched / np.abs(crunched).max() * 0.98).astype(np.float32)
    assert any("rose" in p for p in damage(beat, crunched, SR))
    assert damage(BEAT, saturate_808(BEAT), SR) == []  # pure sine 808: harmonics from nothing


def test_headroom_tells_the_fixer_how_much_room_is_left():
    body = 0.3 * np.sin(2 * np.pi * 220 * t) * _pulse
    beat = np.stack([_808 + body + _hats] * 2, axis=1).astype(np.float32)
    louder = np.stack([_808 + 1.4 * body + _hats] * 2, axis=1).astype(np.float32)  # ~+3 dB
    text = headroom(beat, louder, SR)
    assert "160-320 Hz +" in text and "room left" in text
