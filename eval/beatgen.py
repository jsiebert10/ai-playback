"""Synthetic test beats for the audio workstream (issue #5).

Builds short reggaeton or trap beats from separate stems (808, kick, snare, hats, pad), so
each flaw can be a one-line change to one stem. Fully deterministic: noise uses a fixed seed
and filters are zero-phase (sosfiltfilt).

Output follows the audio contract in contracts.py: float32, shape (n_samples, 2), peak < 1.0.

    audio, sr = make_beat("reggaeton")
    audio, sr, stems = make_beat("trap", stems=True)  # stems sum to audio
    audio, sr = make_beat("reggaeton", flaws=["pure_808"])  # see eval.inject.FLAWS
"""

from collections.abc import Sequence
from dataclasses import dataclass
from typing import Literal

import numpy as np
from scipy import signal

from eval.inject import apply_flaws

Style = Literal["reggaeton", "trap"]
STYLES: tuple[Style, ...] = ("reggaeton", "trap")
STEM_NAMES = ("808", "kick", "snare", "hats", "pad")

SR = 44100
DURATION_S = 12.0
PEAK = 0.89  # about -1 dBFS after peak normalization
STEPS_PER_BAR = 16  # 16th-note grid
SEED = 1234
# tanh drive for the healthy 808; 0 gives a pure sine. 6 puts enough harmonics in 150-800 Hz
# to stay audible through a phone's 200 Hz high-pass (~16 dB above a pure sine).
DRIVE_808 = 6.0
GAINS = {"808": 0.8, "kick": 1.0, "snare": 0.55, "hats": 1.2, "pad": 0.12}


@dataclass(frozen=True)
class Preset:
    bpm: float
    kick_steps: tuple[float, ...]
    snare_steps: tuple[float, ...]
    hat_steps: tuple[float, ...]  # fractional steps are 32nd-note rolls
    bass_steps: tuple[float, ...]  # where the 808 retriggers; each note holds until the next
    bass_roots: tuple[int, ...]  # MIDI note per bar, cycled
    pad_chords: tuple[tuple[int, ...], ...]  # MIDI notes per bar, cycled


PRESETS: dict[Style, Preset] = {
    # ~90 BPM dembow: kick on every beat, snare on the "a" of 1, "and" of 2, "a" of 3, "and" of 4.
    "reggaeton": Preset(
        bpm=90,
        kick_steps=(0, 4, 8, 12),
        snare_steps=(3, 6, 11, 14),
        hat_steps=tuple(range(0, 16, 2)),
        bass_steps=(0, 8),
        bass_roots=(33, 29, 31, 33),  # A1 F1 G1 A1 (55, 44, 49, 55 Hz)
        pad_chords=((93, 96, 100), (89, 93, 96), (91, 95, 98), (93, 96, 100)),  # Am F G Am
    ),
    # ~140 BPM half-time: snare on beat 3 only, fast 16th hats with 32nd rolls.
    "trap": Preset(
        bpm=140,
        kick_steps=(0, 7, 10),
        snare_steps=(8,),
        hat_steps=tuple(range(16)) + (12.5, 13.5, 14.5, 15.5),
        bass_steps=(0, 10),
        bass_roots=(28, 28, 36, 38),  # E1 E1 C2 D2 (41, 41, 65, 73 Hz)
        pad_chords=((88, 91, 95), (88, 91, 95), (88, 91, 96), (90, 93, 98)),  # Em Em C D
    ),
}


def make_beat(
    style: Style,
    flaws: Sequence[str] = (),
    *,
    sr: int = SR,
    duration_s: float = DURATION_S,
    stems: bool = False,
):
    """Render a beat. Returns (audio, sr), or (audio, sr, stems) if `stems` is True.

    audio: float32 (n, 2), peak-normalized to PEAK. stems: dict name -> float32 (n, 2),
    already scaled by the mix gain and the normalization, so they sum to `audio`.
    """
    if style not in PRESETS:
        raise ValueError(f"unknown style {style!r}, expected one of {STYLES}")
    if sr not in (44100, 48000):
        raise ValueError(f"sr must be 44100 or 48000, got {sr}")
    parts = apply_flaws(render_stems(style, sr=sr, duration_s=duration_s), sr, flaws)
    audio, parts = mix(parts)
    return (audio, sr, parts) if stems else (audio, sr)


