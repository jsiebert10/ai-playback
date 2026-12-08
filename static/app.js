// Before/after screen (issue #10). Plain JS, no build step.
//
// Audio: every render comes from GET /audio/{beat}/{version}/{device}, already
// loudness-matched by the server. Buffers are decoded once and cached; switching
// device or before/after restarts playback at the same second.

const DEVICES = [
  { id: "phone", label: "Phone" },
  { id: "earbuds", label: "Earbuds" },
  { id: "car", label: "Car" },
  { id: "club", label: "Club (mono)" },
  { id: "full", label: "Original" },
];

const $ = (id) => document.getElementById(id);

const state = {
  beatId: null,
  duration: 0,
  findings: [],
  before: [],          // measurements of the original
  options: [],         // FixOption[] from the last /fix or /reject
  selected: null,      // version_id of the option being listened to
  device: "phone",
  mode: "before",      // "before" | "after"
};

// ---------- API ----------

async function api(path, options = {}) {
  const r = await fetch(path, options);
  if (!r.ok) {
    let detail = r.statusText;
    try { detail = (await r.json()).detail || detail; } catch {}
    throw new Error(typeof detail === "string" ? detail : JSON.stringify(detail));
  }
  return r.json();
}

const postJSON = (path, body) =>
  api(path, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) });

// ---------- audio engine ----------

const audio = {
  ctx: null,
  buffers: new Map(),   // "version/device" -> Promise<AudioBuffer>
  source: null,
  playing: false,
  startedAt: 0,         // ctx time when the current source started
  offset: 0,            // beat position (s) when the current source started

  context() {
    if (!this.ctx) this.ctx = new AudioContext();
    return this.ctx;
  },

  load(version, device) {
    const key = `${version}/${device}`;
    if (!this.buffers.has(key)) {
      const p = fetch(`/audio/${state.beatId}/${version}/${device}`)
        .then((r) => { if (!r.ok) throw new Error(`audio ${r.status}`); return r.arrayBuffer(); })
        .then((data) => this.context().decodeAudioData(data));
      p.catch(() => this.buffers.delete(key)); // allow a retry
      this.buffers.set(key, p);
    }
    return this.buffers.get(key);
  },

  position() {
    if (!this.playing) return this.offset;
    return Math.min(this.offset + this.context().currentTime - this.startedAt, state.duration);
  },

  stopSource() {
    if (this.source) {
      this.source.onended = null;
      this.source.stop();
      this.source = null;
    }
  },

  async start(at) {
    const buffer = await this.load(currentVersion(), state.device);
    this.stopSource();
    const ctx = this.context();
    await ctx.resume();
    const src = ctx.createBufferSource();
    src.buffer = buffer;
    src.connect(ctx.destination);
    src.onended = () => { this.playing = false; this.offset = 0; this.source = null; renderPlayButton(); };
    this.offset = Math.min(at, buffer.duration);
    this.startedAt = ctx.currentTime;
    src.start(0, this.offset);
    this.source = src;
    this.playing = true;
    renderPlayButton();
  },

  pause() {
    this.offset = this.position();
    this.stopSource();
    this.playing = false;
    renderPlayButton();
  },

  // Device or before/after changed: keep the same second.
  async swap() {
    const at = this.position();
    if (this.playing) await this.start(at);
    else this.offset = at;
  },

  seek(at) {
    if (this.playing) this.start(at);
    else this.offset = at;
  },

  reset() {
    this.stopSource();
    this.playing = false;
    this.offset = 0;
    this.buffers.clear();
  },
};

function currentVersion() {
  return state.mode === "after" && state.selected ? state.selected : "original";
}

function preload() {
  audio.load("original", state.device);
  if (state.selected) audio.load(state.selected, state.device);
}

// ---------- waveform ----------

const WAVE_BUCKETS = 1200;
const peaksCache = new WeakMap(); // AudioBuffer -> Float32Array of peak per bucket

function peaksOf(buffer) {
  if (!peaksCache.has(buffer)) {
    const chans = [...Array(buffer.numberOfChannels)].map((_, i) => buffer.getChannelData(i));
    const size = Math.ceil(buffer.length / WAVE_BUCKETS);
    const peaks = new Float32Array(WAVE_BUCKETS);
    for (let b = 0; b < WAVE_BUCKETS; b++) {
      let peak = 0;
      const end = Math.min((b + 1) * size, buffer.length);
      for (const data of chans) {
        for (let i = b * size; i < end; i++) peak = Math.max(peak, Math.abs(data[i]));
      }
      peaks[b] = peak;
    }
    peaksCache.set(buffer, peaks);
  }
  return peaksCache.get(buffer);
}

