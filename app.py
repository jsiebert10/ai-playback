"""FastAPI backend (issue #9).

    POST /analyze                 upload a WAV (or pick a demo beat) -> findings + measurements
    POST /fix                     run the fixer -> 1 option, or 2 with a tradeoff
    POST /approve                 producer keeps one version
    POST /reject                  producer rejects with a note -> the fixer tries again
    GET  /fix/progress/{id}       which round the running fix is in (the screen polls it)
    GET  /beats/{id}              everything stored for a beat (reload the screen)
    GET  /audio/{id}/{ver}/{dev}  beat as heard on a device, loudness-matched, for listening
    GET  /download/{id}/{ver}     the fixed WAV, untouched
    GET  /report/{id}             markdown report: findings + recipe of each version
    GET  /demo-beats              WAVs in data/demo_beats/ (provided by the audio workstream)

The original upload is never modified. Run with: uv run uvicorn app:app --reload
"""

import asyncio
import hashlib
import logging
import os
import re
from collections import defaultdict
from pathlib import Path
from typing import Annotated

import numpy as np
import pyloudnorm as pyln
from fastapi import FastAPI, File, Form, HTTPException, UploadFile
from fastapi.responses import FileResponse, HTMLResponse, PlainTextResponse, Response
from fastapi.staticfiles import StaticFiles

import agents
from agents import progress
from contracts import (
    DEVICES,
    AnalyzeResponse,
    ApproveRequest,
    Finding,
    FixOption,
    FixRequest,
    FixResponse,
    Measurement,
    RejectRequest,
)
from sim import simulate
from storage import BeatStore, InvalidAudio, decode_wav, encode_wav, valid_id

logging.basicConfig(level=logging.INFO)
log = logging.getLogger("app")

ROOT = Path(__file__).parent
STATIC = ROOT / "static"
DEMO_BEATS = ROOT / "data" / "demo_beats"
MAX_UPLOAD_BYTES = 64 * 1024 * 1024  # 90 s of 48 kHz stereo float32 is ~35 MB
LISTEN_LUFS = -16.0  # every render for the ears is matched to this

store = BeatStore(os.getenv("STORAGE_DIR", "/tmp/ai-playback"))
_locks: dict[str, asyncio.Lock] = defaultdict(asyncio.Lock)  # one fix at a time per beat
_progress: dict[str, dict] = {}  # beat_id -> progress of its last fix (in memory)

app = FastAPI(title="Beat Translation Agent")
app.mount("/static", StaticFiles(directory=STATIC), name="static")


@app.middleware("http")
async def revalidate_frontend(request, call_next):
    """Browsers must check the page, CSS and JS with the server before reusing a cached copy.

    Without this, a visitor who saw an older deploy keeps the old CSS/JS next to the new page.
    The server still answers 304 when nothing changed, so it costs almost nothing.
    """
    response = await call_next(request)
    if request.url.path == "/" or request.url.path.startswith("/static/"):
        response.headers["Cache-Control"] = "no-cache"
    return response


# --- helpers ---


def _require_beat(beat_id: str) -> dict:
    if not store.exists(beat_id):
        raise HTTPException(404, f"Unknown beat_id {beat_id!r}")
    return store.load_state(beat_id)


def _require_version(beat_id: str, state: dict, version_id: str) -> None:
    if version_id not in state["options"]:
        raise HTTPException(404, f"Unknown version_id {version_id!r} for this beat")


async def _run_fix(beat_id: str, note: str | None, feedback: list | None = None) -> FixResponse:
    """Run the fixer on the ORIGINAL beat and store every option it returns."""
    async with _locks[beat_id]:
        state = store.load_state(beat_id)
        if "findings" not in state:
            raise HTTPException(409, "Analyze the beat before fixing it")
        audio, sr = store.load_original(beat_id)
        findings = [Finding.model_validate(f) for f in state["findings"]]

        tracker = _start_progress(beat_id)
        try:
            with progress.reporting(tracker):
                results = await agents.fix(audio, sr, findings, note=note, feedback=feedback)
        finally:
            _progress[beat_id].update(running=False, stage="done")

        # The fixer numbers its options per run (v1, v2); prefix the round so ids stay unique.
        state["rounds"] = state.get("rounds", 0) + 1
        options = []
        for option, fixed in results:
            vid = f"r{state['rounds']}-{option.version_id}"
            option = option.model_copy(update={"version_id": vid})
            await asyncio.to_thread(store.save_version, beat_id, vid, fixed, sr)
            state["options"][vid] = option.model_dump()
            options.append(option)
        state["latest"] = [o.version_id for o in options]
        store.save_state(beat_id, state)

    status = "passed" if any(o.passes_everywhere for o in options) else "tradeoff"
    return FixResponse(beat_id=beat_id, status=status, options=options)


