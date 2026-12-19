---
name: composition
description: "Layout and grid decisions for analysing a reference post and placing our version: one focal point, the eye path, white space, the 24 px module and 12-column grid, margins, proximity (CRAP), weight and tempo, breaking the grid once, minimalism — what goes into the prompt and what into the text layer."
version: 1.0.0
author: Marketolog
metadata:
  hermes:
    tags: [Design, Composition, Layout, Grid, CRAP, Hierarchy, Instagram]
    related_skills: [typography, color, static-ad-formats, text-layer, design-review]
---

# Composition (grid + eye path + weight + CRAP — distilled)

Two layers: background/object — the image prompt; text/panels/logo — `design_text_layer`. Focus, white space and the eye path are decided in the prompt; grid, margins, sizes and alignment in the text layer.

## Rules

**Focus and eye path**
1. **One focal point.** Its height ≥ 50% of the frame (50–80% in a minimal post), inside the central 60%, ≤ 5% off a rule-of-thirds line. Contrast with the background ≥ 3:1; empty space of one element's height around it. In a puzzle feed the face stays readable when cropped.
2. **Eye path = 2 points + 1 bridge.** Headline in the top 25%, CTA in the bottom-right 25%; between them exactly 1 guide (gaze, hand, product axis, diagonal) pointing at the CTA. Don't draw arrows.
3. **White space ≥ 30%** (≥ 40% in a text-heavy post, on one side). Ask for the text zone in the prompt as "negative space" in advance.

**Grid and spacing**
4. **24 px module.** Margins, gutters, panels, line heights — multiples of 24. An element starts on a column edge, never in the middle of a gutter.
5. **Margins 72 / 72 / 96 / 72** (top / right / bottom / left) for text and panels — the heavier bottom keeps the layout from sinking; the picture may bleed to the edge. Story: text only between y 250 and 1580 (Instagram UI). The same margins on every carousel slide.
6. **The picture takes ≥ 6 columns (dominant), the headline is second, everything else 1–2 columns.** Before laying out, sketch 3 skeleton variants; no layout before the picture is chosen.
7. **Alignment — 1 horizontal + ≤ 2 vertical lines.** A hard left or right edge; centre only as a deliberate choice (formal, calm message) and alone; centre + left mixed = error. Every element shares an edge with another; "almost aligned" by 2–5 px = error. Trapped white space (a closed white pool between two elements) — push an element to the edge.
7a. **Proximity: the gap between groups ≥ 2× the gap inside a group.** Inner 24 → outer ≥ 48 (72 in a dense post). A headline sits close to its own text and far from the block above. All gaps equal = no groups. Picture–text ≥ 24; ≥ 48 clear around text over a picture. Squint test: at 300 px 3–5 groups; more — merge, 1–2 — separate.

**Weight and tempo**
8. **3 levels; headline ≥ 2× subtitle; adjacent levels ≥ 1.25×.** Default post: `level` h1 107 / h2 44 / h3 35 px (scale base 44, ratio 1.25 — see `typography`); loud ad: ratio 1.333 (104 / 44 / 33); minimal: display 134 / 44 / 35 with fewer words. Max 2 font families. **Either the same or clearly different:** 40 vs 46 px = error, 46 vs 17 = intent; or a different weight/colour role. Contrast has 2 jobs — attract and order: name the focus first, contrast only shows it; if it confuses, reduce it.
9. **Tempo: hit → slow → pause.** The hero ≥ 50% of the area; detail text in 1 zone; the logo separate, ≥ 10% of its height clear around it.
10. **Answer on the opposite side.** A heavy element (picture, black block, bold headline) on one side → a light answer (small text or empty space) on the other; if the weight stays on one edge, one small element on the opposite edge runs off the frame (bleed, no margin). Bleed ≤ 1.
11. **Repeated blocks 3+2, not 3+3.** In a carousel the logo/font/colour role sits in the same place on every slide, ≥ 3 repeated elements (rule line, headline font, number position); a gallery rhythm is not even. **Every style used ≥ 2 times or it is the single focal surprise:** a one-off font/colour/line/radius is either repeated or deliberately the only one (12). Strengthen consistency (1 px line → 4 px). Repetition ≠ copy: 1 motif, 3 variants (size/colour/angle); "hanging" from the top or "sitting" on the bottom — one of them.