// Fixed scale (full height = full scale), not normalized per render: renders are
// loudness-matched, so a phone render with no 808 really does look smaller.
async function drawWave() {
  const version = currentVersion();
  const device = state.device;
  const canvas = $("wave");
  let buffer;
  try {
    buffer = await audio.load(version, device);
  } catch {
    return;
  }
  if (version !== currentVersion() || device !== state.device) return; // user moved on

  const dpr = window.devicePixelRatio || 1;
  const w = (canvas.width = Math.round(canvas.clientWidth * dpr));
  const h = (canvas.height = Math.round(canvas.clientHeight * dpr));
  const ctx = canvas.getContext("2d");
  ctx.clearRect(0, 0, w, h);
  ctx.fillStyle = state.mode === "after" ? "#9d86ff" : "#5c6478";

  const peaks = peaksOf(buffer);
  const shown = buffer.duration / state.duration; // after-versions may differ by a sample
  for (let x = 0; x < w; x++) {
    const p = peaks[Math.min(WAVE_BUCKETS - 1, Math.floor((x / w / shown) * WAVE_BUCKETS))];
    const bar = Math.max(1, p * h * 0.95);
    ctx.fillRect(x, (h - bar) / 2, 1, bar);
  }
}

// ---------- helpers ----------

function fmt(s) {
  s = Math.max(0, s);
  return `${Math.floor(s / 60)}:${String(Math.floor(s % 60)).padStart(2, "0")}`;
}

function el(tag, props = {}, ...children) {
  const node = document.createElement(tag);
  Object.assign(node, props);
  for (const c of children) node.append(c);
  return node;
}

// `loading`: show a spinning record next to the text.
function setStatus(id, text, isError = false, loading = false) {
  const node = $(id);
  node.replaceChildren();
  if (loading) node.append(vinyl());
  node.append(el("span", { textContent: text }));
  node.classList.toggle("error", isError);
  node.classList.toggle("loading", loading);
}

function vinyl() {
  const record = el("span", { className: "vinyl" });
  record.setAttribute("aria-hidden", "true");
  return record;
}

function selectedOption() {
  return state.options.find((o) => o.version_id === state.selected) || null;
}

// Measurements behind what you are hearing: the original, or the selected fix.
function currentMeasurements() {
  const opt = selectedOption();
  return state.mode === "after" && opt ? opt.retest : state.before;
}

function devicePasses(measurements, device) {
  const ms = measurements.filter((m) => device === "full" || m.device === device);
  return ms.every((m) => failingWindows(m).length === 0);
}

function failingWindows(m) {
  const { limit, direction } = m.threshold;
  return m.windows.filter((w) => (direction === "min" ? w.value < limit : w.value > limit));
}

// ---------- rendering ----------

function renderTabs() {
  const nav = $("device-tabs");
  nav.replaceChildren();
  const ms = currentMeasurements();
  for (const d of DEVICES) {
    const dot = el("span", { className: "dot" });
    if (d.id !== "full") dot.classList.add(devicePasses(ms, d.id) ? "pass" : "fail");
    const tab = el("button", { className: "tab" + (d.id === state.device ? " active" : "") }, dot, d.label);
    tab.setAttribute("role", "tab");
    tab.onclick = () => selectDevice(d.id);
    nav.append(tab);
  }
}

function renderTimeline() {
  const box = $("regions");
  box.replaceChildren();
  if (!state.duration) return;
  const pct = (s) => `${(100 * s) / state.duration}%`;

  if (state.mode === "before") {
    // Findings the skeptic kept, for this device.
    for (const f of state.findings) {
      if (state.device !== "full" && f.device !== state.device) continue;
      const r = el("div", { className: "region", title: f.description });
      r.style.left = pct(f.start_s);
      r.style.width = pct(f.end_s - f.start_s);
      box.append(r);
    }
  } else {
    // What still fails after the fix, window by window.
    for (const m of currentMeasurements()) {
      if (state.device !== "full" && m.device !== state.device) continue;
      for (const w of failingWindows(m)) {
        const r = el("div", { className: "region after", title: `${m.device}: ${m.threshold.metric}` });
        r.style.left = pct(w.start_s);
        r.style.width = pct(w.end_s - w.start_s);
        box.append(r);
      }
    }
  }
}

