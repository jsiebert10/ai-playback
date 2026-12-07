"""Device agents, skeptic and fixer (owner: Joaquín, issues #6, #7, #8).

STUB: returns fixed data so the app can be built in parallel.
Replace the bodies; keep the signatures (see contracts.py).
"""

import numpy as np

from contracts import Finding, FixOption, Measurement
from sim import measure


async def analyze(audio: np.ndarray, sr: int) -> tuple[list[Finding], list[Measurement]]:
    """Run the 4 device agents in parallel, then the skeptic.

    Returns the findings the skeptic kept and all measurements of the original beat.
    STUB: one fixed phone finding.
    """
    measurements = [m for d in ("phone", "earbuds", "car", "club") for m in measure(d, audio, sr)]
    findings = [
        Finding(
            device="phone",
            start_s=4.0,
            end_s=8.0,
            metric="808_energy_survival",
            value=-30.0,
            threshold=-12.0,
            severity="high",
            description="808 vanishes on the phone speaker",
        )
    ]
    return findings, measurements


async def fix(
    audio: np.ndarray, sr: int, findings: list[Finding], note: str | None = None
) -> list[tuple[FixOption, np.ndarray]]:
    """Fix-and-retest loop. Returns 1 option if all devices pass, 2 if there is a tradeoff.

    Each option comes with its fixed audio. The input audio is never modified.
    STUB: returns the beat unchanged with a fake recipe.
    """
    fixed = audio.copy()
    retest = [m for d in ("phone", "earbuds", "car", "club") for m in measure(d, fixed, sr)]
    option = FixOption(
        version_id="v1",
        recipe=["saturate the 808 band, low drive", "-2 dB at 60 Hz"],
        retest=retest,
    )
    return [(option, fixed)]
