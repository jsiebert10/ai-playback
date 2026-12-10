"""Device agents, skeptic and fixer (owner: Joaquín, issues #6, #7, #8).

analyze(): issue #6. fix(): issue #8 (agents/fixer.py).
Keep the signatures (see contracts.py).
"""

import asyncio

import numpy as np

from agents import skeptic
from agents.device import run_device_agent
from agents.fixer import fix
from contracts import DEVICES, Finding, Measurement

__all__ = ["analyze", "fix"]


async def analyze(audio: np.ndarray, sr: int) -> tuple[list[Finding], list[Measurement]]:
    """Run the 3 device agents in parallel, then the skeptic.

    Returns the findings the skeptic kept and all measurements of the original beat.
    """
    results = await asyncio.gather(*(run_device_agent(d, audio, sr) for d in DEVICES))
    findings = [f for fs, _ in results for f in fs]
    measurements = [m for _, ms in results for m in ms]
    return skeptic.check(findings, measurements), measurements
