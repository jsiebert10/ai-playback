"""Eval dataset (issue #11): beats with known flaws, built with the audio workstream's injector.

Silver labels: each flaw in eval.inject.FLAWS says which device it must fail on, so every case
knows its expected devices without anyone listening. Clean beats expect no device to fail.
"""

from dataclasses import dataclass

import numpy as np

from contracts import Device
from eval.beatgen import STYLES, make_beat
from eval.inject import FLAWS

# Flaw sets per style. The two combos are the interesting ones:
#  - pure_808 + boomy_low_end: the car vs phone clash from the design (cut the sub for the car,
#    keep the 808 audible on the phone), the one place where fixes interfere.
#  - pad_phase_flip + harsh_hats: two independent fixes in one pass.
FLAW_SETS: tuple[tuple[str, ...], ...] = (
    (),
    ("pure_808",),
    ("pad_phase_flip",),
    ("harsh_hats",),
    ("boomy_low_end",),
    ("pure_808", "boomy_low_end"),
    ("pad_phase_flip", "harsh_hats"),
)


@dataclass(frozen=True)
class Case:
    name: str
    style: str
    flaws: tuple[str, ...]
    source: str = "synthetic"  # or a real beat name from eval.real_beats

    @property
    def expected(self) -> frozenset[Device]:
        """Devices this beat must fail on. Empty for a clean beat."""
        return frozenset(FLAWS[f].device for f in self.flaws)

    def load(self) -> tuple[np.ndarray, int]:
        if self.source == "synthetic":
            return make_beat(self.style, flaws=self.flaws)
        from eval.real_beats import load_real_beat

        audio, sr, _ = load_real_beat(self.source, flaws=list(self.flaws))
        return audio, sr


def _name(prefix: str, flaws: tuple[str, ...]) -> str:
    return f"{prefix}/{'+'.join(flaws) or 'clean'}"


def synthetic_cases() -> list[Case]:
    return [Case(_name(style, fs), style, fs) for style in STYLES for fs in FLAW_SETS]


def real_cases() -> list[Case]:
    """Real reference beats, only where their stems exist locally (they are not in the repo)."""
    from eval.real_beats import BEATS_DIR, REAL_BEATS, STEM_NAMES

    cases = []
    for song, (style, *_) in REAL_BEATS.items():
        if all((BEATS_DIR / f"{song}_{n}.wav").exists() for n in STEM_NAMES):
            cases += [Case(_name(song, fs), style, fs, source=song) for fs in FLAW_SETS]
    return cases
