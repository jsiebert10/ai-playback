"""Device simulation (issue #3): how a beat sounds on phone, earbuds, car and club.

Simple synthetic filters, no recordings. All filtering is zero-phase (sosfiltfilt), so the
output is time-aligned with the input and reproducible bit for bit.

sosfiltfilt runs each filter forward and backward, which squares its magnitude response
(gains in dB double, slopes double). Every filter below is designed at half strength so the
NET response matches the spec: phone HP is a 2nd-order Butterworth -> 4th-order slope
(24 dB/oct, -6 dB at the cutoff); earbuds/car peaks are designed at half their gain in dB.

Earbuds and car boost some frequencies, so their output is trimmed by the peak gain (the
loudest frequency comes out at its original level). Their metrics compare bands inside the
same simulated signal, so the trim doesn't change any result; it only keeps audio in [-1, 1].
"""

from functools import lru_cache

import numpy as np
from scipy import signal

from contracts import Device

PHONE_HP_HZ = 200.0  # tiny speaker: no sub-bass, no low bass
PHONE_LP_HZ = 10_000.0  # gentle top-end roll-off
EARBUDS_PEAK_HZ, EARBUDS_PEAK_DB, EARBUDS_Q = 4500.0, 4.0, 1.0  # ~3-6 kHz presence bump
CAR_PEAK_HZ, CAR_PEAK_DB, CAR_Q = 60.0, 7.0, 1.0  # cabin gain, ~40-80 Hz


def simulate(audio: np.ndarray, sr: int, device: Device) -> np.ndarray:
    """How the beat sounds on `device`. Same shape in and out: (n_samples, 2) float32.

    For "club" (and "phone", a mono speaker) both channels carry the mono sum. Deterministic.
    """
    if audio.ndim != 2 or audio.shape[1] != 2:
        raise ValueError(f"audio must have shape (n_samples, 2), got {audio.shape}")
    if device not in ("club", "phone", "earbuds", "car"):
        raise ValueError(f"unknown device {device!r}")
    if len(audio) == 0:
        return audio.astype(np.float32)
    x = audio.astype(np.float64)
    if device == "club":
        out = _mono(x)
    elif device == "phone":
        out = zero_phase(_phone_sos(sr), _mono(x))
    elif device == "earbuds":
        out = peak_eq(x, sr, EARBUDS_PEAK_HZ, EARBUDS_PEAK_DB, EARBUDS_Q)
        out *= _db_to_gain(-EARBUDS_PEAK_DB)
    elif device == "car":
        out = peak_eq(x, sr, CAR_PEAK_HZ, CAR_PEAK_DB, CAR_Q) * _db_to_gain(-CAR_PEAK_DB)
    else:
        raise ValueError(f"unknown device {device!r}")
    # Safety net only: zero-phase filters with |H| <= 1 can overshoot by a hair on transients.
    return np.clip(out, -1.0, 1.0).astype(np.float32)


def _mono(x: np.ndarray) -> np.ndarray:
    m = 0.5 * (x[:, 0] + x[:, 1])
    return np.column_stack([m, m])


def zero_phase(sos: np.ndarray, x: np.ndarray) -> np.ndarray:
    """sosfiltfilt along axis 0 (falls back to one pass for very short input)."""
    if len(x) <= 3 * (2 * len(sos) + 1):  # too short for sosfiltfilt's edge padding
        return signal.sosfilt(sos, x, axis=0)
    return signal.sosfiltfilt(sos, x, axis=0)


def _db_to_gain(db: float) -> float:
    return 10 ** (db / 20)


@lru_cache
def _phone_sos(sr: int) -> np.ndarray:
    hp = signal.butter(2, PHONE_HP_HZ, btype="highpass", fs=sr, output="sos")
    lp = signal.butter(1, PHONE_LP_HZ, btype="lowpass", fs=sr, output="sos")
    return np.vstack([hp, lp])


def peak_eq(x: np.ndarray, sr: int, f0: float, gain_db: float, q: float) -> np.ndarray:
    """Zero-phase peaking EQ with a NET gain of `gain_db` at `f0` (designed at half strength,
    since zero_phase applies it twice)."""
    return zero_phase(_peaking_sos(f0, gain_db / 2, q, sr), x)


@lru_cache
def _peaking_sos(f0: float, gain_db: float, q: float, sr: int) -> np.ndarray:
    """Peaking EQ biquad (RBJ Audio EQ Cookbook) as a 1-section SOS array."""
    a = 10 ** (gain_db / 40)
    w0 = 2 * np.pi * f0 / sr
    alpha = np.sin(w0) / (2 * q)
    cos_w0 = np.cos(w0)
    b = np.array([1 + alpha * a, -2 * cos_w0, 1 - alpha * a])
    den = np.array([1 + alpha / a, -2 * cos_w0, 1 - alpha / a])
    return np.concatenate([b / den[0], den / den[0]])[None, :]
