"""Real reference beats are git-ignored, so these tests skip when the files are missing."""

import numpy as np
import pytest

from eval.real_beats import BEATS_DIR, PEAK, REAL_BEATS, STEM_NAMES, load_real_beat

pytestmark = pytest.mark.skipif(
    not all((BEATS_DIR / f"{s}_{n}.wav").exists() for s in REAL_BEATS for n in STEM_NAMES),
    reason="real beats not present in beats/ (git-ignored)",
)


@pytest.mark.parametrize("song", list(REAL_BEATS))
def test_excerpt_format_and_stems(song):
    audio, sr, stems = load_real_beat(song)
    _, _, dur_s = REAL_BEATS[song]
    assert sr in (44100, 48000)
    assert audio.dtype == np.float32 and audio.shape == (round(dur_s * sr), 2)
    assert np.max(np.abs(audio)) == pytest.approx(PEAK, abs=1e-6)
    assert tuple(stems) == STEM_NAMES
    np.testing.assert_allclose(sum(stems.values()), audio, atol=1e-5)


@pytest.mark.parametrize("song", list(REAL_BEATS))
def test_every_stem_plays_through_the_excerpt(song):
    _, sr, stems = load_real_beat(song)
    for name, x in stems.items():
        n = len(x) // sr
        rms_db = 20 * np.log10(np.sqrt(np.mean(x[: n * sr].reshape(n, sr, 2) ** 2, axis=(1, 2))))
        assert np.all(rms_db > -45), f"{name} drops out in {song}"


@pytest.mark.parametrize("song", list(REAL_BEATS))
def test_deterministic(song):
    a, _, _ = load_real_beat(song)
    b, _, _ = load_real_beat(song)
    assert np.array_equal(a, b)
