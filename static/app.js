// Before/after screen (issue #10). Plain JS, no build step.
//
// Audio: every render comes from GET /audio/{beat}/{version}/{device}, already
// loudness-matched by the server. Buffers are decoded once and cached; switching
// device or before/after restarts playback at the same second.

const DEVICES = [
  { id: "phone", label: "Phone", short: "Phone" },
  { id: "earbuds", label: "Earbuds", short: "Earbuds" },
  { id: "car", label: "Car", short: "Car" },
  { id: "club", label: "Club", short: "Club" },
  { id: "full", label: "Original", short: "Original" },
];
const deviceLabel = (id) => DEVICES.find((d) => d.id === id)?.label || id;

// Producer words for the metric names in contracts.py.
const METRICS = {
  "808_energy_survival": "808 survival",
  harsh_peak_3_6khz: "Harshness 3–6 kHz",
  low_end_over_kick: "Low end over kick",
  mono_level_loss: "Mono level loss",
  bass_masking: "Bass masking",
  "808_note_survival": "808 note survival",
};
const metricLabel = (m) => METRICS[m] || m.replaceAll("_", " ");

const PLAY_ICON = '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M7 4.5v15l13-7.5z" fill="currentColor"/></svg>';
const PAUSE_ICON = '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M6 4.5h4v15H6zM14 4.5h4v15h-4z" fill="currentColor"/></svg>';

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
    // start() awaits, so calls can overlap: only the newest one may play.
    const gen = (this.gen = (this.gen || 0) + 1);
    this.stopSource();
    const buffer = await this.load(currentVersion(), state.device);
    const ctx = this.context();
    await ctx.resume();
    if (gen !== this.gen) return;
    this.stopSource();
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
    this.gen = (this.gen || 0) + 1; // cancel a start() still loading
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
    this.gen = (this.gen || 0) + 1;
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
  const key = `${version}/${device}`;
  if (canvas.dataset.key && canvas.dataset.key !== key) {
    canvas.classList.remove("wave-in");
    void canvas.offsetWidth; // restart the animation
    canvas.classList.add("wave-in");
  }
  canvas.dataset.key = key;
  wave = { ctx, w, h, dpr, peaks: peaksOf(buffer), shown: buffer.duration / state.duration, after: state.mode === "after", drawnAt: -1 };
  paintWave(audio.position());
}

// The waveform fills with colour as it plays: dark for before, indigo for after.
let wave = null;
const WAVE_COLORS = { before: ["#1b1b1f", "#c9c5bc"], after: ["#4f46e5", "#c9c5f6"] };