def render_stems(
    style: Style, *, sr: int = SR, duration_s: float = DURATION_S, drive_808: float = DRIVE_808
) -> dict[str, np.ndarray]:
    """Each stem as float64 (n, 2), before mix gains and normalization."""
    p = PRESETS[style]
    n = round(duration_s * sr)
    step_s = 60.0 / p.bpm / 4
    bar_s = step_s * STEPS_PER_BAR
    n_bars = int(np.ceil(duration_s / bar_s))
    rng = np.random.default_rng(SEED)

    def onsets(steps: tuple[float, ...]) -> list[int]:
        return [round((b * bar_s + s * step_s) * sr) for b in range(n_bars) for s in steps]

    kick_at = onsets(p.kick_steps)
    bass = _bass_808(p, n, sr, step_s, bar_s, n_bars, drive_808) * _duck(n, sr, kick_at)
    stems = {
        "808": _stereo(bass),
        "kick": _stereo(_place(n, _kick(sr, rng), kick_at)),
        "snare": _stereo(_place(n, _snare(sr, rng), onsets(p.snare_steps))),
        "hats": _stereo(_place(n, _hat(sr, rng), onsets(p.hat_steps), accent=True)),
        "pad": _pad(p, n, sr, bar_s, n_bars),
    }
    return stems


def mix(stems: dict[str, np.ndarray]) -> tuple[np.ndarray, dict[str, np.ndarray]]:
    """Apply GAINS, a short fade-out and peak normalization. Returns (audio, scaled stems)."""
    n = next(iter(stems.values())).shape[0]
    fade = np.ones(n)
    k = min(n, 882)  # ~20 ms, avoids a click at the cut
    fade[n - k :] = np.linspace(1.0, 0.0, k)
    scaled = {name: x * GAINS[name] * fade[:, None] for name, x in stems.items()}
    total = sum(scaled.values())
    peak = float(np.max(np.abs(total)))
    g = PEAK / peak if peak > 0 else 1.0
    out = {name: (x * g).astype(np.float32) for name, x in scaled.items()}
    return (total * g).astype(np.float32), out


# --- instruments (mono float64 unless noted) ---


def _hz(midi: int) -> float:
    return 440.0 * 2 ** ((midi - 69) / 12)


def _stereo(x: np.ndarray) -> np.ndarray:
    return np.column_stack([x, x])


def _place(n: int, sample: np.ndarray, starts: list[int], accent: bool = False) -> np.ndarray:
    """Add `sample` at each start index, truncated at the end of the track."""
    out = np.zeros(n)
    for i, s in enumerate(starts):
        if s >= n:
            continue
        seg = sample[: n - s]
        out[s : s + len(seg)] += seg * (0.7 if accent and i % 2 == 0 else 1.0)
    return out


def _duck(n: int, sr: int, starts: list[int], depth: float = 0.7, tau_s: float = 0.09):
    """Sidechain-style gain: dips the 808 at each kick so the kick punches through."""
    gain = np.ones(n)
    k = int(5 * tau_s * sr)
    curve = 1 - depth * np.exp(-np.arange(k) / (tau_s * sr))
    for s in starts:
        if s < n:
            seg = curve[: n - s]
            gain[s : s + len(seg)] = np.minimum(gain[s : s + len(seg)], seg)
    return gain


def _bass_808(p: Preset, n, sr, step_s, bar_s, n_bars, drive) -> np.ndarray:
    """Sine at the root, saturated with tanh so it has harmonics a phone can reproduce."""
    events = [
        (round((b * bar_s + s * step_s) * sr), _hz(p.bass_roots[b % len(p.bass_roots)]))
        for b in range(n_bars)
        for s in p.bass_steps
    ]
    out = np.zeros(n)
    for i, (start, f) in enumerate(events):
        if start >= n:
            break
        end = events[i + 1][0] if i + 1 < len(events) else n
        end = min(end, n)
        t = np.arange(end - start) / sr
        f_t = f * (1 + 0.3 * np.exp(-t / 0.03))  # short pitch drop at the attack, like an 808
        x = np.sin(2 * np.pi * np.cumsum(f_t) / sr)
        if drive > 0:
            x = np.tanh(drive * x) / np.tanh(drive)
        env = np.exp(-t / 1.2) * _ramp(len(t), sr, attack_s=0.005, release_s=0.015)
        out[start:end] += x * env
    # Soften the buzz above ~1.5 kHz; keeps the 150-800 Hz harmonics the phone metric needs.
    return signal.sosfiltfilt(signal.butter(2, 1500, fs=sr, output="sos"), out)


