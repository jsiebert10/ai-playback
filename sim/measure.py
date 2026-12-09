"""Measurements (issue #4): one number per metric per window, for the beat as heard on a device.

Golden rule: every metric compares two parts of the SAME beat, never an absolute level, so
turning the beat up or down doesn't change any result. As a safety net the beat is also
loudness-normalized (pyloudnorm) before measuring, with a peak cap so nothing clips.

Per window (WINDOW_S, last one may be shorter) we take a Hann-windowed FFT and compare band
energies. All metrics are in dB:

    808_energy_survival  phone sim: bass that still comes out of the phone (70-250 Hz) vs the
                         rest of what the phone plays (250 Hz-4 kHz), median over 5 windows.
                         Not the doc's "150-800 Hz vs original 30-120 Hz": on real beats that
                         band is mostly drums and instruments, so it could not tell a healthy
                         808 from a sub-only one. Works on deiv and the synthetic beats.
                         In kick-heavy reggaeton (badbo, problemon) the kick fills 70-250 Hz
                         and this metric barely moves: see 808_note_survival.
    808_note_survival    phone sim: the 808's notes (harmonics above the local floor, held for
                         half the window) vs the 808 note itself in the original: how much of
                         the beat's OWN 808 a phone still plays. Compared with the 808, not
                         with the rest of the mix, so a busy mix doesn't fail a healthy 808
                         and a sparse one doesn't hide a weak one. Catches a sub with no
                         harmonics (no saturation), also in kick-heavy reggaeton (badbo).
    harsh_peak_3_6khz    earbuds sim: loudest third-octave in 3-6 kHz vs the 1-2 kHz level
                         (both as energy per Hz).
    low_end_over_kick    car sim: 40-80 Hz vs 200 Hz-2 kHz.
    mono_level_loss      stereo original vs its mono sum, per third-octave band (200 Hz-8 kHz),
                         worst band. A quiet pad that cancels in mono barely moves the
                         whole-mix level but clearly shows up in the bands where it plays.
    bass_masking         club sim: 40-120 Hz vs 300 Hz-3 kHz.
"""

from collections.abc import Callable

import numpy as np
import pyloudnorm as pyln
from scipy import signal

from contracts import Device, Measurement, Threshold, WindowValue
from sim.devices import simulate

TARGET_LUFS = -14.0
PEAK_CAP = 0.99
SILENCE_RMS = 1e-5  # about -100 dBFS: below this a window counts as silent
NA_MARGIN_DB = 1.0
EPS = 1e-20
# The phone value of each window is the median of the 5 windows around it: how much 808 a
# phone plays swings a lot second to second with the arrangement (deiv: -5 to -24 dB), and a
# single quiet second shouldn't flag a healthy 808.
SMOOTH_WINDOWS = {"808_energy_survival": 5, "808_note_survival": 5}
NOTE_NFFT, NOTE_HOP = 8192, 2048  # ~186 ms frames (5.4 Hz bins) every ~46 ms
NOTE_SUSTAIN_PCT = 50  # a note must hold in half of a window's frames (kick hits don't)
NOTE_FLOOR = 1e-4  # values bottom out at -40 dB when no bass note comes through


def measure_beat(
    device: Device,
    audio: np.ndarray,
    sr: int,
    thresholds: list[Threshold],
    window_s: float,
) -> list[Measurement]:
    """One Measurement per threshold, one WindowValue per window covering 0 to the end."""
    if audio.ndim != 2 or audio.shape[1] != 2:
        raise ValueError(f"audio must have shape (n_samples, 2), got {audio.shape}")
    orig = normalize(audio.astype(np.float64), sr)
    sim = simulate(orig.astype(np.float32), sr, device).astype(np.float64)
    win = max(1, round(window_s * sr))
    starts = list(range(0, len(orig), win)) or [0]  # empty input: one zero-length window

    raw: dict[str, list[float | None]] = {t.metric: [] for t in thresholds}
    applies: list[bool] = []  # window is not silent and has an 808
    for s in starts:
        w = _Window(orig[s : s + win], sim[s : s + win], sr, win)
        applies.append(not w.silent and _has_808(w))
        for t in thresholds:
            if t.metric in METRICS:
                raw[t.metric].append(None if w.silent else METRICS[t.metric](w))
    for t in thresholds:
        if t.metric in BEAT_METRICS:
            raw[t.metric] = BEAT_METRICS[t.metric](orig, sim, sr, starts, win, applies)

    out = []
    for t in thresholds:
        vals = _smooth(raw[t.metric], SMOOTH_WINDOWS.get(t.metric, 1))
        windows = []
        for s, v in zip(starts, vals, strict=True):
            if v is None:
                # TODO(contract): no "not applicable" value yet (Angel will propose
                # `value: float | None`). Until then report a value just on the passing side
                # of the limit, so a silent window or one without an 808 never fails.
                v = t.limit + NA_MARGIN_DB if t.direction == "min" else t.limit - NA_MARGIN_DB
            end = min(s + win, len(orig))
            windows.append(WindowValue(start_s=s / sr, end_s=end / sr, value=float(v)))
        out.append(Measurement(device=device, threshold=t, windows=windows))
    return out


