# Audio layer: integration notes

Issues #3, #4, #5 · Owner: Angel · For Integration 1 (#13)

## TL;DR

- `from sim import simulate, measure, THRESHOLDS, WINDOW_S` now runs the real implementation. The signatures in `contracts.py` are unchanged.
- **The phone now has 2 metrics**: `808_energy_survival` (unchanged name) and a new one, `808_note_survival`. The agents in `agents/device.py` iterate over whatever `measure()` returns, so they need no change. Anything that hard-codes "one metric per device" (the UI, for example) should loop instead.
- Demo beats for the grader: `uv run python -m eval.make_demo_beats` writes them to `data/demo_beats/`. **Ben:** WAVs there are git-ignored, so run this in the Docker build (see below).
- `measure()` on all 4 devices takes about 0.3 s for a 12 s beat and about 0.5 s for 20 s.

## API

```python
from sim import simulate, measure, THRESHOLDS, WINDOW_S

out = simulate(audio, sr, "phone")         # (n, 2) float32 in -> (n, 2) float32 out
ms = measure("phone", audio, sr)           # list[Measurement], one per metric in THRESHOLDS["phone"]
```

- Audio follows the contract: float32, shape `(n_samples, 2)`, values in [-1, 1], `sr` is 44100 or 48000.
- Deterministic: the same input always gives the same output.
- Level-independent: turning the beat up or down doesn't change any value (tested at -6 dB).
- `WINDOW_S = 1.0`. Windows cover 0 to the end of the beat; the last one can be shorter.

## Devices (`sim/devices.py`)

| Device | Simulation |
|---|---|
| phone | mono sum, 200 Hz high-pass (24 dB/oct), gentle roll-off above 10 kHz |
| earbuds | +4 dB bump around 4.5 kHz (simple approximation, not an AutoEq curve yet) |
| car | +7 dB around 60 Hz (40–80 Hz) |
| club | exact mono sum `0.5 * (L + R)` on both channels |

## Metrics and limits (`sim/measure.py`, `sim/__init__.py`)

All values are in dB and compare two parts of the same beat.

| Device | Metric | Passes if | Limit | What it means |
|---|---|---|---|---|
| phone | `808_energy_survival` | value ≥ limit | -20 | How loud the bass is on the phone (70–250 Hz) vs everything else the phone plays |
| phone | `808_note_survival` | value ≥ limit | -35.5 | How much of the beat's *own* 808 the phone still plays (its harmonics on the phone vs the 808 note itself), so a busy mix doesn't fail a healthy 808. A clean sub with no saturation fails. Ignores the kick, which has no pitch and doesn't hold |
| earbuds | `harsh_peak_3_6khz` | value ≤ limit | 5 | Loudest band in 3–6 kHz vs the 1–2 kHz level |
| car | `low_end_over_kick` | value ≤ limit | 23.2 | 40–80 Hz vs 200 Hz–2 kHz |
| club | `mono_level_loss` | value ≤ limit | 10 | Worst band (200 Hz–8 kHz) loss when summed to mono |
| club | `bass_masking` | value ≤ limit | 18.5 | 40–120 Hz vs 300 Hz–3 kHz |

**Why two phone metrics:** in kick-heavy reggaeton the kick fills the same range as the 808's audible part, so the loudness metric doesn't notice when the 808 disappears. The notes metric catches that case. The loudness metric is better on very deep trap 808s. The phone fails if either one fails.

**Phone values are smoothed:** each window's value is the median of the 5 windows around it. Without that, a single quiet second would flag a healthy 808.

**How the limits were set:** run `uv run python -m eval.calibrate` on 3 real beats and 2 synthetic ones, clean vs every flaw, using each beat's worst window. Each limit sits between the worst clean value and the best flawed value. Most margins are 1–2 dB, so new beats may need a recalibration.

### Windows where a metric doesn't apply

Silent windows, and phone windows with no 808, get a value **1 dB on the passing side of the limit**. The contract has no "not applicable" value yet. See open item 1.

## Flaw injection (`eval/inject.py`): for the eval (#11)

```python
from eval.beatgen import make_beat
from eval.inject import FLAWS

audio, sr = make_beat("trap", flaws=["pure_808"])   # "reggaeton" or "trap", about 12 s
FLAWS["pure_808"].device                              # -> "phone": the device it must fail on
```

| Flaw | What it does | Fails on |
|---|---|---|
| `pure_808` | 808 reduced to sub only (below 70 Hz) | phone |
| `pad_phase_flip` | pad cancels completely in mono | club |
| `harsh_hats` | +8 dB on the hats around 4 kHz | earbuds |
| `boomy_low_end` | +10 dB on the 808 around 50 Hz | car (and club `bass_masking`) |

## Demo beats (`eval/make_demo_beats.py`)

```bash
uv run python -m eval.make_demo_beats          # or: --out some/dir
```

| File | Should fail on |
|---|---|
| `808_vanishes_on_phone.wav` | phone only (grader tasks 1 and 2) |
| `808_vanishes_on_phone_clean.wav` | nothing |
| `pad_cancels_in_mono.wav` | club only (grader task 3) |
| `pad_cancels_in_mono_clean.wav` | nothing |

- They're built from the synthetic beats, so there are no licensing issues. The output is byte-identical every run, in 16-bit WAV format.
- **Docker (#12):** add a build step after installing dependencies, for example `RUN uv run python -m eval.make_demo_beats`.
- `tests/test_demo_beats.py` checks that each file fails exactly where the table says.

## Real reference beats (local only)

`eval/real_beats.py` loads excerpts of 3 real tracks from `beats/`, split into bass, drums and instruments stems. They're commercial, so `beats/` is git-ignored and they never ship. The real-beat tests skip when the files are missing, so CI runs on the synthetic beats only.

## Known gaps

- `pure_808` isn't caught on one real reggaeton beat. Its 808 has almost nothing a phone speaker can play, so cutting it barely changes the phone output.
- The earbuds curve is a simple bump, not real AutoEq data.

## Open items for the team

1. `value: float | None` in `WindowValue`, for windows where a metric doesn't apply. That would replace the "limit ± 1 dB" placeholder.
2. `Measurement.passed` and `FixOption.passes_everywhere` are plain `@property`, so they're missing from API JSON. `@computed_field` would fix it.