def _kick(sr: int, rng: np.random.Generator) -> np.ndarray:
    t = np.arange(int(0.4 * sr)) / sr
    f = 48 + 62 * np.exp(-t / 0.015)  # short pitch drop ~110 -> 48 Hz, little phone-band knock
    body = np.tanh(1.3 * np.sin(2 * np.pi * np.cumsum(f) / sr) * np.exp(-t / 0.16))
    sos = signal.butter(4, 2500, btype="highpass", fs=sr, output="sos")  # click above the 808 band
    click = 0.8 * signal.sosfiltfilt(sos, rng.standard_normal(len(t))) * np.exp(-t / 0.004)
    return body + click


def _snare(sr: int, rng: np.random.Generator) -> np.ndarray:
    t = np.arange(int(0.25 * sr)) / sr
    body = 0.6 * np.sin(2 * np.pi * 260 * t) * np.exp(-t / 0.04)  # above the 70-250 Hz bass band
    sos = signal.butter(2, [1200, 10000], btype="bandpass", fs=sr, output="sos")
    noise = 1.4 * signal.sosfiltfilt(sos, rng.standard_normal(len(t))) * np.exp(-t / 0.09)
    return body + noise


def _hat(sr: int, rng: np.random.Generator) -> np.ndarray:
    t = np.arange(int(0.1 * sr)) / sr
    sos = signal.butter(2, 3500, btype="highpass", fs=sr, output="sos")  # some 4 kHz body
    return 1.5 * signal.sosfiltfilt(sos, rng.standard_normal(len(t))) * np.exp(-t / 0.03)


def _saw(f: float, t: np.ndarray, harmonics: int = 5) -> np.ndarray:
    return sum(np.sin(2 * np.pi * f * k * t) / k for k in range(1, harmonics + 1))


def _pad(p: Preset, n, sr, bar_s, n_bars) -> np.ndarray:
    """Stereo-wide pad: identical core in both channels plus a detuned layer per side.

    Voiced above ~1.3 kHz and high-passed at 900 Hz (4th order) so it stays out of the
    150-800 Hz band where the phone metric looks for the 808's harmonics.
    """
    out = np.zeros((n, 2))
    detune = 2 ** (7 / 1200)  # +/- 7 cents
    for b in range(n_bars):
        start = round(b * bar_s * sr)
        end = min(round((b + 1) * bar_s * sr), n)
        if start >= n:
            break
        t = np.arange(end - start) / sr
        env = _ramp(len(t), sr, attack_s=0.05, release_s=0.05)
        chord = p.pad_chords[b % len(p.pad_chords)]
        core = sum(_saw(_hz(m), t) for m in chord)
        left = core + 0.3 * sum(_saw(_hz(m) * detune, t) for m in chord)
        right = core + 0.3 * sum(_saw(_hz(m) / detune, t) for m in chord)
        out[start:end, 0] += left * env
        out[start:end, 1] += right * env
    hp = signal.butter(4, 900, btype="highpass", fs=sr, output="sos")
    lp = signal.butter(2, 4000, btype="lowpass", fs=sr, output="sos")
    return signal.sosfiltfilt(np.vstack([hp, lp]), out, axis=0)


def _ramp(n: int, sr: int, attack_s: float, release_s: float) -> np.ndarray:
    env = np.ones(n)
    a, r = min(n, int(attack_s * sr)), min(n, int(release_s * sr))
    if a:
        env[:a] = np.linspace(0.0, 1.0, a)
    if r:
        env[n - r :] *= np.linspace(1.0, 0.0, r)
    return env
