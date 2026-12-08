"""Do-no-harm guardrail for the fixer's output.

The device checks alone can be gamed: silent windows and phone windows with no 808 count as
passing, so deleting the lows (or returning silence, noise or a sine) passes all 4 devices.
This compares the fixed beat with the ORIGINAL and rejects versions that destroyed it:

- level: the whole beat got much quieter (silence)
- bands: a band that mattered in the original lost a lot more than the others (808 deleted).
  Bands may go UP freely: adding harmonics so the 808 reads on a phone is a real fix.
- rhythm: the loudness envelope no longer follows the original (noise, a sine, a new beat)

Measured on the 808 demo beat: a real LLM fix drops no band (min -0.2 dB) and keeps the
envelope (0.97); a 150 Hz high-pass drops 40-80 Hz by 34 dB; white noise correlates at 0.11.
"""

import itertools

import numpy as np

MAX_LEVEL_DROP_DB = 20.0
MAX_BAND_DROP_DB = 15.0  # vs the median change across bands, so plain gain is fine.
# An EQ cut (-8 dB at 4.5 kHz) stays well inside it; deleting the 808 drops 40-80 Hz by 34 dB.
BAND_FLOOR_DB = -40.0  # bands this far below the loudest one in the original are ignored
MIN_ENVELOPE_CORR = 0.8
ENVELOPE_HOP_S = 0.05
# Octave-ish bands from 40 Hz: a gentle rumble filter below 40 Hz is a legit move.
BAND_EDGES_HZ = (40, 80, 160, 320, 640, 1280, 2560, 5120, 10240, 20000)
EPS = 1e-12


def _db(x: np.ndarray | float) -> np.ndarray | float:
    return 10 * np.log10(np.asarray(x) + EPS)


def _band_energy(mono: np.ndarray, sr: int) -> np.ndarray:
    power = np.abs(np.fft.rfft(mono)) ** 2
    freqs = np.fft.rfftfreq(len(mono), 1 / sr)
    bands = itertools.pairwise(BAND_EDGES_HZ)
    return np.array([power[(freqs >= lo) & (freqs < hi)].sum() for lo, hi in bands])


def _envelope_db(mono: np.ndarray, sr: int) -> np.ndarray:
    hop = max(1, int(sr * ENVELOPE_HOP_S))
    frames = len(mono) // hop
    return _db((mono[: frames * hop] ** 2).reshape(frames, hop).mean(axis=1))


def damage(original: np.ndarray, fixed: np.ndarray, sr: int) -> list[str]:
    """Why `fixed` is not a fix of `original` anymore. Empty list: it's fine."""
    o, f = original.mean(axis=1), fixed.mean(axis=1)  # mono: what every device shares
    problems = []

    level_drop = _db(np.mean(o**2)) - _db(np.mean(f**2))
    if level_drop > MAX_LEVEL_DROP_DB:
        problems.append(f"the beat got {level_drop:.0f} dB quieter overall (close to silence)")
        return problems  # nothing below is meaningful on near-silence

    bo, bf = _band_energy(o, sr), _band_energy(f, sr)
    change = _db(bf) - _db(bo)
    relative = change - np.median(change)
    mattered = _db(bo) - _db(bo.max()) > BAND_FLOOR_DB
    for lo, hi, rel, keep in zip(
        BAND_EDGES_HZ, BAND_EDGES_HZ[1:], relative, mattered, strict=False
    ):
        if keep and rel < -MAX_BAND_DROP_DB:
            problems.append(
                f"{lo}-{hi} Hz lost {-rel:.0f} dB vs the rest of the mix (content removed)"
            )

    eo, ef = _envelope_db(o, sr), _envelope_db(f, sr)
    flat = min(eo.std(), ef.std()) < 0.01  # a flat envelope (a tone, noise) has no rhythm
    corr = 0.0 if flat else float(np.corrcoef(eo, ef)[0, 1])
    if corr < MIN_ENVELOPE_CORR:
        problems.append(
            f"the rhythm no longer follows the original (envelope correlation {corr:.2f}, "
            f"needs {MIN_ENVELOPE_CORR})"
        )
    return problems