def _smooth(vals: list[float | None], k: int) -> list[float | None]:
    """Median over the k windows centered on each one (fewer at the edges), skipping None.

    A window whose own value is None stays None (the metric doesn't apply there)."""
    if k <= 1:
        return vals
    h = k // 2
    out: list[float | None] = []
    for i, v in enumerate(vals):
        near = [x for x in vals[max(0, i - h) : i + h + 1] if x is not None]
        out.append(None if v is None else float(np.median(near)))
    return out


def normalize(x: np.ndarray, sr: int) -> np.ndarray:
    """Scale to TARGET_LUFS, capped so the peak stays at PEAK_CAP. Scale-invariant."""
    peak = float(np.max(np.abs(x))) if x.size else 0.0
    if peak < 1e-9:
        return x
    gain = PEAK_CAP / peak
    try:
        lufs = pyln.Meter(sr).integrated_loudness(x)
        if np.isfinite(lufs):
            gain = min(gain, 10 ** ((TARGET_LUFS - lufs) / 20))
    except ValueError:  # shorter than one 400 ms loudness block: peak scaling only
        pass
    return x * gain


class _Window:
    """One window of the original and simulated audio, with cached power spectra."""

    def __init__(self, orig: np.ndarray, sim: np.ndarray, sr: int, nfft: int):
        self.orig, self.sim, self.sr, self.nfft = orig, sim, sr, nfft
        self.f = np.fft.rfftfreq(nfft, 1 / sr)
        self.silent = len(orig) < 2 or float(np.sqrt(np.mean(orig**2))) < SILENCE_RMS
        self._cache: dict[tuple[str, str], np.ndarray] = {}

    def power(self, which: str, mode: str) -> np.ndarray:
        """which: "orig" | "sim". mode: "mono" (power of (L+R)/2) | "stereo" (mean of L, R)."""
        key = (which, mode)
        if key not in self._cache:
            x = getattr(self, which)
            h = np.hanning(len(x))
            if mode == "mono":
                p = np.abs(np.fft.rfft(x.mean(axis=1) * h, n=self.nfft)) ** 2
            else:
                p = (np.abs(np.fft.rfft(x * h[:, None], n=self.nfft, axis=0)) ** 2).mean(axis=1)
            self._cache[key] = p
        return self._cache[key]

    def energy(self, which: str, mode: str, lo: float, hi: float) -> float:
        return float(self.power(which, mode)[(self.f >= lo) & (self.f < hi)].sum())

    def density(self, which: str, mode: str, lo: float, hi: float) -> float:
        band = self.power(which, mode)[(self.f >= lo) & (self.f < hi)]
        return float(band.mean()) if band.size else 0.0


def _db(a: float, b: float) -> float:
    return float(10 * np.log10((a + EPS) / (b + EPS)))


def _third_octaves(lo: float, hi: float) -> list[tuple[float, float]]:
    centers = 1000 * 2 ** (np.arange(-30, 31) / 3)
    return [(c / 2 ** (1 / 6), c * 2 ** (1 / 6)) for c in centers if lo <= c <= hi]


# --- metrics: return dB, or None when the metric doesn't apply to this window ---


def _has_808(w: _Window) -> bool:
    """At least 1% of the window's energy is in the 808 range (30-120 Hz)."""
    return w.energy("orig", "mono", 30, 120) >= 0.01 * w.energy("orig", "mono", 20, w.sr / 2)


def _808_energy_survival(w: _Window) -> float | None:
    if not _has_808(w):
        return None
    return _db(w.energy("sim", "mono", 70, 250), w.energy("sim", "mono", 250, 4000))


def _harsh_peak_3_6khz(w: _Window) -> float | None:
    peak = max(w.density("sim", "stereo", lo, hi) for lo, hi in _third_octaves(3000, 6000))
    return _db(peak, w.density("sim", "stereo", 1000, 2000))


def _low_end_over_kick(w: _Window) -> float | None:
    return _db(w.energy("sim", "stereo", 40, 80), w.energy("sim", "stereo", 200, 2000))


