# ai-playback: Beat Translation Agent (working name)

An agent that checks how a reggaeton or trap beat sounds on the speakers it will really be played on:
phone, earbuds, car and a mono club system. It finds what breaks, fixes it, and re-tests every device.

## Planned architecture

```
Producer uploads beat (WAV, max 90 s)
        │  (in parallel)
        ├── Phone agent     808 vanishes?
        ├── Earbuds agent   harsh hi-hats?
        ├── Car agent       boomy low end?
        └── Club agent      parts cancel in mono?
                │ findings
        Skeptic agent   drops findings with no measurement behind them
                │
        Fixer agent     writes audio code, runs it in a sandbox, re-tests all 4 devices
                │       (loops until all pass, or offers two options with the tradeoff)
        Producer approves   before/after on every device
```

## Repo layout

| Folder              | What goes there                                                        |
| ------------------- | ---------------------------------------------------------------------- |
| `agents/`           | Device agents, skeptic, fixer, orchestration loop                      |
| `sim/`              | Device simulation (impulse responses) and measurements, deterministic  |
| `sandbox/`          | Isolated runner for the fixer's code: no network, no secrets, time limit |
| `eval/`             | Injected-flaw beats and pass@3 / pass^3 evaluation                     |
| `tests/`            | Unit tests                                                             |
| `static/`           | Before/after comparison screen                                         |
| `data/irs/`         | Device impulse responses / headphone curves                            |
| `data/demo_beats/`  | Demo beats for the grader tasks                                        |

Audio files under `data/` are git-ignored except `data/irs/`, so big WAVs don't end up in the repo.

## Setup

Requirements: [uv](https://docs.astral.sh/uv/) and a GCP project with the Vertex AI API enabled.

```bash
uv sync                                    # creates .venv with Python 3.12 and installs deps
gcloud auth application-default login      # LLM credentials (no API key needed)
gcloud config set project <your-gcp-project>
```

LiteLLM picks up those credentials on its own; models are called as `vertex_ai/<model>`.
See `.env.example` for optional overrides.

## Team

- Joaquin Siebert
- Angel
- _(third teammate)_
