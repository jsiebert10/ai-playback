---
version: 1
slug: "static-index-html"
primary_target: "static/index.html"
related_targets: ["static/style.css","static/app.js"]
---

# Surface: Playback main screen (static/index.html)

Mode: Operate. Audience right now: judges at a live demo (projector or laptop, a few minutes). Job: load a beat, hear what breaks on each device, run the fixer, hear it fixed, approve.

Constraints: plain HTML/CSS/JS, no build step; keep every element id and behavior app.js relies on; keyboard Space / A. Show only what's necessary; details on demand.

## Direction contract

THESIS: One calm column that tells one story: which devices fail, hear it, fix it, hear it fixed. Refuses the dashboard of panels, numbers and tabs.

OWN-WORLD: Warm off-white ground, white surfaces with hairline borders and soft shadow, near-black ink, ink-black primary button, one indigo accent for the "after" sound and selection, soft red and green for fail and pass. Geist for everything, Geist Mono only for times and values. Rounded, quiet, generous space.

STORY: The judge sees a one-line verdict and four device pills with dots, plays it, presses Fix it, sees a single progress line, then sees every dot go green and hears After. Approve, download.

FIRST VIEWPORT: Slim top bar (wordmark, beat name, New beat). Centered column: verdict headline with one sentence under it, row of five device pills, player card (play, waveform, time, Before/After), Fix it. Problem details collapsed under "Details".

FORM: The category standard at full craft (user took the standing exit); seed: none (pinned) "no puerto rico stuff bro, just make it simple aesthetic and pleasing" + "id like much less info on the screen, just whats neccesary"

FINISH: unreviewed and undocumented is unfinished; this build ends with the finish review, the verdict, DESIGN.md, and every shipping raster carrying its provenance
