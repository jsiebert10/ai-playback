"""Device agents, skeptic and fixer (owner: Joaquín, issues #6, #7, #8).

analyze() is real (issue #6). fix() is still a STUB that returns fixed data.
Keep the signatures (see contracts.py).
"""

import asyncio

import numpy as np

from agents import skeptic
from agents.device import run_device_agent
from contracts import DEVICES, Finding, FixOption, Measurement
from sim import measure


async def analyze(audio: np.ndarray, sr: int) -> tuple[list[Finding], list[Measurement]]:
    """Run the 4 device agents in parallel, then the skeptic.

    Returns the findings the skeptic kept and all measurements of the original beat.
    """
    results = await asyncio.gather(*(run_device_agent(d, audio, sr) for d in DEVICES))
    findings = [f for fs, _ in results for f in fs]
    measurements = [m for _, ms in results for m in ms]
    return skeptic.check(findings, measurements), measurements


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