function paintWave(pos) {
  if (!wave || !state.duration) return;
  const { ctx, w, h, dpr, peaks, shown } = wave;
  const [played, rest] = WAVE_COLORS[wave.after ? "after" : "before"];
  const cut = (pos / state.duration) * w;
  ctx.clearRect(0, 0, w, h);
  const barW = 2 * dpr, gap = 2 * dpr;
  for (let x = 0; x < w; x += barW + gap) {
    const p = peaks[Math.min(WAVE_BUCKETS - 1, Math.floor((x / w / shown) * WAVE_BUCKETS))];
    const bar = Math.max(2 * dpr, Math.sqrt(p) * h * 0.9); // sqrt: quieter renders still look smaller, just readable
    ctx.fillStyle = x < cut ? played : rest;
    ctx.beginPath();
    ctx.roundRect ? ctx.roundRect(x, (h - bar) / 2, barW, bar, barW / 2) : ctx.rect(x, (h - bar) / 2, barW, bar);
    ctx.fill();
  }
  wave.drawnAt = pos;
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
  document.body.classList.toggle("is-busy", Boolean(document.querySelector(".status.loading")));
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

// Worst window of one measurement, e.g. "808 survival −21.4 dB".
function worstValue(m) {
  const vals = m.windows.map((w) => w.value);
  if (!vals.length) return null;
  return m.threshold.direction === "min" ? Math.min(...vals) : Math.max(...vals);
}

function num(v) {
  return (v < 0 ? "−" : "") + Math.abs(v).toFixed(1); // real minus sign
}

// The metric that matters most right now for one device.
function readout(measurements, device) {
  const ms = measurements.filter((m) => m.device === device);
  if (!ms.length) return null;
  const m = ms.find((x) => failingWindows(x).length) || ms[0];
  const v = worstValue(m);
  if (v === null) return null;
  return { label: metricLabel(m.threshold.metric), value: `${num(v)} ${m.threshold.unit}` };
}

function devicePill(d, index, ms) {
  const btn = el("button", { className: "device" + (d.id === "full" ? " device-original" : "") });
  btn.setAttribute("role", "tab");
  btn.setAttribute("aria-selected", String(d.id === state.device));
  if (d.id === state.device) btn.classList.add("active");
  if (d.id !== "full") {
    const ok = devicePasses(ms, d.id);
    const lamp = el("span", { className: `lamp ${ok ? "pass" : "fail"}${state.celebrate ? " pop" : ""}` });
    lamp.style.setProperty("--lamp-delay", `${index * 80}ms`);
    btn.append(lamp);
    btn.setAttribute("aria-label", `${d.label}: ${ok ? "passes" : "fails"}`);
  }
  btn.append(d.label);
  btn.onclick = () => selectDevice(d.id);
  return btn;
}

function renderTabs() {
  if (!state.beatId) return;
  const ms = currentMeasurements();
  $("device-tabs").replaceChildren(...DEVICES.map((d, i) => devicePill(d, i, ms)));
  if (state.celebrate) {
    state.celebrate = false;
    const h = $("headline");
    h.classList.remove("pop-in"); void h.offsetWidth; h.classList.add("pop-in");
  }
}

// A short verdict for the device you are on, read from across the room,
// with the agent's own sentence underneath.
function renderHeadline() {
  const h = $("headline");
  const sub = $("headline-sub");
  const ms = currentMeasurements();
  const after = state.mode === "after" && state.selected;
  const failing = DEVICES.filter((d) => d.id !== "full" && !devicePasses(ms, d.id));
  const say = (lead, verdict, pass, line) => {
    h.classList.toggle("is-pass", pass);
    h.replaceChildren(lead, el("em", { textContent: verdict }));
    sub.textContent = line;
  };

  if (state.device === "full") {
    if (!failing.length) return say("", after ? "Passes everywhere." : "Translates everywhere.", true,
      after ? "This version passes on all 4 devices." : "No device has a problem with this beat.");
    return say(`${failing.length} of 4 devices `, "fail", false,
      `${after ? "Still failing after this fix" : "Failing"}: ${failing.map((d) => d.label).join(", ")}. This is the mix as it is, with no device.`);
  }
  const label = deviceLabel(state.device);
  if (devicePasses(ms, state.device)) {
    // "fixed" only if this device failed on the original; otherwise it just kept passing.
    const wasFailing = state.findings.some((x) => x.device === state.device);
    if (after && wasFailing) return say(`${label} `, "fixed.", true,
      "Passes on this device now. Flip to Before to hear what changed.");
    return say(`${label} `, after ? "still sounds right." : "sounds right.", true,
      after ? "It passed before and still passes after the fix." : "Nothing on this device crosses its limit.");
  }
  const f = !after && state.findings.find((x) => x.device === state.device);
  say(`${label} `, after ? "still fails." : "fails.", false,
    f ? f.description : "Red marks show where it still crosses the limit.");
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
        const r = el("div", { className: "region", title: `${deviceLabel(m.device)}: ${metricLabel(m.threshold.metric)}` });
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
  const n = state.findings.length;
  $("findings-title").textContent = n ? `Details · ${n} problem${n > 1 ? "s" : ""} found` : "Details";
  if (!n) {
    list.append(el("li", { className: "finding empty", textContent: "No problems on any device." }));
    return;
  }
  for (const f of state.findings) {
    const listen = () => { selectDevice(f.device); audio.start(f.start_s); };
    const li = el(
      "li", { className: "finding", tabIndex: 0 },
      el("span", { className: "finding-text", textContent: f.description }),
      el("span", { className: "finding-num" },
        `${metricLabel(f.metric)} `, el("b", { textContent: num(f.value) }), ` / ${num(f.threshold)}`),
      el("span", { className: "finding-when", textContent: `${deviceLabel(f.device)} · ${fmt(f.start_s)}–${fmt(f.end_s)}` }),
    );
    li.setAttribute("aria-label", `${f.description}, ${deviceLabel(f.device)} at ${fmt(f.start_s)}. Play it.`);
    li.onclick = listen;
    li.onkeydown = (e) => { if (e.key === "Enter") { e.preventDefault(); listen(); } };
    list.append(li);
  }
}

// "r2-v1" -> "Round 2, version 1"
function versionName(id) {
  const m = /^r(\d+)-v(\d+)$/.exec(id);
  // Tag only after "Try again": the first round needs no label.
  return m ? { title: `Version ${m[2]}`, tag: m[1] === "1" ? "" : `Try ${m[1]}` } : { title: id, tag: "" };
}

function renderOptions(resp) {
  state.options = resp.options;
  state.selected = resp.options[0]?.version_id || null;

  $("fix").hidden = false;
  $("done").hidden = true;
  $("fix-title").textContent = resp.options.length > 1 ? "Pick a version" : "Fixed version";
  $("fix-btn").classList.replace("btn-primary", "btn-secondary");
  document.querySelector(".actions").hidden = true; // "Try again" covers a retry from here
  $("fix-summary").textContent = resp.status === "passed"
    ? (resp.options.length > 1 ? "Each passes on every device. Pick the one that sounds best." : "")
    : "No version passes everywhere. Pick the trade-off you prefer.";

  const box = $("options");
  box.replaceChildren();
  for (const opt of resp.options) {
    const checks = el("div", { className: "checks" });
    for (const d of DEVICES.filter((d) => d.id !== "full")) {
      const ok = devicePasses(opt.retest, d.id);
      checks.append(el("span", { className: "check" }, el("span", { className: `lamp ${ok ? "pass" : "fail"}` }), d.short));
    }
    const name = versionName(opt.version_id);
    const card = el(
      "button", { className: "option" + (opt.version_id === state.selected ? " selected" : "") },
      el("div", { className: "option-head" },
        el("h4", { textContent: name.title }),
        el("span", { className: "option-tag", textContent: name.tag })),
      el("ol", {}, ...opt.recipe.map((step) => el("li", { textContent: step }))),
      checks,
    );
    card.setAttribute("aria-pressed", String(opt.version_id === state.selected));
    card.onclick = () => selectOption(opt.version_id);
    box.append(card);
  }

  $("ab-after").disabled = !state.selected;
  state.celebrate = true;
  setStage("fix");
  setMode("after");
}

function renderPlayButton() {
  const b = $("play-btn");
  b.innerHTML = audio.playing ? PAUSE_ICON : PLAY_ICON;
  b.setAttribute("aria-label", audio.playing ? "Pause" : "Play");
  document.body.classList.toggle("is-playing", audio.playing);
}

function renderAll() {
  renderTabs();
  if (!state.beatId) return;
  renderHeadline();
  renderTimeline();
  drawWave();
}

function setStage(stage) {
  document.body.dataset.stage = stage;
  $("new-beat-btn").hidden = stage === "load";
  showLoad(stage === "load");
}

// After the first beat, loading lives behind "New beat" so the listen screen fits one view.
function showLoad(open) {
  document.body.classList.toggle("load-open", open);
  $("new-beat-btn").setAttribute("aria-expanded", String(open));
  $("new-beat-btn").textContent = open && state.beatId ? "Close" : "New beat";
}

// ---------- actions ----------

function selectDevice(device) {
  if (!state.beatId) return;
  state.device = device;
  renderAll();
  document.querySelector(".device.active")?.scrollIntoView({ inline: "nearest", block: "nearest" });
  preload();
  audio.swap();
}

function setMode(mode) {
  state.mode = mode;
  // With more than one version, "After" says which one you're hearing.
  $("ab-after").textContent = state.options.length > 1 && state.selected
    ? versionName(state.selected).title : "After";
  $("ab-before").classList.toggle("active", mode === "before");
  $("ab-after").classList.toggle("active", mode === "after");
  $("ab-before").setAttribute("aria-pressed", String(mode === "before"));
  $("ab-after").setAttribute("aria-pressed", String(mode === "after"));
  renderAll();
  audio.swap();
}

function selectOption(versionId) {
  state.selected = versionId;
  document.querySelectorAll(".option").forEach((c, i) => {
    const on = state.options[i].version_id === versionId;
    c.classList.toggle("selected", on);
    c.setAttribute("aria-pressed", String(on));
  });
  preload();
  setMode("after");
  $("timeline").scrollIntoView({ behavior: "smooth", block: "center" });
  if (!audio.playing) audio.start(audio.position());
}

async function analyze() {
  const file = $("file-input").files[0];
  const demo = $("demo-select").value;
  const form = new FormData();
  if (file) form.append("file", file);
  else form.append("demo", demo);

  // A new beat: drop everything from the previous one before the request goes out.
  audio.reset();
  wave = null;
  state.beatId = null;
  $("results").hidden = true;
  $("fix").hidden = true;
  $("fix-progress").hidden = true;
  setStatus("fix-status", "");
  $("beat-name").textContent = "";
  $("fix-btn").classList.replace("btn-secondary", "btn-primary");
  document.querySelector(".actions").hidden = false;
  setStage("load");
  renderTabs();

  $("analyze-btn").disabled = true;
  setStatus("load-status", "Listening on 4 devices…", false, true);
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

    $("beat-name").textContent = `${file ? file.name : demo} · ${fmt(state.duration)}`;
    $("results").hidden = false;
    $("ab-after").disabled = true;
    $("ab-before").classList.add("active");
    $("ab-after").classList.remove("active");
    $("fix-btn").disabled = resp.findings.length === 0;
    setStage("listen");
    renderFindings();
    renderAll();
    preload();
    setStatus("load-status", "");
  } catch (e) {
    setStatus("load-status", e.message, true);
  } finally {
    $("analyze-btn").disabled = false;
  }
}