function renderFindings() {
  const list = $("findings");
  list.replaceChildren();
  if (!state.findings.length) {
    list.append(el("li", { textContent: "No problems found on any device." }));
    return;
  }
  for (const f of state.findings) {
    const li = el(
      "li", {},
      el("span", { className: `sev ${f.severity}`, textContent: f.severity }),
      el("span", { className: "when", textContent: `${f.device} ${fmt(f.start_s)}-${fmt(f.end_s)}` }),
      el("span", { textContent: f.description }),
      el("span", { className: "num", textContent: `${f.metric} ${f.value.toFixed(1)} (limit ${f.threshold})` }),
    );
    li.title = "Listen to it";
    li.onclick = () => { selectDevice(f.device); audio.seek(f.start_s); };
    list.append(li);
  }
}

function renderOptions(resp) {
  state.options = resp.options;
  state.selected = resp.options[0]?.version_id || null;

  $("fix").hidden = false;
  $("done").hidden = true;
  $("fix-summary").textContent = resp.status === "passed"
    ? "This version passes on every device. Compare it with the original, then approve or reject."
    : "No version passes everywhere. Here are the best options and what each one gives up.";

  const box = $("options");
  box.replaceChildren();
  for (const opt of resp.options) {
    const checks = el("div", { className: "checks" });
    for (const d of DEVICES.filter((d) => d.id !== "full")) {
      const ok = devicePasses(opt.retest, d.id);
      checks.append(el("span", {}, el("span", { className: `dot ${ok ? "pass" : "fail"}` }), d.label));
    }
    const card = el(
      "div", { className: "option" + (opt.version_id === state.selected ? " selected" : "") },
      el("h4", { textContent: `Version ${opt.version_id}` }),
      el("ol", {}, ...opt.recipe.map((step) => el("li", { textContent: step }))),
      checks,
    );
    if (opt.tradeoff) card.append(el("p", { className: "tradeoff", textContent: opt.tradeoff }));
    card.onclick = () => selectOption(opt.version_id);
    box.append(card);
  }

  $("ab-after").disabled = !state.selected;
  setMode("after");
}

function renderPlayButton() {
  const b = $("play-btn");
  b.innerHTML = audio.playing ? "&#10073;&#10073;" : "&#9654;";
  b.setAttribute("aria-label", audio.playing ? "Pause" : "Play");
}

function renderAll() {
  renderTabs();
  renderTimeline();
  drawWave();
}

// ---------- actions ----------

function selectDevice(device) {
  state.device = device;
  renderAll();
  preload();
  audio.swap();
}

function setMode(mode) {
  state.mode = mode;
  $("ab-before").classList.toggle("active", mode === "before");
  $("ab-after").classList.toggle("active", mode === "after");
  renderAll();
  audio.swap();
}

function selectOption(versionId) {
  state.selected = versionId;
  document.querySelectorAll(".option").forEach((c, i) =>
    c.classList.toggle("selected", state.options[i].version_id === versionId));
  preload();
  setMode("after");
}

async function analyze() {
  const file = $("file-input").files[0];
  const demo = $("demo-select").value;
  const form = new FormData();
  if (file) form.append("file", file);
  else form.append("demo", demo);

  // A new beat: drop everything from the previous one before the request goes out.
  audio.reset();
  state.beatId = null;
  $("results").hidden = true;
  $("fix").hidden = true;
  $("fix-progress").hidden = true;
  setStatus("fix-status", "");

  $("analyze-btn").disabled = true;
  setStatus("load-status", "Measuring the beat on 4 devices and asking the device agents…", false, true);
  try {
    const resp = await api("/analyze", { method: "POST", body: form });
    Object.assign(state, {
      beatId: resp.beat_id,
      findings: resp.findings,
      before: resp.measurements,
      options: [],
      selected: null,
      mode: "before",
    });
    const meta = await api(`/beats/${resp.beat_id}`);
    state.duration = meta.duration_s;

    // Start on the first device with a problem.
    state.device = resp.findings[0]?.device || "phone";

    $("results").hidden = false;
    $("ab-after").disabled = true;
    $("ab-before").classList.add("active");
    $("ab-after").classList.remove("active");
    $("fix-btn").disabled = resp.findings.length === 0;
    renderFindings();
    renderAll();
    preload();
    setStatus("load-status", `${resp.findings.length} problem(s) found.`);
  } catch (e) {
    setStatus("load-status", e.message, true);
  } finally {
    $("analyze-btn").disabled = false;
  }
}

const STAGES = {
  starting: "starting the fixer",
  writing: "the LLM is writing audio code",
  testing: "running the code in the sandbox and re-testing all 4 devices",
  checked: "checking the result",
};

