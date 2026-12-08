---
name: Playback
description: Hear your beat on every speaker, in one calm column that goes from broken to fixed.
colors:
  ground: "#f7f6f3"
  surface: "#ffffff"
  sunk: "#f1efea"
  line: "#e6e3dc"
  line-strong: "#cfccc4"
  ink: "#1b1b1f"
  ink-hover: "#33333a"
  ink-2: "#5f5e66"
  ink-3: "#6a6970"
  accent: "#4f46e5"
  accent-soft: "#eceafd"
  fail: "#c8343a"
  fail-on-ink: "#ff8a8e"
  pass: "#1a8f5a"
  pass-on-ink: "#5ad39a"
  pass-soft: "#e6f4ec"
  warn: "#b25e09"
  eq-1: "#4f46e5"
  eq-2: "#ec4899"
  eq-3: "#f59e0b"
  eq-4: "#10b981"
  eq-5: "#0ea5e9"
typography:
  display:
    fontFamily: "Geist, system-ui, -apple-system, sans-serif"
    fontSize: "clamp(36px, 5vw, 52px)"
    fontWeight: 600
    lineHeight: 1.08
    letterSpacing: "-0.03em"
  headline:
    fontFamily: "Geist, system-ui, -apple-system, sans-serif"
    fontSize: "clamp(34px, 4.6vw, 48px)"
    fontWeight: 600
    lineHeight: 1.1
    letterSpacing: "-0.03em"
  title:
    fontFamily: "Geist, system-ui, -apple-system, sans-serif"
    fontSize: "24px"
    fontWeight: 600
    letterSpacing: "-0.02em"
  title-sm:
    fontFamily: "Geist, system-ui, -apple-system, sans-serif"
    fontSize: "17px"
    fontWeight: 600
  lede:
    fontFamily: "Geist, system-ui, -apple-system, sans-serif"
    fontSize: "18px"
    fontWeight: 400
    lineHeight: 1.55
  body:
    fontFamily: "Geist, system-ui, -apple-system, sans-serif"
    fontSize: "16px"
    fontWeight: 400
    lineHeight: 1.55
  body-sm:
    fontFamily: "Geist, system-ui, -apple-system, sans-serif"
    fontSize: "15px"
    fontWeight: 400
    lineHeight: 1.55
  label:
    fontFamily: "Geist, system-ui, -apple-system, sans-serif"
    fontSize: "13px"
    fontWeight: 500
  mono:
    fontFamily: "Geist Mono, ui-monospace, monospace"
    fontSize: "14px"
    fontWeight: 400
    lineHeight: 1
    fontFeature: "tnum"
  mono-sm:
    fontFamily: "Geist Mono, ui-monospace, monospace"
    fontSize: "13px"
    fontWeight: 400
    lineHeight: 1.5
    fontFeature: "tnum"
rounded:
  inset: "7px"
  control: "10px"
  card: "14px"
  pill: "999px"
  round: "50%"
spacing:
  hair: "6px"
  xs: "8px"
  sm: "12px"
  md: "16px"
  card: "20px"
  lg: "24px"
  gutter: "32px"
  section: "48px"
