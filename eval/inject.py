"""Flaw injection (issue #5): break one stem of a beat in one known way.

Works on any stem dict: synthetic beats (eval.beatgen: 808, kick, snare, hats, pad) and real
beats (eval.real_beats: bass, drums, instruments). Each flaw targets a role, and the role is
mapped to whichever stem the beat has. Deterministic: zero-phase filters, no randomness.

    stems = apply_flaws(stems, sr, ["pure_808"])
"""

from collections.abc import Callable, Sequence
from dataclasses import dataclass

import numpy as np
from scipy import signal

from contracts import Device
from sim.devices import peak_eq, zero_phase

# role -> stem names that can play it (synthetic first, then real)
ROLES = {
    "bass": ("808", "bass"),
    "pad": ("pad", "instruments"),
    "hats": ("hats", "drums"),
}

PURE_808_LP_HZ = 70.0  # sub only: keeps the low 808 notes (35-48 Hz), drops the octave and up


def _pure_808(x: np.ndarray, sr: int) -> np.ndarray:
    """Reduce the 808 to sub only, so nothing is left that a phone speaker can play.

    Low-pass at 70 Hz, 4th-order Butterworth run twice (net 8th order, 48 dB/oct). Checked
    on a real phone with the deiv beat: a 120 Hz cut still let the 808's octave (70-96 Hz)
    through. For the synthetic 808 this matches "no saturation"; for a real bass stem it is
    the closest equivalent, since the saturation is already baked into the audio.
    """
    sos = signal.butter(4, PURE_808_LP_HZ, btype="lowpass", fs=sr, output="sos")
    return zero_phase(sos, x)


def _pad_phase_flip(x: np.ndarray, sr: int) -> np.ndarray:
    """Right channel becomes the polarity-inverted left, so the pad cancels fully in mono.

    For a centered pad this is the same as flipping the right channel's polarity. It also
    works when the stem is already wide: a plain flip of a stem whose channels are partly out
    of phase would make it MORE mono-compatible, not less.
    """
    out = x.copy()
    out[:, 1] = -x[:, 0]
    return out


def _harsh_hats(x: np.ndarray, sr: int) -> np.ndarray:
    """+8 dB peak around 4 kHz on the hats (or the whole drum stem for real beats)."""
    return peak_eq(x, sr, 4000.0, 8.0, 1.0)


def _boomy_low_end(x: np.ndarray, sr: int) -> np.ndarray:
    """+10 dB peak around 50 Hz on the 808/bass."""
    return peak_eq(x, sr, 50.0, 10.0, 1.0)


@dataclass(frozen=True)
class Flaw:
    role: str
    device: Device  # the device this flaw should fail on (and only this one)
    apply: Callable[[np.ndarray, int], np.ndarray]


FLAWS: dict[str, Flaw] = {
    "pure_808": Flaw("bass", "phone", _pure_808),
    "pad_phase_flip": Flaw("pad", "club", _pad_phase_flip),
    "harsh_hats": Flaw("hats", "earbuds", _harsh_hats),
    "boomy_low_end": Flaw("bass", "car", _boomy_low_end),  # bonus
}


def stem_for(stems: dict[str, np.ndarray], role: str) -> str:
    """Name of the stem in `stems` that plays `role`."""
    for name in ROLES[role]:
        if name in stems:
            return name
    raise KeyError(f"no stem for role {role!r} in {tuple(stems)}")


def apply_flaws(stems: dict[str, np.ndarray], sr: int, flaws: Sequence[str]):
    """Return a new stem dict (float64) with each flaw applied to its stem, in order.

    The input dict and arrays are not modified. Levels are not renormalized here; the
    caller's mix step does that.
    """
    unknown = [f for f in flaws if f not in FLAWS]
    if unknown:
        raise ValueError(f"unknown flaw(s) {unknown}, expected some of {tuple(FLAWS)}")
    out = {name: x.astype(np.float64) for name, x in stems.items()}
    for f in flaws:
        flaw = FLAWS[f]
        name = stem_for(out, flaw.role)
        out[name] = flaw.apply(out[name], sr)
    return out
