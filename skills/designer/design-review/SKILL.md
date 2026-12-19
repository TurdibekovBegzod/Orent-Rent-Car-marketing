---
name: design-review
description: "Judge a finished design before delivery: a 15-item checklist with measurable 0/1 tests, the score thresholds, the format tests (design_check: 300 px, grid crop, story zones, logo at 32 px), amateur signs, a pre-mortem, exactly one fix per round, the 3-line report."
version: 1.0.0
author: Marketolog
metadata:
  hermes:
    tags: [Design, Review, QA, Checklist, Instagram]
    related_skills: [composition, typography, color, image-models, text-layer]
---

# Design review — the result with your own eyes

Look at the result (`vision_analyze`) next to the reference. **Macro** first (300 px, crops), then **micro** (letters, sizes). Every item is 0/1 — do what the "how" column says, no guessing. The text layer's report and `design_check`'s numbers are evidence; quote them.

## Checklist

| # | Criterion | How it is measured (0/1) |
|---|---|---|
| 1 | One focal point, where the reference had it | at 300 px the eye lands first on the main object; a competing object = 0 |
| 2 | Face/product undamaged | zoomed in (`vision_analyze` with `region`): 5 fingers, symmetric eyes, label letters right, natural hand anatomy |
| 3 | Product colour/shape exact | side by side with the reference/product photo: the brand HEX looks the same, the outline unchanged |
| 4 | Text place | empty zone ≥ 30% of the area (no text yet), or the text reads at 300 px |
| 5 | Palette: 3 colours + tints/shades, 1 accent | count the colours (`design_check` palette, `distinct_hues` ≤ 3); a tone outside the brand list = 0; stock backgrounds recoloured to the brand |
| 6 | Light in the reference's mood | direction · hardness · warmth — 3/3 match; 2/3 = 0 |
| 7 | Background not busy, no artefacts | zoomed: strange objects, doubled things, a broken hand = 0; ≤ 3 background objects; no stray UI (dots, arrows, invented logos) |
| 8 | Format and safe zone | the canvas exactly 1080×1350 / 1080×1080 / 1080×1920 (`design_check` `canvas`); in the grid crop and the story zones the focus and headline stay whole |
| 9 | Micro-typography | ’ (no prime '), oʻ gʻ right; no cut letters; contrast ≥ 4.5:1 (headline ≥ 3:1) — the layer's report; smallest text ≥ 30 px |
| 10 | The "hook" kept | the element that made the reference work (expression, contrast, unusual angle) is in ours too — name it |
| 11 | 1 slide = 1 idea, CTA = 1 verb | body ≤ 3 lines / ≤ 25 words; no filler slide; 1 command in the CTA (comment OR save OR share) |
| 12 | Type system | ≤ 2 families, a post ≤ 3 sizes (an inner carousel slide ≤ 2 + one fixed label), ≤ 2 weights per family, ≤ 2 text colours + the accent, left-aligned; CAPS only in a headline ≤ 6 words; body in sentence case |
| 13 | Template and system stable | the footer at the same px on every slide (±0); logo ≤ 4% of the height (≈ 54 px of 1350); post + story share one HEX set and one font |
| 14 | Feeling ↔ meaning | the brief's 1 feeling word ↔ colour / type / picture — 3 links; the picture shows the noun of the headline; trend elements ≤ 1 |
| 15 | Realism: the people are ours | clothes/setting not copied from the reference (the brand's setting); gaze to the camera or meaningful; a UI object in a hand looks held (contact shadow, fingers); avatar circles hold photos, no empty discs |

**Score = points / 15.** Not a carousel — items 11 and 13 are measured on the whole post (CTA, footer, logo).

**An unresolved tool warning is a 0, not a note.** Every warning left in the last `design_text_layer` report or in `design_check` zeroes its item: contrast, small text, missing glyph → 9; overlap, a word alone on a line, too many fonts → 12; story UI zone, wrong canvas → 8; logo contrast → 13; too many hues → 5; busy background behind text → 7. Fix it and re-run, or list it in the report as a failed item — never score 15/15 over a warning. The only accepted ones: the brand font lacking ʻ (‘ is fine) and a logo with no light version yet (say so once).

**≥ 80% (12–15) — deliver.** **60–79% (9–11) — fix one item, the lowest**, by regeneration or in the layer. **< 60% (≤ 8) — the model or the approach is wrong:** back to `image-models` (most often: no reference given, or the reference only described in words). At most 2 rounds; then give 2 variants and say what is still weak.

## Format tests (`design_check`)
Before scoring, run `design_check` (with `reference` and `logo` when you have them) and look at the sheet:
1. **300 px** — 1 focus, the headline readable, the logo recognisable. Fails → items 1/4/13 = 0.
2. **Grid crop** — the focus and headline inside the centre crop. Fails → item 8 = 0.
3. **Story 9:16** — the headline and CTA outside the red UI zones. Fails → item 8 = 0.
4. **Logo at 32 px on white / black / the image** — contrast ≥ 3:1, 3/3 (`logo_contrast`); the shape recognisable in one colour. Fails → item 13 = 0.

File name `brand-format-topic-vN` (the layer's `name`).

## Amateur signs (looks like → measure → fix)

| Sign | Looks like | Measure | Fix |
|---|---|---|---|
| Locked to one size | great as a post, the headline cut in a story | focus + whole headline in 3 formats, not 3/3 = fail | the 9:16 safe zone, the headline in the central block |
| Micro polished, macro unseen | perfect spacing, no hierarchy | the review didn't start at macro | 300 px test first, then sizes |
| Pretty but feelingless | a universal "clean" look that fits 3 brands | feeling word ↔ colour/type/picture, fewer than 3 links = fail | swap the neutral element (calm → pastel/rounded; urgent → red + heavy type) |
| Style, not system | post and story look like two brands | HEX + font list of 3 formats, ≥ 1 difference = fail | no colour outside the palette, 1 font family |
| Palette without backgrounds | great on white, the logo vanishes on black | contrast ≥ 3:1 on 3 backgrounds, 3/3 | a light and a dark logo version, text on a panel |
| "Just today" logo | the logo over a photo, small, textured | not recognisable in one colour at 32 px | a clean zone or a panel behind it, height 40–54 px (≤ 4% of 1350) |
| Trend pile | glitch + gradient + 3D letters in one post | trend elements > 1 | keep 1 |
| The order taken literally | "a nice post" — no goal/CTA | the task has no "what we solve" = 0 | one question back (Kanban: on the card + block), no generation |

**Pre-mortem — 3 questions:** could the sign be misread? does the palette work on 3 backgrounds? is the text readable on a phone (≥ 30 px)? One "no" — don't deliver.

## The fix — one change

Take the lowest item and change only that: `Same as before, but move the subject to the right third and leave the left 40% empty.` Don't rewrite everything — the parts that worked break; keep the same references.

- **Edit (image model):** background, colour, empty space — `image_generate` with the current image as `image_url` + one change + "keep everything else identical".
- **Code (text layer):** items 8, 9, 11, 12, 13 — crop, ’, sizes, footer px; no generation needed.
- **Regenerate:** only items 1, 2, 6, 7, 10, 15.

Still < 60% in round 2 — stop, back to `image-models`.

## How a mentor fixes it (Chris Do critiques)

| Mistake | Fix |
|---|---|
| 5 points + notes on one slide, ~120 words | 5 points = 5 slides, ≤ 25 words each; split the content instead of a filler ("Tayyormisiz?") |
| CAPS + brush script + 3 sizes + 2 fonts + centred | 1 font, 2 sizes, left, sentence case; the best slide becomes the standard for the rest |
| 3–4 commands in the CTA + a font name + decoration | a face + 1 verb ("comment below"), the rest goes |
| The footer moves 5–10 px, the logo big | a master template: the footer as a constant, the logo as text or ≤ 4% |
| A stock background came in with 4 colours; an elephant outside the palette | recolour the background to the brand, 3 colours + tints; the object into the palette |
| A clip-art slide in a photo series; a vector arrow next to hand lettering | 1 visual language: all photo OR all flat; the arrow in the main graphic's texture or removed |
| The word "brands" with a like icon in the picture; a prime apostrophe | the picture shows the headline's noun; ’ |
| Slides 1–8 "stress" stock, slide 9 a diagram + "DM qiling" | teach the method on 1–8 with examples; value : pitch ≥ 12 : 1 |

## Report (3 lines)

Score X/15 (Y%) · what I changed (relative to the reference, with the failed item numbers) · generations used. In doubt — give 2 variants, don't choose for the client. When the client corrects a design — write the lesson into the `design_log` note.

## Sources
The Futur, Chris Do — 7 carousel critiques (items 5, 9, 11–13); Satori Graphics — micro/macro, amateur signs, pre-mortem (items 8, 13, 14).
