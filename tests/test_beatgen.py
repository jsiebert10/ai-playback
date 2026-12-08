import numpy as np
import pytest

from eval.beatgen import DURATION_S, PEAK, SR, STEM_NAMES, STYLES, make_beat


@pytest.mark.parametrize("style", STYLES)
def test_deterministic(style):
    a, _ = make_beat(style)
    b, _ = make_beat(style)
    assert np.array_equal(a, b)


@pytest.mark.parametrize("style", STYLES)
def test_contract_format(style):
    audio, sr = make_beat(style)
    assert sr == SR
    assert audio.dtype == np.float32
    assert audio.shape == (int(DURATION_S * SR), 2)
    assert np.all(np.isfinite(audio))
    assert np.max(np.abs(audio)) == pytest.approx(PEAK, abs=1e-6)
    assert np.max(np.abs(audio)) < 1.0


def test_48k():
    audio, sr = make_beat("trap", sr=48000)
    assert sr == 48000 and audio.shape == (int(DURATION_S * 48000), 2)


def test_styles_differ():
    a, _ = make_beat("reggaeton")
    b, _ = make_beat("trap")
    assert not np.allclose(a, b)


@pytest.mark.parametrize("style", STYLES)
def test_stems_sum_to_mix(style):
    audio, _, stems = make_beat(style, stems=True)
    assert tuple(stems) == STEM_NAMES
    for x in stems.values():
        assert x.shape == audio.shape and x.dtype == np.float32
        assert np.max(np.abs(x)) > 0
    np.testing.assert_allclose(sum(stems.values()), audio, atol=1e-5)


@pytest.mark.parametrize("style", STYLES)
def test_pad_is_wide_but_mostly_correlated(style):
    _, _, stems = make_beat(style, stems=True)
    pad = stems["pad"].astype(np.float64)
    assert not np.allclose(pad[:, 0], pad[:, 1])
    corr = np.corrcoef(pad[:, 0], pad[:, 1])[0, 1]
    assert 0.5 < corr < 0.999  # wide, but the core survives a mono sum


@pytest.mark.parametrize("style", STYLES)
def test_other_stems_are_centered(style):
    _, _, stems = make_beat(style, stems=True)
    for name in ("808", "kick", "snare", "hats"):
        assert np.array_equal(stems[name][:, 0], stems[name][:, 1])


def test_unknown_style_and_bad_sr():
    with pytest.raises(ValueError):
        make_beat("polka")
    with pytest.raises(ValueError):
        make_beat("trap", sr=22050)


def test_unknown_flaw():
    with pytest.raises(ValueError):
        make_beat("trap", flaws=("too_much_cowbell",))