const OUTCOMES = {
  error: "the code failed or damaged the beat, trying again",
  fails: (f) => `still fails on ${f.join(", ")}, trying again`,
  passed: "passes on every device",
};

function renderProgress(p, elapsed) {
  const list = $("fix-progress");
  list.hidden = false;
  list.replaceChildren(
    ...p.history.map((h) => {
      const text = h.outcome === "fails" ? OUTCOMES.fails(h.failing) : OUTCOMES[h.outcome] || h.outcome;
      return el("li", { className: h.outcome, textContent: `Round ${h.round}: ${text}` });
    }),
  );
  if (p.running && p.round) {
    list.append(el("li", {
      className: "current",
      textContent: `Round ${p.round} of ${p.max_rounds}: ${STAGES[p.stage] || p.stage}…`,
    }));
  }
  if (p.running) setStatus("fix-status", `Fixing… ${elapsed} s`, false, true);
}

async function runFix(request) {
  $("fix-btn").disabled = $("approve-btn").disabled = $("reject-btn").disabled = true;
  $("fix-progress").replaceChildren();
  const t0 = Date.now();
  const secs = () => Math.round((Date.now() - t0) / 1000);
  setStatus("fix-status", "Fixing…", false, true);
  const beatId = state.beatId;
  const poll = setInterval(async () => {
    try { renderProgress(await api(`/fix/progress/${beatId}`), secs()); } catch {}
  }, 1000);
  try {
    const resp = await request();
    clearInterval(poll);
    renderProgress(await api(`/fix/progress/${beatId}`), secs());
    renderOptions(resp);
    setStatus("fix-status", `Done in ${secs()} s.`);
    preload();
  } catch (e) {
    setStatus("fix-status", e.message, true);
  } finally {
    clearInterval(poll);
    $("fix-btn").disabled = $("approve-btn").disabled = $("reject-btn").disabled = false;
  }
}

function fix() {
  runFix(() => postJSON("/fix", { beat_id: state.beatId }));
}

function reject() {
  const note = $("note").value.trim() || null;
  runFix(() => postJSON("/reject", { beat_id: state.beatId, version_id: state.selected, note }));
  $("note").value = "";
}

async function approve() {
  try {
    const r = await postJSON("/approve", { beat_id: state.beatId, version_id: state.selected });
    const done = $("done");
    done.replaceChildren(
      el("strong", { textContent: `Approved ${r.version_id}. ` }),
      el("a", { href: r.download_url, textContent: "Download fixed WAV" }),
      el("a", { href: r.report_url, textContent: "Download report (recipe for your DAW)" }),
    );
    done.hidden = false;
  } catch (e) {
    setStatus("fix-status", e.message, true);
  }
}

// ---------- wiring ----------

function tick() {
  const pos = audio.position();
  if (state.duration) $("playhead").style.left = `${(100 * pos) / state.duration}%`;
  $("time").textContent = `${fmt(pos)} / ${fmt(state.duration)}`;
  requestAnimationFrame(tick);
}

async function init() {
  try {
    for (const name of await api("/demo-beats")) {
      $("demo-select").append(el("option", { value: name, textContent: name.replace(/\.wav$/, "").replaceAll("_", " ") }));
    }
  } catch {}

  const refreshAnalyze = () => {
    $("analyze-btn").disabled = !($("file-input").files.length || $("demo-select").value);
  };
  $("demo-select").onchange = () => { $("file-input").value = ""; refreshAnalyze(); };
  $("file-input").onchange = () => { $("demo-select").value = ""; refreshAnalyze(); };

  $("analyze-btn").onclick = analyze;
  $("play-btn").onclick = () => (audio.playing ? audio.pause() : audio.start(audio.position()));
  $("ab-before").onclick = () => setMode("before");
  $("ab-after").onclick = () => setMode("after");
  $("fix-btn").onclick = fix;
  $("approve-btn").onclick = approve;
  $("reject-btn").onclick = reject;
  $("timeline").onclick = (e) => {
    const rect = e.currentTarget.getBoundingClientRect();
    audio.seek(((e.clientX - rect.left) / rect.width) * state.duration);
  };
  document.addEventListener("keydown", (e) => {
    if (e.target.tagName === "TEXTAREA" || !state.beatId) return;
    if (e.code === "Space") { e.preventDefault(); $("play-btn").click(); }
    if (e.key === "a" && state.selected) setMode(state.mode === "before" ? "after" : "before");
  });

  window.addEventListener("resize", () => state.beatId && drawWave());

  renderPlayButton();
  tick();
}

init();