const STAGES = {
  starting: "starting the fixer",
  writing: "writing audio code",
  testing: "running it in the sandbox, re-testing all 4 devices",
  checked: "checking the result",
};

const OUTCOMES = {
  error: "the code failed or damaged the beat, trying again",
  fails: (f) => {
    // Devices that failed before the fix vs. ones the attempt broke.
    const before = new Set(state.findings.map((x) => x.device));
    const still = f.filter((d) => before.has(d)).map(deviceLabel);
    const broke = f.filter((d) => !before.has(d)).map(deviceLabel);
    const parts = [];
    if (still.length) parts.push(`still fails on ${still.join(", ")}`);
    if (broke.length) parts.push(`that try broke ${broke.join(", ")}`);
    return `${parts.join(", and ")}, trying again`;
  },
  passed: "passes on every device",
};

function renderProgress(p, elapsed) {
  const list = $("fix-progress");
  list.hidden = false;
  const row = (cls, lampCls, n, text) =>
    el("li", { className: cls }, el("span", { className: `lamp ${lampCls}` }),
      el("span", { className: "round-n", textContent: n }), el("span", { textContent: text }));
  list.replaceChildren(
    ...p.history.slice(-1).map((h) => {
      const text = h.outcome === "fails" ? OUTCOMES.fails(h.failing) : OUTCOMES[h.outcome] || h.outcome;
      return row(h.outcome, h.outcome === "passed" ? "pass" : "fail", `Round ${h.round}`, text);
    }),
  );
  if (p.running && p.round) {
    list.append(row("current", "", `Round ${p.round}/${p.max_rounds}`, `${STAGES[p.stage] || p.stage}…`));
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
      el("span", { className: "lamp pass" }),
      el("strong", { textContent: `${versionName(r.version_id).title} approved` }),
      el("a", { className: "btn btn-primary", href: r.download_url, textContent: "Download WAV" }),
      el("a", { className: "btn btn-secondary", href: r.report_url, textContent: "Report" }),
    );
    done.hidden = false;
    setStage("done");
  } catch (e) {
    setStatus("fix-status", e.message, true);
  }
}