components:
  button-primary:
    backgroundColor: "{colors.ink}"
    textColor: "{colors.surface}"
    rounded: "{rounded.control}"
    padding: "10px 20px"
    height: "44px"
  button-primary-hover:
    backgroundColor: "{colors.ink-hover}"
  button-primary-disabled:
    backgroundColor: "{colors.sunk}"
    textColor: "{colors.ink-3}"
  button-primary-big:
    backgroundColor: "{colors.ink}"
    textColor: "{colors.surface}"
    rounded: "{rounded.control}"
    padding: "12px 32px"
    height: "52px"
  button-secondary:
    backgroundColor: "{colors.surface}"
    textColor: "{colors.ink}"
    rounded: "{rounded.control}"
    padding: "10px 20px"
    height: "44px"
  button-quiet:
    backgroundColor: "transparent"
    textColor: "{colors.ink}"
    rounded: "{rounded.control}"
    padding: "6px 14px"
    height: "36px"
  button-quiet-hover:
    backgroundColor: "{colors.surface}"
  button-play:
    backgroundColor: "{colors.ink}"
    textColor: "{colors.surface}"
    rounded: "{rounded.round}"
    size: "48px"
  device-pill:
    backgroundColor: "{colors.surface}"
    textColor: "{colors.ink}"
    typography: "{typography.body-sm}"
    rounded: "{rounded.pill}"
    padding: "8px 16px 8px 14px"
    height: "40px"
  device-pill-active:
    backgroundColor: "{colors.ink}"
    textColor: "{colors.surface}"
  segmented-track:
    backgroundColor: "{colors.sunk}"
    rounded: "{rounded.control}"
    padding: "3px"
  segmented-option:
    backgroundColor: "transparent"
    textColor: "{colors.ink-2}"
    rounded: "{rounded.inset}"
    padding: "6px 16px"
    height: "36px"
  segmented-option-active:
    backgroundColor: "{colors.surface}"
    textColor: "{colors.ink}"
  segmented-option-after-active:
    backgroundColor: "{colors.surface}"
    textColor: "{colors.accent}"
  card:
    backgroundColor: "{colors.surface}"
    rounded: "{rounded.card}"
    padding: "20px"
  option-card:
    backgroundColor: "{colors.surface}"
    textColor: "{colors.ink}"
    rounded: "{rounded.card}"
    padding: "18px 20px"
  field:
    backgroundColor: "{colors.surface}"
    textColor: "{colors.ink}"
    rounded: "{rounded.control}"
    padding: "9px 13px"
    height: "44px"
  status-lamp:
    backgroundColor: "{colors.line-strong}"
    rounded: "{rounded.round}"
    size: "9px"
  status-lamp-fail:
    backgroundColor: "{colors.fail}"
  status-lamp-pass:
    backgroundColor: "{colors.pass}"
  done-banner:
    backgroundColor: "{colors.pass-soft}"
    textColor: "{colors.ink}"
    rounded: "{rounded.card}"
    padding: "16px 20px"
---

# Design System: Playback

## Overview

**Creative North Star: "The Quiet Listening Room"**

Playback is one calm column on warm paper. It tells a single story from top to bottom: which devices fail, hear it, fix it, hear it fixed. Everything that is not part of that story is either removed or folded away behind "Details". The screen holds a sentence-length verdict, a row of device pills with a coloured dot each, one player card, and one big ink-black button. Numbers exist, but only when asked for.

The look is simple and pleasing, in the user's words, with much less on the screen. White cards sit on a warm off-white ground with hairline borders and a soft, barely-there shadow. Type is one family, Geist, set large and tight for the verdict and plain for everything else. Colour is held back so that it can mean something: red and green are only ever verdicts, and a single indigo marks the fixed sound, the current selection and keyboard focus.

The system rejects the dashboard of panels, numbers and tabs, and it rejects themed dressing: no cultural, regional or genre themes (a durable brand commitment in PRODUCT.md, confirmed by the user). It replaces an earlier dark "sound system" world that the user turned down; nothing from that world carries over.

**Key Characteristics:**
- One centred column (760px), generous vertical space, nothing in a sidebar.
- Warm off-white ground, white surfaces, hairline borders, one soft shadow.
- Ink-black for the action, indigo for "after" and selection, red and green for verdicts only.
- Geist for everything; Geist Mono only for times and measured values.
- Rounded throughout: 14px cards, 10px controls, pill-shaped device switches, circular play button and dots.
- Details on demand: findings and numbers live in a collapsed disclosure.

## Colors

A warm neutral paper palette with near-black ink, one cool indigo accent, and a red/green pair reserved for pass and fail.

### Primary
- **Ink** (ink): The primary action colour. Fills the primary button, the round play button, the active device pill and the playhead. Action is black, never coloured.
- **Ink Hover** (ink-hover): The hover state of every ink-filled control; a half-step lighter, never a colour change.

### Secondary
- **Fixed-Sound Indigo** (accent): Means "after", "selected" or "focused". It draws the After waveform, the active After label, the selected option card's border, the 2px focus outline, the current-round dot while fixing, and the small bar-graph glyph in the wordmark.
- **Indigo Wash** (accent-soft): The 3px ring around a focused field or selected option card, and the text-selection background.

