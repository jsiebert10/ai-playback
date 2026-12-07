"""Shared contracts between the three workstreams (issue #2).

Audio (sim/)      -> simulate(), measure(), THRESHOLDS
Agents (agents/)  -> analyze(), fix()
App (app.py)      -> the request/response models at the bottom

Everything here is a proposal for the Monday morning sync. Change it together, not alone.

Audio convention used everywhere:
    audio: np.ndarray, float32, shape (n_samples, 2), values in [-1, 1]
    sr:    int sample rate in Hz (expected 44100 or 48000)
"""

from typing import Literal

from pydantic import BaseModel, Field

Device = Literal["phone", "earbuds", "car", "club"]
DEVICES: tuple[Device, ...] = ("phone", "earbuds", "car", "club")

Severity = Literal["low", "medium", "high"]

# --- Audio workstream output ---


class Threshold(BaseModel):
    """Pass/fail rule for one metric on one device."""

    metric: str
    unit: str  # e.g. "dB"
    limit: float
    direction: Literal["min", "max"]  # min: pass if value >= limit; max: pass if value <= limit

    def passes(self, value: float) -> bool:
        return value >= self.limit if self.direction == "min" else value <= self.limit


class WindowValue(BaseModel):
    start_s: float
    end_s: float
    value: float


class Measurement(BaseModel):
    """One metric measured on one device, window by window. Deterministic."""

    device: Device
    threshold: Threshold
    windows: list[WindowValue]

    @property  # This decorator allows you to avoid calling an attribute with an ()
    def metric(self) -> str:
        return self.threshold.metric

    @property
    def failing_windows(self) -> list[WindowValue]:
        return [w for w in self.windows if not self.threshold.passes(w.value)]

    @property
    def passed(self) -> bool:
        return not self.failing_windows


# --- Agents workstream output ---


class Finding(BaseModel):
    """One problem a device agent reports. Also used as the LLM's structured output."""

    device: Device
    start_s: float = Field(description="Start of the problem in the beat, in seconds")
    end_s: float = Field(description="End of the problem in the beat, in seconds")
    metric: str = Field(description="Name of the measurement that backs this finding")
    value: float = Field(description="Worst measured value in this time range")
    threshold: float = Field(description="Limit the value was compared against")
    severity: Severity
    description: str = Field(description="One sentence for the producer, e.g. '808 vanishes'")


class FixOption(BaseModel):
    """One fixed version of the beat, re-tested on all four devices."""

    version_id: str
    recipe: list[str]  # producer terms: "saturate the 808 band, low drive", "-2 dB at 60 Hz"
    retest: list[Measurement]  # all four devices, after the fix
    tradeoff: str | None = None  # set only when no version passes everywhere

    @property
    def passes_everywhere(self) -> bool:
        return all(m.passed for m in self.retest)


# --- API (app workstream) ---


class AnalyzeResponse(BaseModel):
    beat_id: str
    findings: list[Finding]  # only the ones the skeptic kept
    measurements: list[Measurement]  # before any fix, for the markers on the UI


class FixRequest(BaseModel):
    beat_id: str
    note: str | None = None  # producer's note from a previous reject


class FixResponse(BaseModel):
    beat_id: str
    status: Literal["passed", "tradeoff"]
    options: list[FixOption]  # 1 if passed, 2 if tradeoff


class ApproveRequest(BaseModel):
    beat_id: str
    version_id: str


class RejectRequest(BaseModel):
    beat_id: str
    version_id: str
    note: str | None = None
