"""Backend (issue #9). Uses the stubbed sim/ and fix(); the LLM is disabled in conftest."""

import io

import numpy as np
import pytest
import soundfile as sf
from fastapi.testclient import TestClient

import app as server
from agents import progress
from eval.beatgen import make_beat
from storage import BeatStore

SR = 44100


def wav_bytes(seconds=10.0, sr=SR, channels=2, fmt="WAV") -> bytes:
    t = np.arange(int(seconds * sr)) / sr
    # An "808" plus a 1 kHz tone: the real phone sim high-passes at 200 Hz, so a pure 50 Hz
    # beat is near silence there and can't be loudness-matched without clipping.
    tone = (0.3 * np.sin(2 * np.pi * 50 * t) + 0.1 * np.sin(2 * np.pi * 1000 * t)).astype(
        np.float32
    )
    audio = np.stack([tone] * channels, axis=1)
    buf = io.BytesIO()
    sf.write(buf, audio, sr, format=fmt)
    return buf.getvalue()


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setattr(server, "store", BeatStore(tmp_path / "beats"))
    demo_dir = tmp_path / "demo"
    demo_dir.mkdir()
    (demo_dir / "808_vanishes.wav").write_bytes(wav_bytes(5))
    monkeypatch.setattr(server, "DEMO_BEATS", demo_dir)
    return TestClient(server.app)


def upload(client, data=None, name="beat.wav"):
    return client.post("/analyze", files={"file": (name, data or wav_bytes(), "audio/wav")})


def test_analyze_upload(client):
    r = upload(client)
    assert r.status_code == 200
    body = r.json()
    assert body["beat_id"]
    assert {m["device"] for m in body["measurements"]} == {"phone", "earbuds", "car"}
    assert any(f["device"] == "phone" for f in body["findings"])  # the stub's failing 808


def test_analyze_demo_beat(client):
    assert client.get("/demo-beats").json() == ["808_vanishes.wav"]
    r = client.post("/analyze", data={"demo": "808_vanishes.wav"})
    assert r.status_code == 200
    assert client.post("/analyze", data={"demo": "../app.py"}).status_code == 404


@pytest.mark.parametrize(
    "data, message",
    [
        (wav_bytes(seconds=91), "limit is 90 s"),
        (b"not audio at all", "Not a readable audio file"),
        (wav_bytes(fmt="FLAC"), "Only WAV"),
    ],
)
def test_analyze_rejects_bad_uploads(client, data, message):
    r = upload(client, data)
    assert r.status_code == 400 and message in r.json()["detail"]


def test_analyze_needs_a_beat(client):
    assert client.post("/analyze").status_code == 400


def test_mono_and_odd_sample_rates_become_stereo_44k(client):
    beat_id = upload(client, wav_bytes(seconds=2, sr=22050, channels=1)).json()["beat_id"]
    audio, sr = server.store.load_original(beat_id)
    assert sr == 44100 and audio.shape == (88200, 2)


def test_fix_approve_download_report(client):
    beat_id = upload(client).json()["beat_id"]
    original = server.store.original_path(beat_id).read_bytes()

    r = client.post("/fix", json={"beat_id": beat_id})
    assert r.status_code == 200
    fixed = r.json()
    assert fixed["status"] in ("passed", "tradeoff")
    vid = fixed["options"][0]["version_id"]
    assert vid.startswith("r1-")

    r = client.post("/approve", json={"beat_id": beat_id, "version_id": vid})
    assert r.status_code == 200
    dl = client.get(r.json()["download_url"])
    assert dl.status_code == 200 and dl.headers["content-type"] == "audio/wav"
    assert sf.info(io.BytesIO(dl.content)).duration == pytest.approx(10.0)

    report = client.get(r.json()["report_url"]).text
    assert "Problems found" in report and f"Version {vid} (approved)" in report

    assert server.store.original_path(beat_id).read_bytes() == original  # never overwritten


def test_reject_reruns_the_fixer_with_the_note(client, monkeypatch):
    beat_id = upload(client).json()["beat_id"]
    vid = client.post("/fix", json={"beat_id": beat_id}).json()["options"][0]["version_id"]

    seen = {}
    real_fix = server.agents.fix

    async def spy(audio, sr, findings, note=None, feedback=None):
        seen["note"], seen["feedback"] = note, feedback
        return await real_fix(audio, sr, findings, note=note, feedback=feedback)

    monkeypatch.setattr(server.agents, "fix", spy)
    r = client.post(
        "/reject", json={"beat_id": beat_id, "version_id": vid, "note": "808 too distorted"}
    )
    assert r.status_code == 200
    assert seen["note"] == "808 too distorted"
    rejected_recipe = client.get(f"/beats/{beat_id}").json()["options"][vid]["recipe"]
    assert seen["feedback"] == [(rejected_recipe, "808 too distorted")]  # what was rejected, why
    assert r.json()["options"][0]["version_id"].startswith("r2-")  # new round, new id
    state = client.get(f"/beats/{beat_id}").json()
    assert state["notes"] == [{"version_id": vid, "note": "808 too distorted"}]


