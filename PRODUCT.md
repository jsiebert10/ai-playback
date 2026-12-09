# Product

<!-- impeccable:product-schema 1 -->

## Platform

web

## Users

Primary audience right now: judges watching a live demo, on a projector or laptop, for a few minutes. They must understand what the agent did without being music producers themselves.

The product's intended user: reggaeton and trap producers who want to know how their beat will sound on the speakers it will really be played on, before they release it.

## Product Purpose

Playback checks how a beat translates to four real listening devices (phone, earbuds, car, mono club system), finds what breaks, fixes it with generated audio code, and re-tests every device. Success: the producer (or judge) hears the problem on a device, hears it fixed, and sees every device pass.

## Positioning

Not a generic mastering plugin. Every finding is backed by a deterministic measurement on a simulated device (a skeptic agent drops findings with no measurement behind them), and every fix is re-tested on all four devices before the producer sees it. When no version passes everywhere, it shows two options and names the tradeoff instead of hiding it.

## Operating Context

Flow: load a beat (demo beat or own WAV, max 90 s) → listen on each device, before vs after, with problem regions marked on the waveform → run the fixer (live progress, multiple rounds) → pick a version, approve or reject with a note → download the fixed WAV and a report with the recipe for the DAW.

Listening is loudness-matched (-16 LUFS) so "after" can't win by being louder. The original upload is never modified.

## Capabilities and Constraints

- Frontend is plain HTML/CSS/JS served by FastAPI from `static/`, no build step.
- Devices: phone, earbuds, car, club (mono). Plus "Original" (unsimulated) for listening.
- Metrics per device come from `contracts.py` (`808_energy_survival`, `harsh_peak_3_6khz`, `low_end_over_kick`, `mono_level_loss`, `bass_masking`); pass/fail per time window.
- Fixer returns 1 option when it passes everywhere, 2 with a tradeoff otherwise.
- Keyboard: Space plays/pauses, A toggles before/after.

## Brand Commitments

- Name: **Playback**.
- Language: English.
- Existing motif: a spinning vinyl record as the loading indicator.
- Look: simple, clean and pleasing, with only what's necessary on screen. No cultural, regional or genre themes (confirmed by Angel, 2026-12-08).

## Evidence on Hand

- Real reference beats in `beats/` and demo beats in `data/demo_beats/`.
- No testimonials, users, or benchmark claims exist; do not invent any.

## Product Principles

1. Ears first: every finding leads to hearing it, on the right device, at the right second.
2. Proof over claims: show the measurement and the pass/fail, not adjectives.
3. Readable from across the room: a judge should get the story (broken → fixed → passes everywhere) in seconds.
4. Honest tradeoffs: when a fix costs something, say so plainly.
