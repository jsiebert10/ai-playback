"""Device simulation and measurements (owner: Angel, issues #3 and #4).

simulate: sim/devices.py (issue #3).  measure: sim/measure.py (issue #4).
Keep the signatures (see contracts.py).
"""

import numpy as np

from contracts import Device, Measurement, Threshold
from sim.devices import simulate
from sim.measure import measure_beat

__all__ = ["THRESHOLDS", "WINDOW_S", "measure", "simulate"]

WINDOW_S = 1.0

# Calibrated with `uv run python -m eval.calibrate` on 3 real beats (problemon, deiv, badbo)
# and the 2 synthetic ones, clean vs every flaw, using each beat's WORST window. Each limit
# sits between the worst clean value and the best flawed value (margins in brackets).
THRESHOLDS: dict[Device, list[Threshold]] = {
    "phone": [
        # Loudness of the 808 on the phone. Catches pure_808 on deiv and the synthetic beats.
        # clean worst -17.8 (deiv), deiv+harsh_hats -17.9 | pure_808 -22.8 (synth reggaeton),
        # -26.1 (deiv) [~2 dB each side].
        Threshold(metric="808_energy_survival", unit="dB", limit=-20.0, direction="min"),
        # How much of the beat's OWN 808 the phone plays (its harmonics on the phone vs the
        # 808 note itself), so a busy mix doesn't fail a healthy 808. Tuned by ear on Angel's
        # real-phone pairs, normal vs harmonics removed (beats/excerpts/for_real_phone,
        # beats/test): normal worst -34.5 (trap) | cut best -35.8 (reggaeton, saturation
        # off), -35.9 (badbo top cut). Synthetic flaws: deiv+pad_phase_flip -35.2 passes;
        # boomy_low_end on deiv (-36.0) also fails here: a huge sub with no harmonics really
        # is mostly bass a phone can't play. Margins are thin (0.3-1 dB): retune on new beats.
        # Known gap: pure_808 on problemon (-27.1) passes.
        Threshold(metric="808_note_survival", unit="dB", limit=-35.5, direction="min"),
    ],
    # clean worst 3.9 (badbo) | harsh_hats best 6.2 (deiv) [~1 dB each side].
    "earbuds": [Threshold(metric="harsh_peak_3_6khz", unit="dB", limit=5.0, direction="max")],
    # clean worst 19.9, non-boomy flaws up to 22.3 (synth reggaeton pure_808) | boomy best
    # 24.2 (problemon) [~1 dB each side].
    "car": [Threshold(metric="low_end_over_kick", unit="dB", limit=23.2, direction="max")],
    "club": [
        # clean worst 4.8 (deiv, a wide mix) | pad_phase_flip best 19.7 (problemon) [5+ dB].
        Threshold(metric="mono_level_loss", unit="dB", limit=10.0, direction="max"),
        # clean worst 17.4 (problemon) | boomy best 19.4, pad_phase_flip best 16.7 [~1 dB].
        # boomy_low_end also fails here (too much bass vs mids on a club system).
        Threshold(metric="bass_masking", unit="dB", limit=18.5, direction="max"),
    ],
}


def measure(device: Device, audio: np.ndarray, sr: int) -> list[Measurement]:
    """Measure the ORIGINAL beat as heard on `device` (calls simulate internally).

    One Measurement per metric in THRESHOLDS[device], one value per WINDOW_S window, covering
    0 to the end of the beat. Deterministic and independent of playback level.
    """
    return measure_beat(device, audio, sr, THRESHOLDS[device], WINDOW_S)
