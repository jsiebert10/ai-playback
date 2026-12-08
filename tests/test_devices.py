import numpy as np
import pytest

from contracts import DEVICES
from eval.beatgen import make_beat
from eval.real_beats import BEATS_DIR, REAL_BEATS, STEM_NAMES, load_real_beat
from sim import simulate

SR = 44100
HAVE_REAL = all((BEATS_DIR / f"{s}_{n}.wav").exists() for s in REAL_BEATS for n in STEM_NAMES)


def _beats():
    """Real reference beats when present (git-ignored), synthetic ones always."""
    beats = [("synthetic_" + s, make_beat(s)) for s in ("reggaeton", "trap")]
    if HAVE_REAL:
        beats += [(s, load_real_beat(s)[:2]) for s in REAL_BEATS]
    return beats


BEATS = _beats()
BEAT_IDS = [name for name, _ in BEATS]


def _sine(freq, sr=SR, seconds=2.0, amp=0.25):
    t = np.arange(int(seconds * sr)) / sr
    x = amp * np.sin(2 * np.pi * freq * t)
    return np.column_stack([x, x]).astype(np.float32)


def _gain_db(device, freq, sr=SR):
    """Steady-state gain of `device` at `freq`, ignoring the edges."""
    x = _sine(freq, sr)
    y = simulate(x, sr, device).astype(np.float64)
    mid = slice(len(x) // 4, 3 * len(x) // 4)
    rms = np.sqrt(np.mean(y[mid] ** 2)) / np.sqrt(np.mean(x[mid].astype(float) ** 2))
    return 20 * np.log10(rms)


def _band_energy(x, sr, lo, hi):
    spec = np.abs(np.fft.rfft(x.astype(np.float64), axis=0)) ** 2
    f = np.fft.rfftfreq(len(x), 1 / sr)
    return spec[(f >= lo) & (f < hi)].sum()


@pytest.mark.parametrize("device", DEVICES)
@pytest.mark.parametrize(("name", "beat"), BEATS, ids=BEAT_IDS)
def test_deterministic(device, name, beat):
    audio, sr = beat
    assert np.array_equal(simulate(audio, sr, device), simulate(audio, sr, device))


@pytest.mark.parametrize("device", DEVICES)
@pytest.mark.parametrize(("name", "beat"), BEATS, ids=BEAT_IDS)
def test_shape_dtype_range(device, name, beat):
    audio, sr = beat
    out = simulate(audio, sr, device)
    assert out.shape == audio.shape and out.dtype == np.float32
    assert np.all(np.isfinite(out)) and np.max(np.abs(out)) <= 1.0


@pytest.mark.parametrize("device", DEVICES)
def test_48k_and_input_untouched(device):
    audio, sr = make_beat("trap", sr=48000)
    before = audio.copy()
    out = simulate(audio, sr, device)
    assert out.shape == audio.shape and out.dtype == np.float32
    assert np.array_equal(audio, before)


@pytest.mark.parametrize(("name", "beat"), BEATS, ids=BEAT_IDS)
def test_phone_removes_energy_below_150hz(name, beat):
    audio, sr = beat
    out = simulate(audio, sr, "phone")
    before = _band_energy(audio.mean(axis=1), sr, 20, 150)
    after = _band_energy(out[:, 0], sr, 20, 150)
    assert 10 * np.log10(after / before) < -25  # "almost no energy below 150 Hz"
    assert _gain_db("phone", 60) < -35  # an 808 fundamental is essentially gone
    assert abs(_gain_db("phone", 1000)) < 0.5  # mids untouched


def test_phone_is_mono():
    audio, sr = make_beat("reggaeton")
    out = simulate(audio, sr, "phone")
    assert np.array_equal(out[:, 0], out[:, 1])


@pytest.mark.parametrize(("name", "beat"), BEATS, ids=BEAT_IDS)
def test_club_is_exact_mono_sum(name, beat):
    audio, sr = beat
    out = simulate(audio, sr, "club")
    assert np.array_equal(out[:, 0], out[:, 1])
    expected = (0.5 * (audio[:, 0].astype(np.float64) + audio[:, 1])).astype(np.float32)
    np.testing.assert_array_equal(out[:, 0], expected)


def test_club_cancels_opposite_polarity():
    x = _sine(1000)
    x[:, 1] *= -1
    assert np.max(np.abs(simulate(x, SR, "club"))) < 1e-7


def test_earbuds_peak_near_4_5khz():
    rel = _gain_db("earbuds", 4500) - _gain_db("earbuds", 500)
    assert rel == pytest.approx(4.0, abs=0.3)
    assert _gain_db("earbuds", 4500) > _gain_db("earbuds", 3000) > _gain_db("earbuds", 1000)


def test_car_boosts_40_to_80hz():
    rel = _gain_db("car", 60) - _gain_db("car", 1000)
    assert rel == pytest.approx(7.0, abs=0.3)
    for f in (40, 80):
        assert _gain_db("car", f) - _gain_db("car", 1000) > 3.0


def test_bad_input():
    with pytest.raises(ValueError):
        simulate(np.zeros(1000, dtype=np.float32), SR, "phone")
    with pytest.raises(ValueError):
        simulate(np.zeros((1000, 2), dtype=np.float32), SR, "boombox")


def test_tiny_input_does_not_crash():
    for device in DEVICES:
        out = simulate(np.zeros((5, 2), dtype=np.float32), SR, device)
        assert out.shape == (5, 2)
