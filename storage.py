"""Beat storage on local disk (issue #9).

Layout, one folder per beat:
    {root}/{beat_id}/original.wav       read-only, never overwritten
    {root}/{beat_id}/versions/{vid}.wav one per fixed version
    {root}/{beat_id}/renders/...        device sims for the before/after screen (cache)
    {root}/{beat_id}/state.json         findings, measurements, options, notes, approval

On Cloud Run this lives in /tmp, which only works with max-instances=1 (one instance keeps
every beat). Good enough for a class demo; GCS would be the next step.
"""

import io
import json
import os
import re
import uuid
from pathlib import Path

import numpy as np
import soundfile as sf
from scipy.signal import resample_poly

MAX_SECONDS = 90.0
SUPPORTED_SR = (44100, 48000)
TARGET_SR = 44100  # anything else is resampled to this

_ID = re.compile(r"^[A-Za-z0-9_-]{1,64}$")


class InvalidAudio(ValueError):
    """The upload is not a usable beat. The message is shown to the producer."""


def decode_wav(data: bytes) -> tuple[np.ndarray, int]:
    """WAV bytes -> (audio, sr) in the project convention: float32, (n, 2), within [-1, 1]."""
    try:
        info = sf.info(io.BytesIO(data))
    except Exception as e:
        raise InvalidAudio("Not a readable audio file. Upload a WAV.") from e
    if info.format != "WAV":
        raise InvalidAudio(f"Only WAV is supported (got {info.format}).")
    if info.channels not in (1, 2):
        raise InvalidAudio(f"Only mono or stereo beats are supported (got {info.channels} ch).")
    if info.duration > MAX_SECONDS:
        raise InvalidAudio(f"Beat is {info.duration:.0f} s long; the limit is {MAX_SECONDS:.0f} s.")
    if info.frames == 0:
        raise InvalidAudio("The file has no audio.")

    audio, sr = sf.read(io.BytesIO(data), dtype="float32", always_2d=True)
    if audio.shape[1] == 1:
        audio = np.repeat(audio, 2, axis=1)
    if sr not in SUPPORTED_SR:
        g = np.gcd(sr, TARGET_SR)
        audio = resample_poly(audio, TARGET_SR // g, sr // g, axis=0).astype(np.float32)
        sr = TARGET_SR
    return np.clip(audio, -1.0, 1.0).astype(np.float32), sr


def encode_wav(audio: np.ndarray, sr: int, subtype: str = "PCM_24") -> bytes:
    buf = io.BytesIO()
    sf.write(buf, np.clip(audio, -1.0, 1.0), sr, format="WAV", subtype=subtype)
    return buf.getvalue()


def valid_id(value: str) -> bool:
    """Ids end up in paths: only letters, digits, - and _ (no traversal)."""
    return bool(_ID.match(value))


class BeatStore:
    def __init__(self, root: str | Path):
        self.root = Path(root)
        self.root.mkdir(parents=True, exist_ok=True)

    # --- paths ---

    def _dir(self, beat_id: str) -> Path:
        if not valid_id(beat_id):
            raise KeyError(beat_id)
        return self.root / beat_id

    def exists(self, beat_id: str) -> bool:
        return valid_id(beat_id) and (self._dir(beat_id) / "original.wav").exists()

    def original_path(self, beat_id: str) -> Path:
        return self._dir(beat_id) / "original.wav"

    def version_path(self, beat_id: str, version_id: str) -> Path:
        if not valid_id(version_id):
            raise KeyError(version_id)
        return self._dir(beat_id) / "versions" / f"{version_id}.wav"

    def render_path(self, beat_id: str, version: str, device: str) -> Path:
        return self._dir(beat_id) / "renders" / f"{version}__{device}.wav"

    # --- audio ---

    def create(self, audio: np.ndarray, sr: int, filename: str | None) -> str:
        beat_id = uuid.uuid4().hex
        d = self._dir(beat_id)
        (d / "versions").mkdir(parents=True)
        (d / "renders").mkdir()
        path = d / "original.wav"
        path.write_bytes(encode_wav(audio, sr, subtype="FLOAT"))  # lossless copy of the decode
        os.chmod(path, 0o444)  # the original is never overwritten
        self.save_state(beat_id, {"filename": filename, "sr": sr, "notes": [], "options": {}})
        return beat_id

    def load(self, path: Path) -> tuple[np.ndarray, int]:
        audio, sr = sf.read(path, dtype="float32", always_2d=True)
        return audio, sr

    def load_original(self, beat_id: str) -> tuple[np.ndarray, int]:
        return self.load(self.original_path(beat_id))

    def save_version(self, beat_id: str, version_id: str, audio: np.ndarray, sr: int) -> None:
        self.version_path(beat_id, version_id).write_bytes(encode_wav(audio, sr))

    # --- state ---

    def load_state(self, beat_id: str) -> dict:
        return json.loads((self._dir(beat_id) / "state.json").read_text())

    def save_state(self, beat_id: str, state: dict) -> None:
        path = self._dir(beat_id) / "state.json"
        tmp = path.with_suffix(".tmp")
        tmp.write_text(json.dumps(state, indent=2))
        tmp.replace(path)  # atomic: a crash never leaves half a state file
