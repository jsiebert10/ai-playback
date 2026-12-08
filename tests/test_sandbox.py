import platform
from pathlib import Path

import numpy as np
import pytest

from sandbox import run_fix

SR = 44100
BEAT = (np.random.default_rng(0).standard_normal((SR, 2)) * 0.1).astype(np.float32)
macos_only = pytest.mark.skipif(platform.system() != "Darwin", reason="OS sandbox is macOS-only")


def fix(body: str) -> str:
    return f"def process(audio, sr):\n    {body}\n"


def test_runs_valid_code_and_returns_the_fixed_audio():
    r = run_fix(fix("return audio * 0.5"), BEAT, SR)
    assert r.ok and r.error is None
    np.testing.assert_allclose(r.audio, BEAT * 0.5)


def test_original_is_never_modified():
    before = BEAT.copy()
    run_fix(fix("audio[:] = 0; return audio"), BEAT, SR)
    np.testing.assert_array_equal(BEAT, before)


def test_errors_come_back_as_text_for_the_fixer():
    r = run_fix(fix("return audio.nope()"), BEAT, SR)
    assert not r.ok and "AttributeError" in r.error and "fix.py" in r.error


@pytest.mark.parametrize(
    ("body", "expected"),
    [
        ("return audio * 100", "output clips"),
        ("return audio[:, 0]", "shape"),
        ("return audio * float('nan')", "NaN"),
    ],
)
def test_rejects_bad_output(body, expected):
    r = run_fix(fix(body), BEAT, SR)
    assert not r.ok and expected in r.error


def test_no_network():
    r = run_fix("import socket\n" + fix("socket.create_connection(('8.8.8.8', 53))"), BEAT, SR)
    assert not r.ok and "network access is disabled" in r.error


def test_no_environment_variables():
    r = run_fix("import os\n" + fix("raise RuntimeError(sorted(os.environ))"), BEAT, SR)
    assert "GOOGLE" not in r.error and "VIRTUAL_ENV" not in r.error and "PATH" in r.error


def test_time_limit():
    r = run_fix(fix("while True: pass"), BEAT, SR, timeout_s=2)
    assert not r.ok and "timed out" in r.error


@macos_only
def test_cannot_read_the_home_folder():
    secret = Path(__file__).resolve()  # any file under the home folder
    if not secret.is_relative_to(Path.home().resolve()):
        pytest.skip("repo is checked out outside the home folder")
    r = run_fix(fix(f"open({str(secret)!r}).read()"), BEAT, SR)
    assert not r.ok and "Operation not permitted" in r.error


@macos_only
def test_cannot_write_outside_its_folder(tmp_path):
    target = tmp_path / "escaped.txt"
    r = run_fix(fix(f"open({str(target)!r}, 'w').write('x')"), BEAT, SR)
    assert not r.ok and not target.exists()
