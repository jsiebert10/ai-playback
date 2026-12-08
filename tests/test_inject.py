import numpy as np
import pytest

from eval.beatgen import PEAK, make_beat
from eval.inject import FLAWS, apply_flaws, stem_for
from eval.real_beats import BEATS_DIR, REAL_BEATS, STEM_NAMES, load_real_beat
from sim import simulate

HAVE_REAL = all((BEATS_DIR / f"{s}_{n}.wav").exists() for s in REAL_BEATS for n in STEM_NAMES)
real_only = pytest.mark.skipif(not HAVE_REAL, reason="real beats not present in beats/")


def _sources():
    """(id, stems, sr) for every beat we can load: synthetic always, real when present."""
    out = []
    for style in ("reggaeton", "trap"):
        _, sr, stems = make_beat(style, stems=True)
        out.append((f"synthetic_{style}", stems, sr))
    if HAVE_REAL:
        for song in REAL_BEATS:
            _, sr, stems = load_real_beat(song)
            out.append((song, stems, sr))
    return out


SOURCES = _sources()
SOURCE_IDS = [s[0] for s in SOURCES]


def _band_db(x, sr, lo, hi):
    spec = np.abs(np.fft.rfft(np.asarray(x, dtype=np.float64), axis=0)) ** 2
    f = np.fft.rfftfreq(len(x), 1 / sr)
    return 10 * np.log10(spec[(f >= lo) & (f < hi)].sum() + 1e-20)


@pytest.mark.parametrize("flaw", list(FLAWS))
@pytest.mark.parametrize(("name", "stems", "sr"), SOURCES, ids=SOURCE_IDS)
def test_flaw_touches_only_its_stem(flaw, name, stems, sr):
    before = {k: v.copy() for k, v in stems.items()}
    out = apply_flaws(stems, sr, [flaw])
    target = stem_for(stems, FLAWS[flaw].role)
    for k in stems:
        assert np.array_equal(stems[k], before[k]), "input was modified"
        assert out[k].shape == stems[k].shape
        if k == target:
            assert not np.allclose(out[k], stems[k])
        else:
            np.testing.assert_array_equal(out[k], stems[k].astype(np.float64))


@pytest.mark.parametrize("flaw", list(FLAWS))
@pytest.mark.parametrize(("name", "stems", "sr"), SOURCES, ids=SOURCE_IDS)
def test_deterministic(flaw, name, stems, sr):
    a, b = apply_flaws(stems, sr, [flaw]), apply_flaws(stems, sr, [flaw])
    assert all(np.array_equal(a[k], b[k]) for k in a)


@pytest.mark.parametrize(("name", "stems", "sr"), SOURCES, ids=SOURCE_IDS)
def test_pure_808_removes_bass_harmonics(name, stems, sr):
    bass = stem_for(stems, "bass")
    x, y = stems[bass].mean(axis=1), apply_flaws(stems, sr, ["pure_808"])[bass].mean(axis=1)
    assert _band_db(y, sr, 150, 800) - _band_db(x, sr, 150, 800) < -15  # harmonics gone
    assert abs(_band_db(y, sr, 30, 50) - _band_db(x, sr, 30, 50)) < 1.0  # sub kept


@pytest.mark.parametrize(("name", "stems", "sr"), SOURCES, ids=SOURCE_IDS)
def test_pad_phase_flip_cancels_in_mono(name, stems, sr):
    pad = stem_for(stems, "pad")
    flipped = apply_flaws(stems, sr, ["pad_phase_flip"])[pad].astype(np.float32)
    assert np.max(np.abs(simulate(flipped, sr, "club"))) == 0.0  # vanishes on a mono system
    np.testing.assert_array_equal(flipped[:, 0], stems[pad][:, 0])  # left untouched


@pytest.mark.parametrize(("name", "stems", "sr"), SOURCES, ids=SOURCE_IDS)
def test_harsh_hats_boosts_4khz(name, stems, sr):
    hats = stem_for(stems, "hats")
    x, y = stems[hats].mean(axis=1), apply_flaws(stems, sr, ["harsh_hats"])[hats].mean(axis=1)
    assert 6.0 < _band_db(y, sr, 3500, 4500) - _band_db(x, sr, 3500, 4500) < 8.5
    assert abs(_band_db(y, sr, 200, 500) - _band_db(x, sr, 200, 500)) < 1.0


@pytest.mark.parametrize(("name", "stems", "sr"), SOURCES, ids=SOURCE_IDS)
def test_boomy_low_end_boosts_50hz(name, stems, sr):
    bass = stem_for(stems, "bass")
    x, y = stems[bass].mean(axis=1), apply_flaws(stems, sr, ["boomy_low_end"])[bass].mean(axis=1)
    assert 6.0 < _band_db(y, sr, 40, 60) - _band_db(x, sr, 40, 60) < 10.5
    assert abs(_band_db(y, sr, 500, 1000) - _band_db(x, sr, 500, 1000)) < 1.0


def test_unknown_flaw_and_missing_role():
    _, sr, stems = make_beat("trap", stems=True)
    with pytest.raises(ValueError):
        apply_flaws(stems, sr, ["too_much_cowbell"])
    with pytest.raises(KeyError):
        apply_flaws({"vocals": stems["pad"]}, sr, ["pad_phase_flip"])


@pytest.mark.parametrize("flaw", list(FLAWS))
def test_make_beat_with_flaw(flaw):
    audio, _, stems = make_beat("reggaeton", flaws=[flaw], stems=True)
    clean, _ = make_beat("reggaeton")
    assert audio.dtype == np.float32 and audio.shape == clean.shape
    assert np.max(np.abs(audio)) == pytest.approx(PEAK, abs=1e-6)
    np.testing.assert_allclose(sum(stems.values()), audio, atol=1e-5)
    assert not np.allclose(audio, clean)


@real_only
@pytest.mark.parametrize("flaw", list(FLAWS))
@pytest.mark.parametrize("song", list(REAL_BEATS))
def test_load_real_beat_with_flaw(song, flaw):
    audio, _, stems = load_real_beat(song, flaws=[flaw])
    clean, _, _ = load_real_beat(song)
    assert audio.dtype == np.float32 and audio.shape == clean.shape
    assert np.max(np.abs(audio)) == pytest.approx(PEAK, abs=1e-6)
    np.testing.assert_allclose(sum(stems.values()), audio, atol=1e-5)
