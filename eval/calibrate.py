"""Print every metric for clean vs flawed beats, to choose the limits in sim.THRESHOLDS.

    uv run python -m eval.calibrate

For each beat and each version (clean + every flaw) it prints, per metric, the WORST window
(lowest for "min" metrics, highest for "max" metrics), since one failing window fails the
device. Real beats are included when present in beats/ (git-ignored).
"""

import numpy as np

from contracts import DEVICES
from eval.beatgen import make_beat
from eval.inject import FLAWS
from eval.real_beats import BEATS_DIR, REAL_BEATS, STEM_NAMES, load_real_beat
from sim import THRESHOLDS, measure


def beats() -> list[str]:
    names = [f"synthetic_{s}" for s in ("reggaeton", "trap")]
    for song in REAL_BEATS:
        if all((BEATS_DIR / f"{song}_{n}.wav").exists() for n in STEM_NAMES):
            names.append(song)
    return names


def load(name: str, flaws: list[str]):
    if name.startswith("synthetic_"):
        return make_beat(name.removeprefix("synthetic_"), flaws=flaws)
    audio, sr, _ = load_real_beat(name, flaws=flaws)
    return audio, sr


def worst_values(audio: np.ndarray, sr: int) -> dict[str, float]:
    out = {}
    for device in DEVICES:
        for m in measure(device, audio, sr):
            vals = [w.value for w in m.windows]
            out[m.metric] = min(vals) if m.threshold.direction == "min" else max(vals)
    return out


def main() -> None:
    metrics = [t for d in DEVICES for t in THRESHOLDS[d]]
    header = "".join(f"{t.metric[:19]:>20s}" for t in metrics)
    limits = "".join(
        f"{('>=' if t.direction == 'min' else '<=') + f'{t.limit:g}':>20s}" for t in metrics
    )
    for name in beats():
        print(f"\n== {name}   (worst window per metric)")
        print(f"{'':16s}{header}")
        print(f"{'limit':16s}{limits}")
        for version in ("clean", *FLAWS):
            vals = worst_values(*load(name, [] if version == "clean" else [version]))
            cells = ""
            for t in metrics:
                v = vals[t.metric]
                mark = " " if t.passes(v) else "x"
                cells += f"{v:19.1f}{mark}"
            print(f"{version:16s}{cells}")
    print("\nx = fails the current limit. Expected: clean passes all; each flaw fails only on")
    print("its own device: " + ", ".join(f"{f} -> {fl.device}" for f, fl in FLAWS.items()))


if __name__ == "__main__":
    main()
