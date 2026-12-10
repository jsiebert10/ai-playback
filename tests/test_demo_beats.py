import numpy as np
import soundfile as sf

from contracts import DEVICES
from eval.make_demo_beats import DEMO_BEATS, make_demo_beats
from sim import measure

# file -> devices it must fail on (empty = passes everywhere)
EXPECTED = {
    "808_vanishes_on_phone.wav": {"phone"},
    "808_vanishes_on_phone_clean.wav": set(),
    "harsh_hats_on_earbuds.wav": {"earbuds"},
    "harsh_hats_on_earbuds_clean.wav": set(),
}


def test_writes_every_demo_beat_deterministically(tmp_path):
    first = make_demo_beats(tmp_path / "a")
    second = make_demo_beats(tmp_path / "b")
    assert sorted(p.name for p in first) == sorted(DEMO_BEATS) == sorted(EXPECTED)
    for p, q in zip(first, second, strict=True):
        assert p.read_bytes() == q.read_bytes()


def test_demo_beats_fail_only_where_expected(tmp_path):
    for path in make_demo_beats(tmp_path):
        audio, sr = sf.read(path, dtype="float32", always_2d=True)
        assert audio.shape[1] == 2 and sr in (44100, 48000)
        assert np.max(np.abs(audio)) < 1.0
        failing = {d for d in DEVICES if not all(m.passed for m in measure(d, audio, sr))}
        assert failing == EXPECTED[path.name], path.name