// ---------- wiring ----------

function tick() {
  const pos = audio.position();
  if (state.duration) $("playhead").style.left = `${(100 * pos) / state.duration}%`;
  $("time").textContent = `${fmt(pos)} / ${fmt(state.duration)}`;
  if (wave && Math.abs(pos - wave.drawnAt) > 0.01) paintWave(pos);
  requestAnimationFrame(tick);
}

async function init() {
  try {
    for (const name of await api("/demo-beats")) {
      $("demo-select").append(el("option", { value: name, textContent: name.replace(/\.wav$/, "").replaceAll("_", " ") }));
    }
  } catch {}

  const refreshAnalyze = () => {
    const f = $("file-input").files[0];
    $("file-label").textContent = f ? f.name : "Upload a file";
    $("file-input").closest(".file-field").classList.toggle("has-file", Boolean(f));
    $("analyze-btn").disabled = !(f || $("demo-select").value);
  };
  $("demo-select").onchange = () => { $("file-input").value = ""; refreshAnalyze(); };
  $("file-input").onchange = () => { $("demo-select").value = ""; refreshAnalyze(); };

  $("analyze-btn").onclick = analyze;
  $("new-beat-btn").onclick = () => showLoad(!document.body.classList.contains("load-open"));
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
    if (["TEXTAREA", "SELECT", "INPUT"].includes(e.target.tagName) || !state.beatId) return;
    if (e.code === "Space") { e.preventDefault(); $("play-btn").click(); }
    if (e.key === "a" && state.selected) setMode(state.mode === "before" ? "after" : "before");
  });

  window.addEventListener("resize", () => state.beatId && drawWave());

  setStage("load");
  renderTabs();
  renderPlayButton();
  tick();
}

init();
