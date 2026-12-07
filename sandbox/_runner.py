"""Runs inside the sandboxed child process. Do not import this from the app.

Usage: python -I _runner.py <workdir>
Reads <workdir>/fix.py and <workdir>/input.wav, calls process(audio, sr), checks the result
and writes <workdir>/output.wav. Any problem goes to stderr with exit code 1.
"""

import socket
import sys
import traceback
from pathlib import Path


def block_network() -> None:
    """Second layer on top of the OS sandbox: any socket use fails loudly."""

    message = "network access is disabled in the sandbox"

    def refuse(*args, **kwargs):
        raise PermissionError(message)

    class NoSocket(socket.socket):  # a class, so modules that subclass socket still import
        def __init__(self, *args, **kwargs):
            raise PermissionError(message)

    socket.socket = NoSocket  # type: ignore[misc]
    socket.create_connection = refuse  # type: ignore[assignment]
    socket.getaddrinfo = refuse  # type: ignore[assignment]


def main(workdir: Path) -> int:
    import numpy as np
    import soundfile as sf

    audio, sr = sf.read(workdir / "input.wav", dtype="float32", always_2d=True)
    code = (workdir / "fix.py").read_text()
    block_network()

    namespace: dict = {"__name__": "fix"}
    try:
        exec(compile(code, "fix.py", "exec"), namespace)  # noqa: S102 -- the point of the sandbox
        process = namespace.get("process")
        if not callable(process):
            raise TypeError("fix.py must define process(audio, sr) -> np.ndarray")
        out = process(audio.copy(), sr)
    except Exception:  # noqa: BLE001 -- any error goes back to the fixer
        traceback.print_exc()
        return 1

    out = np.asarray(out)
    problems = []
    if out.shape != audio.shape:
        problems.append(f"output shape {out.shape} != input shape {audio.shape}")
    elif not np.all(np.isfinite(out)):
        problems.append("output contains NaN or inf")
    elif (peak := float(np.max(np.abs(out)))) > 1.0:
        problems.append(f"output clips: peak is {peak:.3f}, must stay within [-1, 1]")
    if problems:
        print("\n".join(problems), file=sys.stderr)
        return 1

    sf.write(workdir / "output.wav", out.astype(np.float32), sr, subtype="FLOAT")
    return 0


if __name__ == "__main__":
    sys.exit(main(Path(sys.argv[1])))