### Tertiary
- **Fail Red** (fail): A device or window that fails its measurement. Status dots, the verdict word in the headline ("fail"), the 7% tint over problem regions on the waveform, the measured number in a finding, and error status text.
- **Pass Green** (pass): A device that passes. Status dots and the verdict word when everything passes.
- **Fail Red on Ink / Pass Green on Ink** (fail-on-ink, pass-on-ink): Lighter versions of the two verdict colours, used only for the status dot inside the active (ink-filled) device pill so the dot stays readable on black.
- **Pass Wash** (pass-soft): Background of the final "approved" banner.
- **Tradeoff Amber** (warn): The single sentence naming a fix's tradeoff on an option card. Nothing else is amber.

### Neutral
- **Paper** (ground): The page background and the browser theme colour. Warm, not grey.
- **Surface White** (surface): Cards, fields, idle device pills, the active segment of the Before/After toggle, and text on ink.
- **Sunk** (sunk): The recessed track behind the Before/After toggle and the disabled primary button.
- **Hairline** (line): Every 1px border at rest, and the divider above Details.
- **Hairline Strong** (line-strong): Border on hover, the idle status dot before a beat is measured, and the scrollbar thumb.
- **Ink 2** (ink-2): Secondary text: the lede, the sentence under the verdict, field labels, time readout, progress lines, option steps.
- **Ink 3** (ink-3): Tertiary text: beat name in the top bar, "or", option tags, finding timestamps, placeholders, disabled labels, the select chevron.

### Named Rules
**The Ink Action Rule.** The thing to press is ink-black. Indigo is never a button fill.

**The One Indigo Rule.** Indigo means the fixed sound, the current selection, or focus. If it marks anything else, it is wrong.

**The Verdict Colour Rule.** Red and green appear only where a measurement produced a pass or a fail. They are never decoration, never a brand colour, never a hover.

## Typography

**Display Font:** Geist (with system-ui, -apple-system, sans-serif)
**Body Font:** Geist (same stack)
**Label/Mono Font:** Geist Mono (with ui-monospace, monospace)

**Character:** One clean grotesk at every size, tight and confident at the top, plain and readable below. The mono face is a tool, not a style: it appears only where digits must line up.

Both families are self-hosted variable fonts (weights 100 to 900, latin and latin-ext subsets, `font-display: swap`), and the latin Geist file is preloaded. The build uses weights 400, 500 and 600 only.

### Hierarchy
- **Display** (600, clamp 36 to 52px, 1.08, -0.03em, balanced wrap): The load-screen promise, "Hear your beat on every speaker." Once per screen, only before a beat is loaded.
- **Headline** (600, clamp 34 to 48px, 1.1, -0.03em): The verdict once a beat is loaded, e.g. "3 of 4 devices fail". The verdict word alone is coloured fail red or pass green.
- **Title** (600, 24px, -0.02em): Section titles such as "Fixed version". Title-sm (600, 17px) names an option card. The wordmark is 18px 600 at -0.01em.
- **Lede** (400, 18px, max 44ch, balanced): The sentence under the display line. The sentence under the verdict is 17px in ink-2, max 58ch.
- **Body** (400, 16px, 1.55): Default text and button labels (buttons at 500).
- **Body-sm** (400 or 500, 15px): Device pills, status lines, progress rounds, Details summary, option steps.
- **Label** (500, 13px, ink-2): Field labels above inputs, in sentence case.
- **Mono** (400, 14px, tabular numerals): The time readout and round numbers (500). Mono-sm (13px) for finding timestamps and measured values.

### Named Rules
**The One Family Rule.** Geist for everything. Geist Mono only for times, round numbers and measured values, always with tabular numerals.

**The Sentence Case Rule.** Every label, button and title is in sentence case. No uppercase, no letter-spaced captions.

## Layout

A single centred column. The top bar spans up to 1120px with 20px by 32px padding: wordmark on the left, the beat name beside it in ink-3 (truncated with an ellipsis), and a quiet "New beat" button pushed to the right. The page column below is 760px wide with 40px top, 32px side and 96px bottom padding.

The vertical rhythm is loose and even. The load intro sits 48px down with 36px below it. Inside the listen stage the order is fixed: verdict headline, a 10px gap, its sentence, 28px, the device pills, 16px, the player card, 24px, the Fix it row, then Details 32px below behind a hairline. The fixed-version section starts 48px below that. Option cards sit in an auto-fit grid (min 260px, 12px gap), so one option spans the column and two sit side by side.

Once a beat is loaded, the load form hides behind "New beat"; reopening it shows the card alone without the intro.

