import numpy as np
import pytest

from contracts import DEVICES
from eval.beatgen import make_beat
from eval.inject import FLAWS
from eval.real_beats import BEATS_DIR, REAL_BEATS, STEM_NAMES, load_real_beat
from sim import THRESHOLDS, WINDOW_S, measure

SR = 44100
HAVE_REAL = all((BEATS_DIR / f"{s}_{n}.wav").exists() for s in REAL_BEATS for n in STEM_NAMES)

# Which flaws each beat is expected to catch (flaw -> device it must fail on).
# Known gaps, documented in sim/measure.py and sim/__init__.py:
#   pure_808 on problemon (its 808 has almost nothing a phone can play).
ALL = set(FLAWS)
CATCHES = {
    "synthetic_reggaeton": ALL,
    "synthetic_trap": ALL,
    "problemon": ALL - {"pure_808"},
    "badbo": ALL,
    "deiv": ALL,
}
# Devices a flaw may ALSO fail on besides its own (bass_masking is "too much bass" on club;
# on the phone, a boosted sub with no harmonics is mostly bass the phone can't play).
ALSO_FAILS = {"boomy_low_end": {"club", "phone"}}


def _load(name, flaws=()):
    if name.startswith("synthetic_"):
        return make_beat(name.removeprefix("synthetic_"), flaws=list(flaws))
    audio, sr, _ = load_real_beat(name, flaws=list(flaws))
    return audio, sr


BEATS = ["synthetic_reggaeton", "synthetic_trap"] + (list(REAL_BEATS) if HAVE_REAL else [])


def _failing_devices(audio, sr):
    return {d for d in DEVICES if not all(m.passed for m in measure(d, audio, sr))}


@pytest.mark.parametrize("device", DEVICES)
def test_deterministic(device):
    audio, sr = make_beat("trap")
    a = [m.model_dump() for m in measure(device, audio, sr)]
    b = [m.model_dump() for m in measure(device, audio, sr)]
    assert a == b


@pytest.mark.parametrize("device", DEVICES)
@pytest.mark.parametrize("name", BEATS)
def test_loudness_invariance(device, name):
    audio, sr = _load(name)
    quieter = (audio * 10 ** (-6 / 20)).astype(np.float32)  # -6 dB (louder would clip)
    for m1, m2 in zip(measure(device, audio, sr), measure(device, quieter, sr), strict=True):
        v1 = np.array([w.value for w in m1.windows])
        v2 = np.array([w.value for w in m2.windows])
        np.testing.assert_allclose(v1, v2, atol=0.05)


@pytest.mark.parametrize("device", DEVICES)
def test_silence_is_finite_and_passes(device):
    silence = np.zeros((SR * 10, 2), dtype=np.float32)
    for m in measure(device, silence, SR):
        assert len(m.windows) == 10
        assert all(np.isfinite(w.value) for w in m.windows)
        assert m.passed  # nothing to complain about in silence


@pytest.mark.parametrize("device", DEVICES)
def test_windows_cover_the_whole_beat(device):
    audio, sr = make_beat("reggaeton", duration_s=2.5)
    for m, t in zip(measure(device, audio, sr), THRESHOLDS[device], strict=True):
        assert m.metric == t.metric
        starts = [w.start_s for w in m.windows]
        assert starts == pytest.approx([0.0, WINDOW_S, 2 * WINDOW_S])
        assert m.windows[-1].end_s == pytest.approx(2.5)  # last window is shorter
        assert all(np.isfinite(w.value) for w in m.windows)


@pytest.mark.parametrize("device", DEVICES)
def test_tiny_and_empty_input(device):
    for n in (0, 1, 100):
        ms = measure(device, np.zeros((n, 2), dtype=np.float32), SR)
        assert all(len(m.windows) == 1 and np.isfinite(m.windows[0].value) for m in ms)


def test_input_untouched_and_bad_shape():
    audio, sr = make_beat("trap")
    before = audio.copy()
    measure("club", audio, sr)
    assert np.array_equal(audio, before)
    with pytest.raises(ValueError):
        measure("phone", np.zeros(1000, dtype=np.float32), SR)


@pytest.mark.parametrize("name", BEATS)
def test_clean_beat_passes_every_device(name):
    assert _failing_devices(*_load(name)) == set()


@pytest.mark.parametrize("flaw", list(FLAWS))
@pytest.mark.parametrize("name", BEATS)
def test_flaw_fails_only_its_device(name, flaw):
    if flaw not in CATCHES[name]:
        pytest.skip(f"known gap: {flaw} on {name}")
    own = FLAWS[flaw].device
    failing = _failing_devices(*_load(name, [flaw]))
    assert own in failing
    assert failing - {own} <= ALSO_FAILS.get(flaw, set())
