# Playback

Playback checks how a reggaeton or trap beat sounds where an artist will first hear it: a phone speaker, earbuds and a car. Three device agents find what breaks on each one. A fixer agent writes audio code to fix it, runs that code in a sandbox and re-tests every device. The producer listens before and after, then approves or asks for another try.

**Live app:** https://ai-playback-git-442469318631.us-central1.run.app/ (sign in with a columbia.edu Google account)

## 3 tasks for the grader

Every demo beat is one of Angel's own beats, broken in one known way. Analyze takes up to about 20 s, and a fix usually takes under a minute. The recipe wording changes from run to run, because the LLM writes it.

### 1. The 808 vanishes on a phone

1. Open the live app. In *Demo beat*, pick **trap 808 vanishes on phone** and click **Analyze**.
2. **Phone** fails from 0:00 to 0:19, and **Earbuds** and **Car** pass. Open the Phone tab and press play: the 808 is gone, but the kick, hats and melody are still there. Switch to **Original** and the 808 is back.
3. Click **Fix it**. The progress list shows each round: writing the code, testing it, and the result.
4. All 3 devices pass, and a recipe explains how the 808 was saturated so a phone can play its harmonics. On the Phone tab, switch between **Before** and **After** (or press `A`). In *After* you can hear the 808.

### 2. Harsh hi-hats on earbuds

1. Pick **trap harsh hats on earbuds** and click **Analyze**.
2. Only **Earbuds** fails, in several spots across the beat. On the Earbuds tab the hats sound sharp.
3. Click **Fix it**. All 3 devices pass, and the recipe cuts the harsh hi-hat range (3–6 kHz). *After* sounds smoother and the hats are still there.

### 3. Boomy bass in the car, then approve and download

1. Pick **reggaeton boomy in car** and click **Analyze**.
2. Only **Car** fails, from 0:17 to 0:39. On the Car tab the low end sounds muddy and covers the kick.
3. Click **Fix it**. All 3 devices pass. The recipe cuts the low end and keeps the 808 audible on a phone.
4. Click **Approve**. You get **Download WAV** (the fixed beat; the original is never changed) and **Report** (what was found, pass/fail per device before and after, and the recipe to redo it in a DAW).
   You can also type a note such as "keep more sub" and click **Try again**. The fixer then runs again and follows your note.

## Concepts from class

| Concept | Group | Where it lives |
|---|---|---|
| Parallel fan-out | Multi-Agent | `agents/__init__.py` (3 device agents run in parallel with `asyncio.gather`), `agents/device.py` |
| Generator/Critic | Multi-Agent | `agents/fixer.py` (the LLM writes the fix; measurements and the guardrail judge it, and what still fails goes back to the LLM, up to 4 rounds) |
| Structured output | Tools and Harnesses | `agents/llm.py` (Pydantic schemas), used by `agents/device.py` and `agents/fixer.py` |
| Guardrails | Tools and Harnesses | `agents/guardrails.py` (rejects fixes that damage the beat), `agents/skeptic.py` (drops findings no measurement backs up) |
| Human-in-the-loop approval | Tools and Harnesses | `app.py` (`/approve`, `/reject` with a note for the fixer), `static/app.js` |
| Running code in a sandbox | Coding Agents | `sandbox/__init__.py`, `sandbox/_runner.py` |
| Offline eval suite (silver dataset, deterministic checks) | Evaluation | `eval/cases.py`, `eval/inject.py`, `eval/scoring.py` |
| pass@1, pass@k, pass^k | Evaluation | `eval/run_eval.py`, `eval/scoring.py`, results in `eval/results/` |

## How it works

```
Producer uploads a WAV (up to 90 s) or picks a demo beat
        │  in parallel
        ├── Phone agent     does the 808 disappear?
        ├── Earbuds agent   are the hi-hats harsh?
        └── Car agent       is the low end boomy?
                │ findings
        Skeptic             keeps only findings a measurement backs up
                │
        Fixer               writes audio code → runs it in the sandbox → re-tests all 3 devices
                │           (up to 4 rounds; if nothing passes everywhere, it shows 2 versions
                │            and explains the tradeoff)
        Producer            listens before/after on each device, then approves or tries again with a note
```

- **Measurements decide, the LLM explains.** Each device is a filter simulation (`sim/devices.py`). Pass/fail comes from measurements over 1-second windows (`sim/measure.py`). The LLM turns failing windows into findings a producer can read. The skeptic is plain code: it rewrites each finding's numbers and severity from the measurements.
- **The fixer can't cheat.** Deleting the low end or returning silence would pass every device. The guardrail compares each fix with the original's level, frequency bands and rhythm and rejects any fix that destroys the beat. It also rejects fixes that over-drive a band or make the 808 quieter on the phone.
- **The LLM picks the fix, code picks how strong it is.** The app tries each fix at 0.5x to 2x strength and keeps the gentlest version that passes every device.
- **Generated code is isolated.** It runs in a separate process on a copy of the beat. It has no network, no environment variables and a time limit. On Cloud Run the isolation uses Linux namespaces (`unshare`); on macOS it uses `sandbox-exec`.
- **Fair listening.** Before and after are matched to -16 LUFS for playback, so a fix can't win just by being louder. Downloads aren't normalized.

## Results

The eval used 3 real beats × 6 cases (clean, each of the 3 flaws alone, and 2 combinations), with 3 runs each: 54 runs. Full report: [`eval/results/20261210-043227.md`](eval/results/20261210-043227.md).

| pass@1 | pass@3 | pass^3 | Detection recall | Unbacked findings | Fix passes all 3 devices | Cost per beat | Fix time |
|:---:|:---:|:---:|:---:|:---:|:---:|:---:|:---:|
| 89% | 89% | 89% | 86% | 0% | 100% | $0.04 avg | 19 s avg |

All 6 failed runs come from 2 cases on one beat: the pure-sub 808 flaw, alone and combined with boomy bass. Playback flagged nothing in those runs. Every flaw it detected was fixed on all 3 devices, and no fix broke a device that was already passing.

## Run it locally

You need [uv](https://docs.astral.sh/uv/) and a GCP project with Vertex AI enabled.

```bash
uv sync
gcloud auth application-default login
gcloud config set project <your-gcp-project>
uv run app.py                       # http://localhost:8000

uv run pytest                       # unit tests
uv run python -m eval.run_eval      # pass@k eval (--k, --only, --real, --no-fix)
```

The model is `vertex_ai/gemini-3.5-flash` by default; change it with `AGENT_MODEL` (see `.env.example`).

## Deployment

The app runs on Cloud Run (`ai-playback-git`, us-central1) behind Identity-Aware Proxy (IAP), with one instance. Beats are stored in that instance's `/tmp`.

## Team

Joaquin Siebert Sandoval, Angel M Ortega, Benjamin Fuentes
