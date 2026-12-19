---
name: text-layer
description: "Text on an AI image with code (design_text_layer) — the two-layer method: when the image model may write the text and when the text layer must; how to call the tool, read its report and fix warnings; panels, gradients, the logo, Uzbek apostrophes, kerning and the size scale."
version: 1.0.0
author: Marketolog
metadata:
  hermes:
    tags: [Design, Text Layer, Typography, Pillow, Uzbek, Instagram]
    related_skills: [typography, composition, image-models, design-review]
---

# Text layer — the "two layers" method

Professional designers work this way too: background/object is a picture, text is a vector layer. Image models break Uzbek text (especially oʻ gʻ), so:

**Background from `image_generate` (no text) → `design_text_layer` → text, panels, logo, gradient.**

## When the model writes, when the layer writes — a measurable line
| Criterion | The image model writes (GPT Image, Nano Banana Pro, Ideogram) | `design_text_layer` |
|---|---|---|
| Alphabet | Latin (English, or Uzbek without apostrophes) | Cyrillic; oʻ gʻ (apostrophes/diacritics) |
| Word count | ≤ 12 words in total | > 12 words |
| Text blocks | ≤ 3 (headline + subtitle + CTA) | 4+ blocks, an ingredient list, a paragraph |
| Numbers | none or 1 simple one ("50%") | price, phone, address, @handle, date |
| Font | its name in the prompt (`Poppins Bold`), the text in quotes | a brand font file, an exact px size |
| Format | 1 post, decorative (3D letters, neon) | a carousel — the same place/font on every slide |
| An existing image | translating / swapping 1 word, keeping the layout (an edit) | adding new text |

Rule: **if any one of the 7 criteria falls in the right column — the text layer.** When the model did write text, look at it letter by letter (`vision_analyze`); 1 wrong letter = a reject — not another generation, but the text layer on a clean background.

## Using it
`design_text_layer` with:
- `image` — the background path (the `image_generate` result, a client photo, a task attachment); omit it for a flat `background` colour.
- `canvas` — `post` / `square` / `story` / `landscape`; `fit: cover` and `focus` (center / top / bottom) decide what the crop keeps.
- `overlays` — a gradient from the text side, or a `box` panel.
- `logo` — the brand kit's logo file, `pos`, `width` or `height`.
- `scale` + `texts[]` in reading order: `text`, `level`, `font`, `weight`, `color`, `pos`, `gap`, `max_chars`, `tracking`, `uppercase`, `tabular`, `box`, `rotate`.
- `name` — the file name hint (`brand-format-topic-v1`).

The result: the PNG path in `/opt/data/exports/<date>/` + a report per block (size, font, lines, longest line, bbox, contrast) + `warnings`. **Fix every warning and run it again** — then look at the picture yourself (`vision_analyze`): cut letters, apostrophes, contrast, safe zone. Then `design_check`.

## Rules
- Fonts: the installed families (`typography` 7a) or the brand font file from the brand kit; nothing given — Inter.
- A panel (coloured rectangle, `box`) under the text when the background is busy (the report says "busy background"); opacity 0.85–0.95.
- Text must not cover the background object (face, product) — the prompt must have asked for that place as "negative space".
- Gradient overlay: 0.45–0.60 darkening from the text side, the rest clean.
- No text-layer text over an image that already has AI text — two fonts/styles clash. Either fully AI (within the limits above) or a `no text` background + the text layer.
- **Normalisation is automatic** (every block, before drawing, `uz_apostrophe` default true): o'/g'/o‘ → oʻ gʻ (U+02BB; fonts without it — Manrope, Rubik, Roboto Slab, Bebas Neue — get ‘ and a warning), ' inside a word → ’, "…" → “…” (« » in Cyrillic), number ranges → en dash (phone numbers untouched), " - " → —, ... → …, thousands kept on one line. A suffix after a word ending in o/g — type ’ yourself (blog’da). A prime ' or a straight " left in the picture = reject.
- **Kerning and numbers.** Kerning is always on (also with tracking); prices / columns / tables → `tabular: true` (Inter and Manrope have tabular figures; a decorative display font often doesn't → set the price in the working font); body proportional; lining figures next to CAPS. Still look at "TA / AV / Yo".
- **The size scale lives in `scale`:** `{"base": 44, "ratio": 1.25}` → body/h2 44, h3/pre 35, h1 107, display 134 (1.333: 33 / 104 / 139); a post uses 3 sizes, a carousel ≤ 4; the smallest text ≥ 30 px, body 42–70. Body `line_height` 1.25 (≤ 30 characters) / 1.4 (40+), `tracking` 0, `max_chars` 42 (if it overflows, `max_width` shrinks, not the size). H1 lower case 1.05 and `tracking` −3; H1 CAPS 1.0 and +6…+10; H3/CTA CAPS at 35 → +3, 1.3. Details — `typography` 1a / 10 / 10a.
- One rotated element at most (`rotate`, a discount or date sticker — `composition` 12).

## Sources
Butterick "Practical Typography" + Google Fonts Knowledge (typographic normalisation, kern/tnum, the modular scale, 30–45 characters, the 30 px floor); AI Master, Nano Banana Pro (the model's text limits: Latin, ≤ 12 words, ≤ 3 blocks, the font name; translation edits; "1 wrong letter = reject").