**Breaking and minimalism**
12. **Break exactly 1 element.** Rotated 45° (`rotate` in the text layer) or crossing the grid, at the message point (discount, date). Everything else 100% on the grid.
13. **Friction in 1 zone.** Tight leading 0.9, overlap ≤ 15%, a cropped letter — only in the zone of highest attention; body text 1.25–1.4.
14. **≤ 5 elements, background + 1 accent colour.** Each element has a 1-word job (focus / message / CTA / brand / answer); no job — delete it. Base white/black + 1 accent, contrast ≥ 7:1; the accent in ≤ 2 places — in the text the hook word and the CTA (`typography` 3); in the picture one object (black outfit + red shoes/lips = contrast; red everywhere = no focus). A background picture behind text at 20–40% opacity.

## Grid (text layer)
Post 1080×1350 and story 1080×1920 share the horizontal grid: margins 72 left/right, content 936, 12 columns × 56 px with a 24 px gutter (or 6 × 136). Formulas: `col_x(i) = 72 + 80·i` · `width(n) = 80·n − 24` · six columns `col_x(i) = 72 + 160·i`, `width(n) = 160·n − 24` · line heights round to 24 · logo height ≤ 48, in the bottom margin band (`y = H − 72`) or top-left · headline `max_width` 936 (it may run 10–20% over the picture). Story: text y 250–1580.

Lesson from the client (2026-10-10): from a reference take **the structure and the hook**; the person, gaze, clothes and setting come from the brand and are real. A UI object held in a hand must look held (contact shadow).

## Reference analysis (one line per format)
layout: [central / left text + right object / top text + bottom object / full frame] · focus: [what · % of frame] · path: [headline → bridge → CTA; bridge: gaze/hand/diagonal/none] · levels: [headline:subtitle:detail px · number of families] · grid: [margins px · 12/6 columns · multiples of 24?] · CRAP: [groups at 300 px · inner/outer gap ratio · edge left/right/centre · number of alignment lines · trapped space · repetition ≥ 3? · one-off style · adjacent levels ≥ 1.25×?] · white space: [~% · side] · break/bleed: [count · where · at the message point?] · elements: [N · jobless ones · 1 accent in ≤ 3 places?]

## Into the prompt
Grid, margins and px are never told to the model. Only:
- Focus: "single focal point, subject filling 60% of frame height, strong tonal contrast, no two elements of similar size".
- Text zone: "subject on the right two-thirds, clean empty left third for text".
- Eye path: "gaze and body angle toward the lower-right corner, diagonal leading line, empty lower-right area".
- Grouping/alignment: "props clustered tightly in one group, wide empty margin, all objects share a single left edge, nothing centered".
- Bleed: "a small object cut off by the left edge". Repetition: "the same geometric motif repeated three times at different scales and angles".
- Minimal: "plain seamless background, monochrome palette with one bold accent color: red, soft even lighting, no props, no text"; negative: "busy, cluttered, ornaments, texture".

## In the text layer
Margins / columns via `x`, `max_width` and `margins` · sizes by `level` from one scale · gaps `gap` 24 inside a group, ≥ 48 between groups · one `align` · panels (`box`, or a 45° `rotate` sticker) · logo · gradient/opacity · tight leading · ≤ 1 rotated element · counts: elements ≤ 5, accent ≤ 2 · then `design_check`: **300 px test** — headline readable? logo recognisable? 1 focus? 3–5 groups? no trapped white rectangle? Any "no" — redo.

## Quick error list
- Two focal points or the focus < 40% of the height; headline/subtitle < 1.5×.
- Headline and CTA in the same corner — no path; the gaze points away from the CTA.
- All margins equal — the layout sinks; 3 different gaps; an element in the middle of a gutter / not on 24.
- 2+ rotated/grid-breaking elements or 2+ bleeds.
- Friction across the whole post; the headline unreadable at 300 px; jobless decoration, 3+ colours, 3+ fonts.
- Background picture at 100% opacity behind text; text covering the background object.
- Gallery 3+3 — static; the logo outside the bottom margin.
- Centre "by habit"; centre + left mixed; 2–5 px "almost aligned" (7).
- Equal gaps — no groups; 4 elements in 4 corners, trapped white space (7a).
- Timid contrast 40 vs 46 px (8); every slide its own font — no repetition; the accent in 5+ places (11, 14).

## Sources
Satori Graphics (layout, eye path, weight, breaking, tempo, 300 px test; minimal design); Flux Academy (24 px grids, 3+2, bleed); Robin Williams "The Non-Designer's Design Book" (CRAP: 7, 7a, 8, 11, 14); Müller-Brockmann, grid systems.
