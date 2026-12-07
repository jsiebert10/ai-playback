"""Sandbox for the fixer's generated code (owner: Joaquín, issue #7).

The fixer writes Python that defines:

    def process(audio: np.ndarray, sr: int) -> np.ndarray:
        ...  # numpy, scipy and pyloudnorm are available

run_fix() executes it in a separate process that:
- gets a COPY of the beat as input.wav in a fresh temp folder; the original is never touched
- has no network, so no internet and no Cloud Run metadata server (= no service-account token)
- inherits no environment variables, so no credentials or API keys
- is killed after `timeout_s`, children included
Errors (traceback, bad shape, clipping, timeout) come back as text for the fixer to read.

OS isolation:
- Linux (Cloud Run gen2): `unshare` into new user, network, PID and mount namespaces. Only
  loopback exists, and /proc shows only the sandbox's own processes, so it cannot read the
  app's environment through /proc/<pid>/environ.
- macOS (local dev): `sandbox-exec` profile that also blocks reading the home folder and
  writing outside the temp folder.
- Neither available: refuse to run (SandboxUnavailable) unless SANDBOX_ALLOW_UNISOLATED=1,
  meant only for local dev on a machine where that is acceptable.
A Python-level socket block runs inside the child on every platform as a second layer.
"""

import functools
import os
import platform
import signal
import subprocess
import sys
import tempfile
from dataclasses import dataclass
from pathlib import Path

import numpy as np
import soundfile as sf

RUNNER = Path(__file__).with_name("_runner.py")
MAX_ERROR_CHARS = 4000  # enough for a traceback, small enough for the LLM prompt


class SandboxUnavailable(RuntimeError):
    """No OS isolation on this machine: a deployment problem, not something the fixer can fix."""


@dataclass
class SandboxResult:
    ok: bool
    audio: np.ndarray | None = None  # the fixed beat, same shape as the input
    error: str | None = None  # what went wrong, for the fixer to correct itself


def _macos_profile(workdir: Path) -> str:
    """Deny network, reads of the home folder and writes outside workdir.

    Python itself lives under the home folder (uv), so its install and the venv stay readable.
    """
    home = Path.home().resolve()
    readable = {Path(sys.prefix).resolve(), Path(sys.base_prefix).resolve(), RUNNER.parent}
    allow_read = " ".join(f'(subpath "{p}")' for p in sorted(map(str, readable)))
    return f"""(version 1)
(allow default)
(deny network*)
(deny file-read-data (subpath "{home}"))
(allow file-read-data {allow_read} (subpath "{workdir}"))
(deny file-write*)
(allow file-write* (subpath "{workdir}") (literal "/dev/null"))
"""


UNSHARE = ["unshare", "--user", "--map-root-user", "--net", "--pid", "--fork", "--mount-proc"]


@functools.cache
def _unshare_works() -> bool:
    try:
        probe = subprocess.run([*UNSHARE, "true"], check=False, capture_output=True, timeout=10)
    except (OSError, subprocess.TimeoutExpired):
        return False
    return probe.returncode == 0


def _command(workdir: Path) -> list[str]:
    cmd = [sys.executable, "-I", str(RUNNER.resolve()), str(workdir)]
    if platform.system() == "Darwin":
        return ["sandbox-exec", "-p", _macos_profile(workdir), *cmd]
    if platform.system() == "Linux" and _unshare_works():
        return [*UNSHARE, *cmd]
    if os.getenv("SANDBOX_ALLOW_UNISOLATED") == "1":
        return cmd
    raise SandboxUnavailable(
        "no OS isolation available (need sandbox-exec on macOS or unshare with user "
        "namespaces on Linux); refusing to run generated code"
    )


def run_fix(code: str, audio: np.ndarray, sr: int, timeout_s: float = 30) -> SandboxResult:
    with tempfile.TemporaryDirectory(prefix="fix-") as tmp:
        workdir = Path(tmp).resolve()
        sf.write(workdir / "input.wav", audio, sr, subtype="FLOAT")
        (workdir / "fix.py").write_text(code)
        env = {"PATH": "/usr/bin:/bin", "HOME": str(workdir), "TMPDIR": str(workdir)}
        proc = subprocess.Popen(
            _command(workdir),
            cwd=workdir,
            env=env,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            start_new_session=True,  # own process group, so a timeout kills its children too
        )
        try:
            _, stderr = proc.communicate(timeout=timeout_s)
        except subprocess.TimeoutExpired:
            os.killpg(proc.pid, signal.SIGKILL)
            proc.communicate()
            return SandboxResult(ok=False, error=f"timed out after {timeout_s:g} s")
        if proc.returncode != 0:
            error = (stderr or f"exit code {proc.returncode}").strip()
            return SandboxResult(ok=False, error=error[-MAX_ERROR_CHARS:])
        fixed, _ = sf.read(workdir / "output.wav", dtype="float32", always_2d=True)
        return SandboxResult(ok=True, audio=fixed)


__all__ = ["SandboxResult", "SandboxUnavailable", "run_fix"]
