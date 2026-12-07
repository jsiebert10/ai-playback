"""Device simulation and measurements (owner: Angel, issues #3 and #4).

STUB: returns fixed data so the agents and the app can be built in parallel.
Replace the bodies; keep the signatures (see contracts.py).
"""

import numpy as np

from contracts import Device, Measurement, Threshold, WindowValue

WINDOW_S = 1.0

# TODO(Angel): calibrate the limits on clean beats. Values below are placeholders.
THRESHOLDS: dict[Device, list[Threshold]] = {
    "phone": [Threshold(metric="808_energy_survival", unit="dB", limit=-12.0, direction="min")],
    "earbuds": [Threshold(metric="harsh_peak_3_6khz", unit="dB", limit=6.0, direction="max")],
    "car": [Threshold(metric="low_end_over_kick", unit="dB", limit=6.0, direction="max")],
    "club": [
        Threshold(metric="mono_level_loss", unit="dB", limit=3.0, direction="max"),
        Threshold(metric="bass_masking", unit="dB", limit=6.0, direction="max"),
    ],
}


def simulate(audio: np.ndarray, sr: int, device: Device) -> np.ndarray:
    """How the beat sounds on `device`. Same shape in and out: (n_samples, 2) float32.

    For "club" both channels carry the mono sum. Deterministic.
    STUB: returns the audio unchanged.
    """
    return audio.copy()


def measure(device: Device, audio: np.ndarray, sr: int) -> list[Measurement]:
    """Measure the ORIGINAL beat as heard on `device` (calls simulate internally).

    One Measurement per metric in THRESHOLDS[device], one value per WINDOW_S window.
    Deterministic. STUB: every window passes except phone between 4 and 8 s.
    """
    duration = len(audio) / sr
    n = max(1, int(np.ceil(duration / WINDOW_S)))
    out = []
    for th in THRESHOLDS[device]:
        windows = []
        for i in range(n):
            start, end = i * WINDOW_S, min((i + 1) * WINDOW_S, duration)
            value = th.limit - 3 if th.direction == "max" else th.limit + 3  # passing
            if device == "phone" and 4 <= start < 8:
                value = -30.0  # failing: the 808 vanishes
            windows.append(WindowValue(start_s=start, end_s=end, value=value))
        out.append(Measurement(device=device, threshold=th, windows=windows))
    return out
