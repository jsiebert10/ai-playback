# Playback

Playback checks how a reggaeton or trap beat sounds where an artist will first play it: a phone speaker, earbuds and a car. It finds what breaks on each one, writes audio code to fix it, and re-tests every device before showing you the result.

**Live app:** https://ai-playback-git-442469318631.us-central1.run.app/ (sign in with a columbia.edu Google account)

## Try it: 3 tasks for the grader

The demo beats are 3 of Angel's own beats. Each one was broken in one known way, and a `clean` version of each is in the list too. Analyze takes about 20 s and a fix 20–60 s.

### 1. The 808 vanishes on a phone

1. Open the live app, pick **trap 808 vanishes on phone** in *Demo beat*, and click **Analyze**.
2. You should see **Phone** fail (0:00–0:19) and the other 3 devices pass. Pick the Phone tab and press play: the 808 is gone, but you can still hear the kick, hats and melody. Switch to **Original** to hear the 808 is really there.
3. Click **Fix it**. The progress shows each round of the fixer: writing audio code, running it, re-testing all 3 devices.
4. You should see all 3 devices pass, plus a recipe like "saturate the 808 below ~140 Hz and blend its harmonics back in at 250–1800 Hz". On Phone, flip **Before** / **After** (or press `A`): the 808 is back in *After*.

### 2. Harsh hi-hats on earbuds

1. Pick **trap harsh hats on earbuds** and click **Analyze**.
2. You should see only **Earbuds** fail, in several windows across the beat. On the Earbuds tab the hats sound sharp and loud.
3. Click **Fix it**. You should see all 3 devices pass, with a recipe that cuts a few dB around 4 kHz. *After* sounds smoother without losing the hats.

### 3. Boomy bass in the car, then approve and download

1. Pick **reggaeton boomy in car** and click **Analyze**.
2. You should see only **Car** fail. The Car tab sounds muddy, and the bass covers the kick.
3. Click **Fix it**. You should see all 3 devices pass, with a recipe that cuts the low end and keeps the 808 audible on a phone.
4. Click **Approve**. You should get **Download WAV** (the fixed beat; the original is untouched) and **Report** (findings, pass/fail per device before and after, and the recipe to redo it in a DAW). Or click **Try again** with a note like "keep more sub" and the fixer runs again with your note.

As a control, any of the `clean` beats should pass on all 3 devices with nothing to fix.

## Concepts from class

| Concept | Group | Where it lives |
|---|---|---|
| Parallel fan-out | Multi-Agent | `agents/__init__.py` (`analyze` runs the 3 device agents with `asyncio.gather`), `agents/device.py` |
| Generator/Critic | Multi-Agent | `agents/fixer.py`: the LLM writes the fix, deterministic measurements and the guardrail critique it, and the failures go back to the LLM |
| Structured output | Tools and Harnesses | `agents/llm.py` (`structured`, Pydantic schemas), used by `agents/device.py` and `agents/fixer.py` |
| Guardrails | Tools and Harnesses | `agents/guardrails.py` (do-no-harm check on every fix), `agents/skeptic.py` (drops findings no measurement backs) |
| Human-in-the-loop approval | Tools and Harnesses | `app.py` (`/approve`, `/reject` with a note that goes back to the fixer), `static/app.js` |
| Code execution in a sandbox | Coding Agents | `sandbox/__init__.py`, `sandbox/_runner.py` (no network, no secrets, time limit) |
| Offline eval suite (silver dataset, deterministic checks) | Evaluation | `eval/cases.py`, `eval/inject.py`, `eval/scoring.py` |
| pass@1, pass@k, pass^k | Evaluation | `eval/run_eval.py`, `eval/scoring.py`, results in `eval/results/` |

## How it works