def _mono_level_loss(w: _Window) -> float | None:
    bands = _third_octaves(200, 8000)
    stereo = [w.energy("orig", "stereo", lo, hi) for lo, hi in bands]
    mono = [w.energy("orig", "mono", lo, hi) for lo, hi in bands]
    floor = 1e-4 * max(stereo)  # ignore bands more than 40 dB below the loudest one
    losses = [_db(s, m) for s, m in zip(stereo, mono, strict=True) if s > floor]
    return max(losses) if losses else None


def _bass_masking(w: _Window) -> float | None:
    return _db(w.energy("sim", "mono", 40, 120), w.energy("sim", "mono", 300, 3000))


def _808_note_survival(
    orig: np.ndarray, sim: np.ndarray, sr: int, starts: list[int], win: int, applies: list[bool]
) -> list[float | None]:
    """Phone sim: how much of the 808's NOTES still come out of the phone, vs the 808 note
    itself (its fundamental) in the original.

    Every ~46 ms: find the 808 note (strongest peak in 30-130 Hz of the original), then on the
    phone take the energy sticking out ABOVE the local floor at that note's harmonics in
    70-300 Hz. A kick is a short noisy hit: it raises the floor, not the peaks, and it doesn't
    last, so the 30th percentile over a window ignores it. A held 808 note survives both.
    Catches a sub-only 808 in kick-heavy reggaeton (badbo) that 808_energy_survival misses.
    """
    if len(orig) < NOTE_NFFT:
        return [None] * len(starts)
    t, notes, fund = _note_frames(orig, sim, sr)
    out: list[float | None] = []
    for s, ok in zip(starts, applies, strict=True):
        sel = (t * sr >= s) & (t * sr < s + win)
        if not ok or not sel.any():
            out.append(None)
            continue
        den = float(np.median(fund[sel]))
        num = float(np.percentile(notes[sel], NOTE_SUSTAIN_PCT))
        out.append(_db(num + NOTE_FLOOR * den, den))
    return out


def _note_frames(
    orig: np.ndarray, sim: np.ndarray, sr: int
) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Per ~46 ms frame: time, the 808's harmonics heard on the device, the 808 note itself."""
    stft = {"fs": sr, "nperseg": NOTE_NFFT, "noverlap": NOTE_NFFT - NOTE_HOP}
    f, t, z_orig = signal.stft(orig.mean(axis=1), **stft)
    _, _, z_sim = signal.stft(sim.mean(axis=1), **stft)
    p_orig, p_sim = np.abs(z_orig) ** 2, np.abs(z_sim) ** 2
    df = f[1] - f[0]
    sub = np.flatnonzero((f >= 30) & (f < 130))
    notes = np.zeros(len(t))
    fund = np.zeros(len(t))  # the 808 note itself, in the original
    for j in range(len(t)):
        i0 = sub[np.argmax(p_orig[sub, j])]
        f0 = i0 * df
        fund[j] = p_orig[i0 - 1 : i0 + 2, j].sum()
        for k in range(max(1, int(np.ceil(70 / f0))), int(300 // f0) + 1):
            c = round(k * f0 / df)
            peak = p_sim[c - 1 : c + 2, j].max()
            floor = np.median(np.r_[p_sim[c - 6 : c - 2, j], p_sim[c + 3 : c + 7, j]])
            notes[j] += max(0.0, peak - floor)
    return t, notes, fund


def phone_808_level(audio: np.ndarray, sr: int) -> float | None:
    """How loud the 808 comes out of the phone, in dB, with the beat at TARGET_LUFS.

    Not a pass/fail metric: the fixer compares it before and after a fix, so a fix that
    makes the 808 quieter on the phone (e.g. a low cut for car/club) gets caught even when
    808_note_survival goes UP because the sub was cut too. None: too short or no 808.
    """
    orig = normalize(audio.astype(np.float64), sr)
    if len(orig) < NOTE_NFFT:
        return None
    try:
        sim = simulate(orig.astype(np.float32), sr, "phone").astype(np.float64)
    except ValueError:  # sample rate too low for the phone filters (test fixtures only)
        return None
    _, notes, fund = _note_frames(orig, sim, sr)
    has_808 = fund > 1e-3 * fund.max() if fund.max() > 0 else np.zeros(len(fund), bool)
    if not has_808.any():
        return None
    return float(10 * np.log10(np.median(notes[has_808]) + EPS))


METRICS: dict[str, Callable[[_Window], float | None]] = {
    "808_energy_survival": _808_energy_survival,
    "harsh_peak_3_6khz": _harsh_peak_3_6khz,
    "low_end_over_kick": _low_end_over_kick,
    "mono_level_loss": _mono_level_loss,
    "bass_masking": _bass_masking,
}

# Metrics that need the whole beat (short frames across window edges), not one window.
BEAT_METRICS = {"808_note_survival": _808_note_survival}
