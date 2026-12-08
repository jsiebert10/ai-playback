"""Write the demo beats for the app and the grader (issue #5).

    uv run python -m eval.make_demo_beats            # writes to data/demo_beats/
    uv run python -m eval.make_demo_beats --out DIR

WAVs under data/ are git-ignored, so the app (or the Docker build) runs this to get them.
Uses only the synthetic beats (no real tracks: those are commercial and not deployed).
Deterministic: running it twice gives byte-identical files.

    808_vanishes_on_phone.wav        grader tasks 1 and 2: fails on phone only
    808_vanishes_on_phone_clean.wav  same beat, healthy 808: passes everywhere
    pad_cancels_in_mono.wav          grader task 3: fails on club only
    pad_cancels_in_mono_clean.wav    same beat, healthy pad: passes everywhere
"""

import argparse
from pathlib import Path

import soundfile as sf

from eval.beatgen import Style, make_beat

OUT_DIR = Path(__file__).resolve().parent.parent / "data" / "demo_beats"

# file name -> (style, flaws)
DEMO_BEATS: dict[str, tuple[Style, tuple[str, ...]]] = {
    "808_vanishes_on_phone.wav": ("trap", ("pure_808",)),
    "808_vanishes_on_phone_clean.wav": ("trap", ()),
    "pad_cancels_in_mono.wav": ("reggaeton", ("pad_phase_flip",)),
    "pad_cancels_in_mono_clean.wav": ("reggaeton", ()),
}


def make_demo_beats(out_dir: Path = OUT_DIR) -> list[Path]:
    out_dir.mkdir(parents=True, exist_ok=True)
    written = []
    for name, (style, flaws) in DEMO_BEATS.items():
        audio, sr = make_beat(style, flaws=flaws)
        path = out_dir / name
        sf.write(path, audio, sr, subtype="PCM_16")  # 16-bit: plays in every browser
        written.append(path)
    return written


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--out", type=Path, default=OUT_DIR, help="output folder")
    args = parser.parse_args()
    for path in make_demo_beats(args.out):
        print(path)


if __name__ == "__main__":
    main()