def _start_progress(beat_id: str):
    """Fresh progress record for a fix; returns the callback the fixer reports to."""
    record = {"running": True, "round": 0, "max_rounds": None, "stage": "starting", "history": []}
    _progress[beat_id] = record

    def on_event(event: dict) -> None:
        if event.get("stage") == "checked":
            record["history"].append(
                {
                    "round": record["round"],
                    "outcome": event.get("outcome"),
                    "failing": event.get("failing", []),
                }
            )
        record.update({k: event[k] for k in ("round", "max_rounds", "stage") if k in event})

    return on_event


def _loudness_match(audio: np.ndarray, sr: int) -> np.ndarray:
    """Same perceived loudness for every render, so 'after' can't win by being louder.
    Only for listening: downloads are never normalized."""
    try:
        lufs = pyln.Meter(sr).integrated_loudness(audio)
    except ValueError:  # shorter than one 400 ms block
        return audio
    if not np.isfinite(lufs):  # silence
        return audio
    out = audio * 10 ** ((LISTEN_LUFS - lufs) / 20)
    peak = float(np.max(np.abs(out)))
    return out / peak * 0.99 if peak > 0.99 else out  # never clip


def _render(beat_id: str, version: str, device: str) -> Path:
    """Loudness-matched, then simulated WAV, cached on disk.

    The match happens BEFORE the device sim: before and after enter the device at the same
    loudness, and what the device takes away (e.g. the 808 on a phone) stays audible.
    Matching after the sim would turn a phone render with no 808 back up to full level."""
    path = store.render_path(beat_id, version, device)
    if not path.exists():
        src = (
            store.original_path(beat_id)
            if version == "original"
            else (store.version_path(beat_id, version))
        )
        audio, sr = store.load(src)
        matched = _loudness_match(audio, sr).astype(np.float32)
        heard = matched if device == "full" else simulate(matched, sr, device)
        path.write_bytes(encode_wav(heard, sr, subtype="PCM_16"))
    return path


# --- pages ---


@app.get("/", include_in_schema=False)
def index():
    page = STATIC / "index.html"
    if not page.exists():
        return PlainTextResponse("Beat Translation Agent API. See /docs.")
    return HTMLResponse(versioned(page.read_text()))


def versioned(html: str) -> str:
    """Stamp every /static/ CSS, JS and font link with a hash of the file: style.css?v=3f9a2c...

    The build stamps every file with a 1980 date, so browsers treat old copies as good for years
    and never ask again. A new hash is a new address, so a changed file is always downloaded.
    """

    def stamp(m: re.Match) -> str:
        file = STATIC / m.group(1)
        if not file.is_file():
            return m.group(0)
        return f"/static/{m.group(1)}?v={hashlib.sha256(file.read_bytes()).hexdigest()[:10]}"

    return re.sub(r"/static/([\w./-]+\.(?:css|js|woff2))", stamp, html)


@app.get("/health")
def health():
    return {"ok": True}


@app.get("/demo-beats")
def demo_beats() -> list[str]:
    return sorted(p.name for p in DEMO_BEATS.glob("*.wav"))


# --- agent endpoints ---


@app.post("/analyze", response_model=AnalyzeResponse)
async def analyze(
    file: Annotated[UploadFile | None, File()] = None,
    demo: Annotated[str | None, Form()] = None,
):
    """Upload a WAV (`file`) or pick one of /demo-beats (`demo`)."""
    if file is not None:
        data = await file.read(MAX_UPLOAD_BYTES + 1)
        if len(data) > MAX_UPLOAD_BYTES:
            raise HTTPException(413, "File too large")
        filename = file.filename
    elif demo is not None:
        if demo not in demo_beats():
            raise HTTPException(404, f"Unknown demo beat {demo!r}")
        data, filename = (DEMO_BEATS / demo).read_bytes(), demo
    else:
        raise HTTPException(400, "Send a WAV as `file`, or a demo beat name as `demo`")

    try:
        audio, sr = await asyncio.to_thread(decode_wav, data)
    except InvalidAudio as e:
        raise HTTPException(400, str(e)) from e

    beat_id = store.create(audio, sr, filename)
    findings, measurements = await agents.analyze(audio, sr)

    state = store.load_state(beat_id)
    state["findings"] = [f.model_dump() for f in findings]
    state["measurements"] = [m.model_dump() for m in measurements]
    state["duration_s"] = len(audio) / sr
    store.save_state(beat_id, state)
    log.info("analyzed %s (%s): %d findings", beat_id, filename, len(findings))
    return AnalyzeResponse(beat_id=beat_id, findings=findings, measurements=measurements)


@app.post("/fix", response_model=FixResponse)
async def fix(req: FixRequest):
    _require_beat(req.beat_id)
    return await _run_fix(req.beat_id, req.note)


@app.get("/fix/progress/{beat_id}")
def fix_progress(beat_id: str):
    _require_beat(beat_id)
    idle = {"running": False, "round": 0, "max_rounds": None, "stage": "idle", "history": []}
    return _progress.get(beat_id, idle)


