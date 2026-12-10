# Playback

Playback checks how a reggaeton or trap beat sounds on the speakers people will actually play it on: a phone, earbuds, a car and a mono club system. It finds what breaks on each one, writes audio code to fix it, and re-tests every device before showing you the result.

**Live app:** https://ai-playback-git-442469318631.us-central1.run.app/ (sign in with a columbia.edu Google account)

## How it works

```
Producer uploads a beat (WAV, up to 90 s) or picks a demo beat
        │  (in parallel)
        ├── Phone agent     does the 808 disappear?
        ├── Earbuds agent   are the hi-hats harsh?
        ├── Car agent       is the low end boomy?
        └── Club agent      do parts cancel out in mono?
                │ findings
        Skeptic             drops any finding a measurement doesn't back up
                │
        Fixer               writes audio code, runs it in a sandbox, re-tests all 4 devices
                │           (up to 4 rounds; if nothing passes everywhere, it offers
                │            two versions and explains the tradeoff)
        Producer            listens before/after on each device, approves or rejects with a note
```

A few decisions worth knowing about:

- **Measurements decide, the LLM explains.** Each device is a deterministic filter simulation (`sim/devices.py`), and pass/fail comes from measurements in 1-second windows (`sim/measure.py`). The LLM only turns failing windows into findings a producer can read. The skeptic is plain code: a finding survives only if a window in its time range actually failed, and its numbers and severity get rewritten from the measurements.
- **The fixer can't game the checks.** Deleting the low end or returning silence would technically pass every device. A do-no-harm guardrail (`agents/guardrails.py`) compares each fix against the original level, frequency bands and rhythm, and rejects versions that destroyed the beat.
- **Generated code runs in a sandbox.** It runs in a separate process with a copy of the beat, no network, no environment variables and a time limit. On Cloud Run that uses Linux namespaces (`unshare`), and on macOS it uses `sandbox-exec` (`sandbox/`).
- **Listening is fair.** Every before/after render is loudness-matched to -16 LUFS, so the fix can't win just by being louder. The original upload is never modified.

## Results

Evaluation over 3 real beats × 7 cases (clean, each flaw injected on its own, and two combinations), 3 runs each. Full report: [`eval/results/20261209-173304.md`](eval/results/20261209-173304.md).

| pass@1 | pass@3 | pass^3 | Detection recall | Unbacked findings | Fix passes on all 4 devices | Cost per beat | Fix time |
|:---:|:---:|:---:|:---:|:---:|:---:|:---:|:---:|
| 86% | 90% | 81% | 88% | 0% | 94% | $0.09 avg | 44 s avg |

A run counts as a pass when the flawed device is flagged, nothing unbacked is flagged, and the approved fix passes on all 4 devices without damaging the beat. The main miss is a pure-sub 808 in kick-heavy reggaeton (`problemon`), where the kick fills the same band the phone check looks at.

## Run it locally

You need [uv](https://docs.astral.sh/uv/) and a GCP project with the Vertex AI API enabled.

```bash
uv sync                                    # Python 3.13 + dependencies in .venv
gcloud auth application-default login      # LLM credentials, no API key needed
gcloud config set project <your-gcp-project>

uv run uvicorn app:app --reload            # http://localhost:8000
```

Other commands:

```bash
uv run pytest                              # unit tests
uv run python -m eval.run_eval             # pass@k eval (--k, --only, --real, --no-fix)
uv run python -m eval.make_demo_beats      # regenerate synthetic demo beats
```

The model defaults to `vertex_ai/gemini-3.5-flash` and can be changed with `AGENT_MODEL`. See `.env.example` for the other overrides.

## Deployment

The app runs on Cloud Run (`ai-playback-git`, us-central1) behind IAP, which only lets in columbia.edu accounts. It runs with 2 GiB of memory, 2 CPUs and a 600 s request timeout, and is pinned to exactly one instance. Beats and fixer progress live in memory and `/tmp`, so a second instance wouldn't know about them.

## Repo layout

| Path                | What's in it                                                         |
| ------------------- | -------------------------------------------------------------------- |
| `app.py`            | FastAPI backend: analyze, fix, approve/reject, audio, download, report |
| `contracts.py`      | Shared types, devices and metric thresholds                          |
| `storage.py`        | Per-beat storage on disk (original, versions, renders, state)        |
| `agents/`           | Device agents, skeptic, fixer, guardrails, LLM wrapper               |
| `sim/`              | Device simulations and measurements                                  |
| `sandbox/`          | Isolated runner for the fixer's code                                 |
| `eval/`             | Flaw injection, synthetic beats, pass@k harness and results          |
| `static/`           | Frontend (plain HTML/CSS/JS, no build step)                          |
| `tests/`            | Unit tests                                                           |
| `data/demo_beats/`  | Demo beats shown in the app                                          |
| `docs/`             | Audio layer integration notes                                        |
| `PRODUCT.md`, `DESIGN.md` | Product brief and visual design system                         |

Audio under `data/` is git-ignored, except for Angel's own demo beats (`trap_*`, `reggaeton_*`). The commercial reference beats used for testing stay local in `beats/`.

## Team

- Joaquin Siebert Sandoval
- Angel M Ortega
- Benjamin Fuentes
