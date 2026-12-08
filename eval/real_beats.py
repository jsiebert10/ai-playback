"""Excerpts of real reference beats, loaded as stems (bass, drums, instruments).

The full songs and stems live in beats/ (git-ignored: commercial tracks, local testing only):
    beats/{song}_{master,bass,drums,instruments}.wav

Each excerpt is a fixed window where all three stems are playing, chosen by per-second RMS
(every stem within 10 dB of its own loud level). Same files in, same excerpt out.

    audio, sr, stems = load_real_beat("problemon")
    audio, sr, stems = load_real_beat("deiv", flaws=["pad_phase_flip"])
    uv run python -m eval.real_beats       # writes the excerpts to beats/excerpts/
"""

from collections.abc import Sequence
from pathlib import Path

import numpy as np
import soundfile as sf

from eval.inject import apply_flaws

BEATS_DIR = Path(__file__).resolve().parent.parent / "beats"
STEM_NAMES = ("bass", "drums", "instruments")
PEAK = 0.89  # same headroom as eval.beatgen

# song -> (style, start_s, duration_s)
REAL_BEATS = {
    "problemon": ("reggaeton", 31.0, 20.0),  # all three stems active for the whole window
    "deiv": ("trap", 55.0, 13.0),  # strongest 808; all stems active the whole 13 s
    "badbo": ("reggaeton", 125.0, 20.0),  # clear 808; all stems active the whole 20 s
}


def load_real_beat(song: str, flaws: Sequence[str] = (), beats_dir: Path = BEATS_DIR):
    """Returns (audio, sr, stems). audio is the sum of the stems, float32 (n, 2).

    Stems are cut from the same window, `flaws` (see eval.inject) are applied to their stems,
    then everything gets a 20 ms fade in/out and is scaled together so the mix peaks at PEAK.
    Stems sum to audio.
    """
    if song not in REAL_BEATS:
        raise ValueError(f"unknown song {song!r}, expected one of {tuple(REAL_BEATS)}")
    _, start_s, dur_s = REAL_BEATS[song]
    stems, sr = {}, None
    for name in STEM_NAMES:
        path = beats_dir / f"{song}_{name}.wav"
        info = sf.info(path)
        if sr is not None and info.samplerate != sr:
            raise ValueError(f"{path.name}: sample rate {info.samplerate} != {sr}")
        sr = info.samplerate
        start, n = round(start_s * sr), round(dur_s * sr)
        x, _ = sf.read(path, start=start, frames=n, dtype="float64", always_2d=True)
        if x.shape != (n, 2):
            raise ValueError(f"{path.name}: expected {n} stereo frames, got {x.shape}")
        stems[name] = x
    stems = apply_flaws(stems, sr, flaws)

    k = round(0.02 * sr)
    fade = np.ones(n)
    fade[:k] = np.linspace(0.0, 1.0, k)
    fade[n - k :] = np.linspace(1.0, 0.0, k)
    total = sum(stems.values()) * fade[:, None]
    g = PEAK / float(np.max(np.abs(total)))
    out = {name: (x * fade[:, None] * g).astype(np.float32) for name, x in stems.items()}
    return (total * g).astype(np.float32), sr, out


def write_excerpts(beats_dir: Path = BEATS_DIR) -> list[Path]:
    out_dir = beats_dir / "excerpts"
    out_dir.mkdir(exist_ok=True)
    written = []
    for song in REAL_BEATS:
        audio, sr, stems = load_real_beat(song, beats_dir=beats_dir)
        for name, x in {"mix": audio, **stems}.items():
            path = out_dir / f"{song}_{name}.wav"
            sf.write(path, x, sr)
            written.append(path)
    return written


if __name__ == "__main__":
    for p in write_excerpts():
        print(p)