@app.post("/approve")
def approve(req: ApproveRequest):
    state = _require_beat(req.beat_id)
    _require_version(req.beat_id, state, req.version_id)
    state["approved"] = req.version_id
    store.save_state(req.beat_id, state)
    return {
        "beat_id": req.beat_id,
        "version_id": req.version_id,
        "download_url": f"/download/{req.beat_id}/{req.version_id}",
        "report_url": f"/report/{req.beat_id}",
    }


@app.post("/reject", response_model=FixResponse)
async def reject(req: RejectRequest):
    """Record the rejection, then run the fixer again with the producer's note."""
    state = _require_beat(req.beat_id)
    _require_version(req.beat_id, state, req.version_id)
    state["notes"].append({"version_id": req.version_id, "note": req.note})
    store.save_state(req.beat_id, state)
    # Every rejected version's recipe goes back with its note, so the fixer knows what to change.
    feedback = [
        (state["options"].get(n["version_id"], {}).get("recipe", []), n["note"])
        for n in state["notes"]
        if n["note"]
    ]
    return await _run_fix(req.beat_id, req.note, feedback)


# --- reading results ---


@app.get("/beats/{beat_id}")
def get_beat(beat_id: str):
    return {"beat_id": beat_id, **_require_beat(beat_id)}


@app.get("/audio/{beat_id}/{version}/{device}")
async def audio(beat_id: str, version: str, device: str):
    """`version`: "original" or a version_id. `device`: one of DEVICES, or "full" (no sim)."""
    state = _require_beat(beat_id)
    if version != "original":
        if not valid_id(version):
            raise HTTPException(404, "Unknown version")
        _require_version(beat_id, state, version)
    if device not in (*DEVICES, "full"):
        raise HTTPException(404, f"Unknown device {device!r}")
    path = await asyncio.to_thread(_render, beat_id, version, device)
    return FileResponse(path, media_type="audio/wav")


@app.get("/download/{beat_id}/{version_id}")
def download(beat_id: str, version_id: str):
    state = _require_beat(beat_id)
    if version_id == "original":
        path = store.original_path(beat_id)
    else:
        if not valid_id(version_id):
            raise HTTPException(404, "Unknown version")
        _require_version(beat_id, state, version_id)
        path = store.version_path(beat_id, version_id)
    stem = Path(state.get("filename") or "beat").stem
    return FileResponse(path, media_type="audio/wav", filename=f"{stem}_{version_id}.wav")


@app.get("/report/{beat_id}")
def report(beat_id: str):
    state = _require_beat(beat_id)
    return Response(
        render_report(beat_id, state),
        media_type="text/markdown",
        headers={"Content-Disposition": f'attachment; filename="report_{beat_id[:8]}.md"'},
    )


def render_report(beat_id: str, state: dict) -> str:
    """Producer-facing markdown: what broke, on which device, and how each version fixed it."""
    lines = [f"# Beat report: {state.get('filename') or beat_id}", ""]
    findings = [Finding.model_validate(f) for f in state.get("findings", [])]
    lines += ["## Problems found", ""]
    if not findings:
        lines.append("No problems found on any device.")
    for f in findings:
        lines.append(
            f"- **{f.device}** {_ts(f.start_s)}-{_ts(f.end_s)} ({f.severity}): {f.description} "
            f"[{f.metric} = {f.value:.1f}, limit {f.threshold:.1f}]"
        )

    before = [Measurement.model_validate(m) for m in state.get("measurements", [])]
    if before:
        lines += ["", "## Before the fix", ""] + _pass_table(before)

    for vid, raw in state.get("options", {}).items():
        opt = FixOption.model_validate(raw)
        tag = " (approved)" if state.get("approved") == vid else ""
        lines += [
            "",
            f"## Version {vid}{tag}",
            "",
            "Recipe (redo it in your DAW for best quality):",
        ]
        lines += [f"{i}. {step}" for i, step in enumerate(opt.recipe, 1)]
        if opt.tradeoff:
            lines += ["", f"Tradeoff: {opt.tradeoff}"]
        lines += [""] + _pass_table(opt.retest)

    if state.get("notes"):
        lines += ["", "## Producer notes", ""]
        lines += [f"- on {n['version_id']}: {n['note'] or '(no note)'}" for n in state["notes"]]
    return "\n".join(lines) + "\n"


def _pass_table(measurements: list[Measurement]) -> list[str]:
    rows = ["| Device | Metric | Result | Failing windows |", "|---|---|---|---|"]
    for m in measurements:
        result = "pass" if m.passed else "FAIL"
        rows.append(f"| {m.device} | {m.metric} | {result} | {len(m.failing_windows)} |")
    return rows


def _ts(seconds: float) -> str:
    return f"{int(seconds // 60)}:{int(seconds % 60):02d}"


if __name__ == "__main__":
    import uvicorn

    # Locally: `uv run app.py` -> http://localhost:8000. With $PORT set (e.g. Cloud Run), listen
    # on every interface on that port instead.
    port = os.getenv("PORT")
    uvicorn.run(app, host="0.0.0.0" if port else "127.0.0.1", port=int(port or 8000))