def lufs_of(client, url):
    r = client.get(url)
    assert r.status_code == 200
    audio, sr = sf.read(io.BytesIO(r.content))
    return server.pyln.Meter(sr).integrated_loudness(audio)


def pure_808(gain: float) -> bytes:
    """10 s of a 50 Hz tone: all of it sits below the phone's 200 Hz high-pass."""
    t = np.arange(10 * SR) / SR
    tone = (gain * np.sin(2 * np.pi * 50 * t)).astype(np.float32)
    buf = io.BytesIO()
    sf.write(buf, np.stack([tone, tone], 1), SR, format="WAV")
    return buf.getvalue()


def test_audio_is_loudness_matched_before_the_device_sim(client):
    beat_id = upload(client).json()["beat_id"]
    for device in ("phone", "earbuds", "car"):
        lufs_of(client, f"/audio/{beat_id}/original/{device}")  # every device renders
    assert abs(lufs_of(client, f"/audio/{beat_id}/original/full") - server.LISTEN_LUFS) < 0.5

    # The phone plays no sub-bass, so on a real beat it must come out quieter than the full
    # beat. Matching after the sim would bring it back up, and with it hide the level an
    # "after" version gains on the phone by making its 808 audible there.
    audio, sr = make_beat("trap")
    buf = io.BytesIO()
    sf.write(buf, audio, sr, format="WAV")
    beat_id = upload(client, buf.getvalue()).json()["beat_id"]
    full = lufs_of(client, f"/audio/{beat_id}/original/full")
    assert lufs_of(client, f"/audio/{beat_id}/original/phone") < full - 3


def test_quiet_and_loud_uploads_sound_the_same(client):
    loud = upload(client, pure_808(0.3)).json()["beat_id"]
    quiet = upload(client, pure_808(0.03)).json()["beat_id"]  # same beat, -20 dB
    a = lufs_of(client, f"/audio/{loud}/original/full")
    b = lufs_of(client, f"/audio/{quiet}/original/full")
    assert abs(a - b) < 0.5


def test_unknown_ids_are_404(client):
    beat_id = upload(client).json()["beat_id"]
    assert client.get("/beats/nope").status_code == 404
    assert client.post("/fix", json={"beat_id": "nope"}).status_code == 404
    assert client.get(f"/audio/{beat_id}/original/radio").status_code == 404
    assert client.get(f"/audio/{beat_id}/r9-v1/phone").status_code == 404
    assert client.get(f"/download/{beat_id}/..%2F..%2Fetc").status_code == 404
    assert client.post("/approve", json={"beat_id": beat_id, "version_id": "x"}).status_code == 404


def test_fix_progress_is_tracked_per_beat(client, monkeypatch):
    beat_id = upload(client).json()["beat_id"]
    assert client.get(f"/fix/progress/{beat_id}").json()["stage"] == "idle"

    seen_mid_run = {}
    real_fix = server.agents.fix

    async def reporting_fix(audio, sr, findings, note=None, feedback=None):
        progress.report(round=1, max_rounds=3, stage="writing")
        progress.report(stage="checked", outcome="fails", failing=["car"])
        progress.report(round=2, max_rounds=3, stage="testing")
        seen_mid_run.update(server._progress[beat_id])
        return await real_fix(audio, sr, findings, note=note)

    monkeypatch.setattr(server.agents, "fix", reporting_fix)
    client.post("/fix", json={"beat_id": beat_id})

    assert seen_mid_run["running"] and seen_mid_run["round"] == 2
    assert seen_mid_run["stage"] == "testing"
    done = client.get(f"/fix/progress/{beat_id}").json()
    assert not done["running"] and done["stage"] == "done"
    # [0] is ours; the real fixer (no LLM in tests) appends its own rounds after it
    assert done["history"][0] == {"round": 1, "outcome": "fails", "failing": ["car"]}
    assert client.get("/fix/progress/nope").status_code == 404


def test_page_css_and_js_are_revalidated_not_reused_from_cache(client):
    for path in ("/", "/static/style.css", "/static/app.js"):
        r = client.get(path)
        assert r.status_code == 200 and r.headers["cache-control"] == "no-cache"
    assert "cache-control" not in client.get("/health").headers


def test_page_links_css_and_js_by_content_hash(client):
    import hashlib

    html = client.get("/").text
    for name in ("style.css", "app.js"):
        digest = hashlib.sha256((server.STATIC / name).read_bytes()).hexdigest()[:10]
        assert f"/static/{name}?v={digest}" in html  # changes whenever the file changes
        assert client.get(f"/static/{name}?v={digest}").status_code == 200
    assert "last-modified" not in client.get("/").headers  # nothing to cache by date