```
Producer uploads a beat (WAV, up to 90 s) or picks a demo beat
        │  (in parallel)
        ├── Phone agent     does the 808 disappear?
        ├── Earbuds agent   are the hi-hats harsh?
        └── Car agent       is the low end boomy?
                │ findings
        Skeptic             drops any finding a measurement doesn't back up
                │
        Fixer               writes audio code, runs it in a sandbox, re-tests all 3 devices
                │           (up to 4 rounds; if nothing passes everywhere, it offers
                │            two versions and explains the tradeoff)
        Producer            listens before/after on each device, approves or rejects with a note
```

A few decisions worth knowing about:

- **Three devices, no club.** A producer sends a beat to an artist, and the artist's first listen is on a phone, earbuds or in the car. A club system came out early on: nobody hears a beat they were just sent in a club.

- **Measurements decide, the LLM explains.** Each device is a deterministic filter simulation (`sim/devices.py`), and pass/fail comes from measurements in 1-second windows (`sim/measure.py`). The LLM only turns failing windows into findings a producer can read. The skeptic is plain code: a finding survives only if a window in its time range actually failed, and its numbers and severity get rewritten from the measurements.
- **The fixer can't game the checks.** Deleting the low end or returning silence would technically pass every device. A do-no-harm guardrail (`agents/guardrails.py`) compares each fix against the original level, frequency bands and rhythm, and rejects versions that destroyed the beat.
- **The AI picks the fix, code sets the amount.** After the fixer's code runs, the app tries it at 0.5x to 2x strength (a wet/dry blend) and keeps the gentlest version that passes every device without tripping the guardrail. So most fixes pass in the first round, and none are overdone.
- **Generated code runs in a sandbox.** It runs in a separate process with a copy of the beat, no network, no environment variables and a time limit. On Cloud Run that uses Linux namespaces (`unshare`), and on macOS it uses `sandbox-exec` (`sandbox/`).
- **Listening is fair.** Every before/after render is loudness-matched to -16 LUFS, so the fix can't win just by being louder. The original upload is never modified.

## Results

Evaluation over 3 real beats × 6 cases (clean, each of the 3 flaws on its own, and two combinations), 3 runs each, 54 runs in total. Full report: [`eval/results/20261210-043227.md`](eval/results/20261210-043227.md).

| pass@1 | pass@3 | pass^3 | Detection recall | Unbacked findings | Fix passes on all 3 devices | Cost per beat | Fix time |
|:---:|:---:|:---:|:---:|:---:|:---:|:---:|:---:|
| 89% | 89% | 89% | 86% | 0% | 100% | $0.04 avg | 19 s avg |

A run counts as a pass when the flawed device is flagged, nothing unbacked is flagged, and the approved fix passes on all 3 devices without damaging the beat. The main miss is the pure-sub 808 flaw on one reggaeton beat (`problemon`), on its own and combined with boomy bass: its 808 already has almost nothing a phone speaker can play, so cutting it down to the sub barely changes what the phone outputs. Every flaw that was detected got fixed on all 3 devices, in every run, and no fix broke a device that was already passing.

## Run it locally

You need [uv](https://docs.astral.sh/uv/) and a GCP project with the Vertex AI API enabled.

```bash
uv sync                                    # Python 3.13 + dependencies in .venv
gcloud auth application-default login      # LLM credentials, no API key needed
gcloud config set project <your-gcp-project>

uv run app.py                              # http://localhost:8000
# or, with auto-reload while editing:
uv run uvicorn app:app --reload
```

Other commands:

```bash
uv run pytest                              # unit tests
uv run python -m eval.run_eval             # pass@k eval (--k, --only, --real, --no-fix)
uv run python -m eval.make_demo_beats --out /tmp/synthetic   # synthetic test beats (kept out of the app's list)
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
| `PRODUCT.md`       | Product brief                                                        |
| `DESIGN.md`        | Design doc (user story, design, evaluation, cost, metrics, risks)    |

Audio under `data/` is git-ignored, except for Angel's own demo beats (`trap_*`, `reggaeton_*`). The commercial reference beats used for testing stay local in `beats/`.

## Team

- Joaquin Siebert Sandoval
- Angel M Ortega
- Benjamin Fuentes