At 640px and below: side padding drops to 20px, the beat name disappears, the "or" between demo and upload disappears and the Analyze button goes full width, device pills become a single horizontally scrolling row that bleeds to the screen edges, the waveform drops from 120px to 96px tall, and finding rows stack their number under the text.

**The One Column Rule.** Nothing sits beside the story. No sidebars, no multi-panel dashboards; a second column appears only for the two option cards.

## Elevation & Depth

Mostly flat, with one soft lift. The load card and the player card carry a single diffuse shadow so they float slightly off the paper; everything else separates by hairline border or tonal step. Option cards have no shadow at rest; selection gives them an indigo border and a 3px indigo-wash ring instead. The Before/After toggle shows depth inside itself: a sunk track and a white active segment with a tiny shadow.

### Shadow Vocabulary
- **Card lift** (`box-shadow: 0 1px 2px rgba(27, 27, 31, .04), 0 4px 16px rgba(27, 27, 31, .05)`): The load card and the player card only.
- **Segment lift** (`box-shadow: 0 1px 2px rgba(27, 27, 31, .08), 0 1px 1px rgba(27, 27, 31, .04)`): The active half of the Before/After toggle.
- **Focus and selection ring** (`box-shadow: 0 0 0 3px` in indigo wash, with an indigo border): Focused fields and the selected option card.

### Named Rules
**The One Shadow Rule.** One soft shadow, on the main cards. Never stack shadows to signal importance; use the ink button for that.

## Shapes

Soft, rounded and consistent. Containers (load card, player card, option cards, the approved banner) use 14px corners. Controls (buttons, fields, the Before/After track, finding rows on hover) use 10px; the active toggle segment nests inside at 7px. Device pills are fully round-ended. The play button, every status dot, and the vinyl loader are circles. Waveform problem regions are softly rounded tints (6px). The waveform itself is drawn as 2px rounded bars with 2px gaps, centred on the midline.

Borders are 1px hairlines everywhere. The upload field is the only dashed border, and it turns solid once a file is chosen. Small chevrons (select, Details) are drawn as two 1.5px border strokes rotated, not glyphs.

## Components

### Buttons
Calm and solid; one obvious action at a time.
- **Shape:** gently rounded (10px), 44px tall minimum.
- **Primary:** ink fill, white label at 500, 10px by 20px padding. "Fix it" uses the big size (52px tall, 32px side padding, 17px label). After a fix lands, Fix it steps down to secondary so Approve becomes the one primary.
- **Hover / Active:** hover lightens to ink-hover; press nudges the button down 1px. Transitions are 150ms on the system easing.
- **Disabled primary:** sunk fill, ink-3 label, not-allowed cursor.
- **Secondary:** white fill, hairline border, ink label; hover darkens only the border.
- **Quiet:** transparent with a hairline border, 36px tall, 14px label ("New beat"); hover fills white.

### Play button
A 48px ink circle with a white play or pause triangle (20px inline SVG). Hover goes to ink-hover; press scales to 0.96.

### Device pills
The device switcher and the verdict at once.
- **Style:** white, hairline border, fully rounded, 40px tall, 15px label at 500, a 9px status dot before the label.
- **Active:** ink fill, white label; the dot switches to its on-ink tint so red and green stay visible.
- **Original:** the unsimulated "Original" pill has ink-2 text and no dot.
- **Motion:** when measurements arrive or a fix lands, each dot changes colour over 400ms with an 80ms stagger from left to right. That colour change is the moment the fix lands.

### Before/After toggle
A segmented control at the right of the transport row: sunk track with 3px padding, two 36px segments. The active segment is white with the segment lift; an active After label turns indigo. After stays disabled until a fixed version exists.

### Player card / Cards
- **Corner Style:** 14px.
- **Background:** surface white on the paper ground.
- **Shadow Strategy:** card lift (see Elevation).
- **Border:** 1px hairline.
- **Internal Padding:** 20px (player: 18px top).

