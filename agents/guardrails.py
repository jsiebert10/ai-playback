"""Do-no-harm guardrail for the fixer's output.

The device checks alone can be gamed: silent windows and phone windows with no 808 count as
passing, so deleting the lows (or returning silence, noise or a sine) passes every device.
This compares the fixed beat with the ORIGINAL and rejects versions that destroyed it:

- level: the whole beat got much quieter (silence)
- bands: a band that mattered in the original lost a lot more than the others (808 deleted).
- overdone: a band that was already strong in the original rose a lot more than the others.
  That is what an over-driven saturator does: the kick's body (160-640 Hz) gets crunched and
  sounds like clipping. Weak bands may still rise freely, so a pure-sine 808 can get the
  harmonics it lacks.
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
# A strong band (within 20 dB of the loudest) may rise at most this much vs the median change.
# On Angel's trap beat the real 808 sits +5 dB above its sub-only version at 160-320 Hz; an
# over-driven fix (drive 12) that crunched the kick sat at +9.
MAX_BAND_RISE_DB = 7.0
STRONG_BAND_DB = -20.0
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


def headroom(original: np.ndarray, fixed: np.ndarray, sr: int) -> str:
    """How far the fix pushed the bands that were already strong, vs the overdone limit.

    Fed back to the fixer so it knows how much room is left instead of nudging by a few %.
    """
    bo = _band_energy(original.mean(axis=1), sr)
    bf = _band_energy(fixed.mean(axis=1), sr)
    change = _db(bf) - _db(bo)
    relative = change - np.median(change)
    strong = _db(bo) - _db(bo.max()) > STRONG_BAND_DB
    rises = [
        f"{lo}-{hi} Hz {rel:+.1f} dB"
        for lo, hi, rel, keep in zip(
            BAND_EDGES_HZ, BAND_EDGES_HZ[1:], relative, strong, strict=False
        )
        if keep and rel > 0.5
    ]
    top = max((r for r, k in zip(relative, strong, strict=False) if k), default=0.0)
    return (
        f"Strong bands rose: {', '.join(rises) or 'none'}. Largest rise {top:+.1f} dB of the "
        f"+{MAX_BAND_RISE_DB:g} dB allowed, so {max(0.0, MAX_BAND_RISE_DB - top):.1f} dB of room left."
    )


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
    strong = _db(bo) - _db(bo.max()) > STRONG_BAND_DB
    for lo, hi, rel, keep in zip(BAND_EDGES_HZ, BAND_EDGES_HZ[1:], relative, strong, strict=False):
        if keep and rel > MAX_BAND_RISE_DB:
            problems.append(
                f"{lo}-{hi} Hz rose {rel:.0f} dB vs the rest of the mix, more than "
                f"{MAX_BAND_RISE_DB:g} dB (overdone: sounds distorted, e.g. a crunched kick)"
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