### Waveform (signature)
A 120px canvas inside the player card. Bars are drawn on a fixed scale, not normalised, so a quieter device render really looks smaller. It fills with colour as it plays: played bars are ink (#1b1b1f) for Before and indigo for After, and unplayed bars are a pale version of the same (#c9c5bc / #c9c5f6), so the eye knows both where the beat is and which version is playing. Swapping version or device fades the new render in (0.45s, slight unblur). Problem windows are fail-red tints at 7% opacity behind the bars. The playhead is a 2px ink line with rounded ends. Clicking anywhere jumps there.

### Option cards
White, hairline, 14px corners, 18px by 20px padding, left-aligned. Head row: title-sm name and an ink-3 tag. Below: numbered steps in ink-2, a wrap of small per-device dots with short device names, and, only when the fix costs something, one tradeoff sentence in amber. Hover strengthens the border; selected gets the indigo border and indigo-wash ring.

### Inputs / Fields
- **Style:** white, hairline border, 10px corners, 44px tall, 9px by 13px padding. Label above in the 13px label style.
- **Select:** native select with appearance removed and a drawn chevron in ink-3.
- **Upload:** dashed border, an upload arrow (CSS-masked SVG) and the file name; solid border and ink text once a file is chosen.
- **Textarea:** one row, vertical resize, ink-3 placeholder.
- **Focus:** border turns indigo with a 3px indigo-wash ring; no outline.

### Status line and vinyl loader (signature)
Status text sits under the action in 15px ink-2; errors turn fail red. While loading, a small spinning vinyl record (26px, 34px on the load screen) sits beside the text: dark grooves, an indigo label, a white tick so the rotation reads, 1.8s per turn. Under reduced motion it slows to 6s rather than stopping.

### Fix progress
A single line per round, not a log: a dot, the round number in mono, and a plain sentence ("Round 2/4 writing audio code…"). The current round's dot is indigo and blinks gently; finished rounds show red or green.

### Details disclosure
A hairline divider, then a "Details" summary in 15px ink-2 with a rotating chevron. Inside, each finding is a two-column row: description at 500 and its device and time range in mono-sm on the left, the measured value right-aligned with the number in fail red. Rows highlight white on hover and jump playback to that moment on click or Enter.

### Equalizer (signature)
Five or seven rounded bars in the five eq colours (indigo, pink, amber, green, sky): small in the wordmark, large above the load headline. They rest at fixed heights and dance only while a beat plays (0.45s) or the agent is working (1s); the load-screen one always dances. This is the one place the palette gets to play; the eq colours never carry state.

### Fix landing
When a fix comes back, each device dot pops (scales to 1.9x and back on a spring, 80ms apart) as it turns green, and the headline's verdict word springs in. Fix it carries a small wand icon that tilts on hover.

### Approved banner
Pass-wash background, 14px corners, a green dot, a bold line, and two buttons (Download WAV primary, Report secondary).

### Motion
A soft ease-out (`cubic-bezier(.16, 1, .3, 1)`) for state changes, and a light spring (`cubic-bezier(.34, 1.56, .64, 1)`) only for play-button, pill and wand hover and the fix-landing pops. 150ms for hover, border and press; 200ms for toggles and the Details chevron; 400ms for status-dot colour. Under `prefers-reduced-motion` all transitions are instant, and the progress blink, equalizer, pops and waveform fade stop.

## Do's and Don'ts

### Do:
- **Do** keep one story per screen in one 760px column: verdict, devices, player, one action.
- **Do** fill the single most important action with ink and keep every other button secondary or quiet.
- **Do** use indigo only for the after sound, selection and focus.
- **Do** use red and green only for measured fail and pass, and pair the colour with a label or aria text (a dot is never the only signal).
- **Do** put numbers, metrics and timestamps behind Details, set in Geist Mono with tabular numerals.
- **Do** use 14px corners for cards, 10px for controls, full rounding for device pills and dots.
- **Do** write labels, buttons and verdicts in plain sentence case.
- **Do** honour reduced motion: instant transitions, no blinking.

### Don't:
- **Don't** build a dashboard of panels, numbers and tabs on the first view.
- **Don't** add cultural, regional or genre themes, textures or motifs.
- **Don't** return to the dark sound-system look (black ground, cream poster capitals, yellow enamel); the user rejected it.
- **Don't** introduce a second accent hue or use indigo as a button fill.
- **Don't** use red or green for branding, decoration or hover states.
- **Don't** stack or darken shadows to show importance; the main cards carry one soft shadow and that is all.
- **Don't** use uppercase or letter-spaced labels.
- **Don't** use gradients on surfaces; the vinyl record is the only gradient, because it draws a physical object.
