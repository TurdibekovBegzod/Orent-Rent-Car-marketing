---
name: typography
description: "Headline, price and CTA hierarchy and type rules for text on images: 3 levels and one size scale, hook vs message, one accent in 2 places, the eye path, 6 contrast channels, font pairing by category (installed Google Fonts), text amount, leading, tracking, contrast, Uzbek apostrophes and number typography — and how to set them in design_text_layer."
version: 1.0.0
author: Marketolog
metadata:
  hermes:
    tags: [Design, Typography, Hierarchy, Fonts, Uzbek, Instagram]
    related_skills: [text-layer, composition, color, design-review]
---

# Typography and visual hierarchy

Lupton / Bringhurst / Butterick (type, size, leading) + Satori (hook → intrigue → message, the colour path, the eye path). Hierarchy is 80% in the text layer (`design_text_layer`), 20% in the prompt (background, hero).

## Rules
1. **3 levels (1080 px wide):** H1 hook 72–134 px, H2 explanation 36–48 px, H3 / CTA (price, date, @handle) 30–36 px; **H1 ≥ 2× H2** (1.3× = no hierarchy); a pre-head is H3-sized and is not a 4th level. **Floor 30 px** (1080 px ≈ 390 pt on a phone, 1 pt ≈ 2.77 px; iOS minimum 11 pt ≈ 30 px) — no label, @handle or source smaller. Body 42–70 px (iOS Body 17 pt ≈ 47).
1a. **One size scale: base × 1.25 (calm) or × 1.333 (loud ad), ≤ 5 steps:** 44 → 55 · 69 · 86 · 107 · 134, or 44 → 59 · 78 · 104 · 139. `design_text_layer` takes `scale: {"base": 44, "ratio": 1.25}` and `level`: **h1** = the first step ≥ 2× base (107 / 104), **display** = the next one (134 / 139), **h2** and **body** = base (44), **h3** and **pre** = base ÷ ratio (35 / 33, never below 30). A post uses 3 sizes; a carousel ≤ 4 across all slides and ≤ 2 per inner slide plus one fixed small label. 40 / 44 / 48 / 52 = no scale.
2. **Hook ≠ message:** the hook (picture or ≤ 3 words) takes the top ≥ 40% of the canvas; the actual message (price, date, address, CTA) sits in the bottom 25% at 30–36 px (when the discount is the hook it is H1, but date/address still stay at the bottom).
3. **1 accent colour, in exactly 2 places:** the hook word and the CTA/finisher; the accent ≤ 10% of the area, background and picture calm; red/orange on 1 element only.
4. **3 stops (eye path):** write `eye_path: [hook, secondary, finisher]` before designing; each stop in a different vertical third of the canvas; 2 stops in one zone = no path.
5. **Start top-left, finish bottom-right:** CTA/@handle in the bottom-right 270×340 px zone of 1080×1350; top-right CTA = error. In stories/Reels (1080×1920) the right 15% holds Instagram's icons — the finisher goes bottom-left. Exception: a left text column with the product on the right half (`static-ad-formats` 6) ends with the CTA at the bottom of that column.
6. **≥ 3 of 6 channels differ between H1 and H3, ≥ 2 between adjacent levels:** size, weight, structure (serif ↔ sans), form (CAPS ↔ lower case, roman ↔ italic), direction (90° / slanted line — 1 element only), colour. A single channel = timid. Adjacent levels ≥ 1.25× (40 vs 46 px = error, 46 vs 17 = intent) or a different weight/colour role.
7. **≤ 2 font families:** 1 display + 1 working; weights by `weight` — H1 ExtraBold/Black, H2 Regular/Medium, H3 Bold + CAPS.
7a. **Pairing — concord / conflict / contrast.** Concord = one family or superfamily (safe). Conflict = similar but different (2 sans, 2 oldstyle, 2 slabs) — always wrong. Contrast = 2 different categories — the goal. Installed families (`design_text_layer` `font`):

| Category | Families | Notes |
|---|---|---|
| sans | Inter, Manrope, Rubik, Nunito (rounded) | Inter + Manrope = conflict |
| sans, condensed | Oswald, Bebas Neue | display only; Bebas Neue: Latin only, no Cyrillic, no ʻ |
| modern serif | Playfair Display | display, premium |
| slab serif | Roboto Slab | display, tech |
| oldstyle serif | EB Garamond | editorial, calm |
| script | Lobster | ≤ 3 words, display only |

   H1 and body from different categories. A brand font file from the brand kit (`font`: its .ttf path) replaces the display or the working family. Arial / Helvetica / Times are not installed — and would be an unconsidered default anyway. If a pairing "looks wrong" — find the similarity and change one category.
8. **White space ≥ 30% of the canvas:** around every text block at least its own height (H1 → ≥ 1× H1); margins 72 / 72 / 96 / 72, `max_width` ≤ 936; text does not touch the hero object.
9. **Text amount:** post ≤ 40 words, H1 ≤ 3 lines (ideally 1–2), body ≤ 3 lines × **30–45 characters** (`max_chars` 42; if it overflows, lower `max_width`, not the size), an H1 line ≤ 18 characters; > 40 words = a carousel (cover 1+2, inner 2+3, last 3 + CTA).
10. **Leading follows line length:** H1 1.0–1.2 (0.95 only for ≤ 2-line CAPS so ascenders and descenders don't collide); body ≤ 30 characters → 1.20–1.25, 40+ → 1.35–1.45 (long line + 1.2 or short + 1.5 = error); H3/CTA 1.3; Uzbek with apostrophes +0.05; a large x-height or bold sans → more. The text layer sets these by level.
10a. **Tracking in px:** CAPS +5…+12% (32 px → +2…+4, 44 → +2…+5, 96 → +5…+11); lower-case body 0; negative only ≥ 80 px: −2…−4%. "If another letter fits in between — too wide". Kerning is automatic in the text layer (it keeps it even with tracking); still look at "TA / AV / Yo".
11. **Contrast ≥ 4.5:1 (WCAG), ≥ 3:1 from 48 px:** over a picture a gradient `strength` 0.45–0.60 from the text side (phones are read in daylight), or a panel (`box`) at `opacity` 0.85–0.95. The text layer measures it per block — fix every contrast warning.
12. **Numbers, punctuation, apostrophes:** prices and columns → `tabular: true` (tabular lining figures); body → proportional; next to CAPS lining only; currency 0.6× the number size. The text layer fixes automatically: **oʻ gʻ** (U+02BB; where the font lacks it — Manrope, Rubik, Roboto Slab, Bebas Neue — it uses ‘ U+2018 and warns), ’ inside words (maʼno → ma’no, Instagram’da), “ ” quotes (« » in Cyrillic), ranges with an en dash (10–12, 2025–2026; phone numbers keep hyphens), " - " → em dash —, ... → …, thousands kept together (1 200 000). After a word ending in o/g type ’ yourself (blog’da), or it becomes gʻ. A cropped letter = zero; nothing leaves the safe zone.

## Reference analysis
For every reference write: chain [where hook, intrigue, message are] · colour path [accent position, %] · eye_path [3 stops in different thirds, ends bottom-right?] · pointing [where the hero looks] · groups [odd/even] · channels [H1 vs H3 differences, adjacent ≥ 1.25×?] · type [families, pairing type, H1/H2 ratio] · measures [body px, anything < 30 px, scale ratio, characters per line, leading, tracking %, ’ “ ” ʻ, tabular figures?].

## Into the prompt
Only background and hero, no text (exception: ≤ 3 decorative English words — `text-layer`).
- Hook: "hero subject in upper 60%, empty lower third for text" · colour path: "muted background, one object in vivid {accent}" · pointing: "gaze/edge pointing toward the {text side}", 30–60°.
- Odd group: "three products, middle one 1.5x larger" · white space: "generous negative space, nothing touching edges" · zones: "image top, flat solid bottom third" (≤ 3 zones) · centre: "subject centered, empty lower-right corner".

## In the text layer (`design_text_layer`)
`texts[]` order = the hierarchy; `pos: below` chains blocks.
- `scale: {"base": 44, "ratio": 1.25}`; H1 `level: h1` (107) or `display` (134), font `ExtraBold/Black`, `color: accent` on the hook word's block, lower case `line_height` 1.05 + `tracking` −3; CAPS `line_height` 1.0, `tracking` +6…+10; `max_width` 936.
- Pre-head (optional, above H1): `level: pre`, Regular, white at 70% (`#FFFFFFB3`).
- H2/body: `level: h2` or `body` (44), Regular/Medium, `line_height` 1.25 (≤ 30 characters) / 1.4 (40+), `tracking` 0, `max_chars` 42, `gap` 24.
- H3/CTA/@handle: `level: h3` (35), Bold, accent colour, `uppercase: true`, `tracking` 3, `pos: bottom-right` (stories: `bottom-left`), `gap` 48.
- Overlay: `{"type": "gradient", "side": "bottom", "strength": 0.5}` or a `box` behind a block; logo `height` 48 (≤ 4% of the canvas height), `pos` top-left.
- Pairings: tech — Roboto Slab Bold + Inter; premium — Playfair Display Black + Inter; friendly — Lobster (≤ 3 words) + Nunito; loud ad — Oswald / Bebas Neue CAPS + Inter (2 sans only with CAPS + ≥ 2.5× + a colour channel); editorial — EB Garamond + Inter. Uzbek headline with oʻ gʻ in a loud ad — Oswald (Bebas Neue lacks ʻ).
- Check the report and the picture: 3 block centres in different thirds, accent on 2 elements, ≥ 30% white space, body ≥ 42 / smallest ≥ 30 px, lines ≤ 42 characters, ʻ visible, en dash in ranges, no cropped letters.

## Quick error list
- Hook and message in one element (price + date inside the headline) (2) · accent in 3+ places or nowhere (3) · CTA top-right (5).
- H1 and H3 differ only by size (6) · a 3rd font or H1 = 1.3× H2 (1, 7).
- < 30% white space, text touching the picture (8) · 5+ body lines / 40+ words (9) · gradient 0.3 (11).
- Straight quotes, a hyphen in 2025-2026, proportional price column (12) — the layer fixes these unless the text is typed oddly; check.
- Labels 24–28 px (9–10 pt on a phone); sizes 40/44/48/52 without a scale; 44 px body with 50+ characters per line (1, 1a, 9).
- CAPS with tracking 0 or lower-case body with +3 (10a).
- 2 sans / 2 serifs — conflict; decorative font on > 3 words; CAPS body text (7a).
- Adjacent 40 vs 46 px; bold + italic + colour + underline noise (6).

## Sources
Lupton "Thinking with Type", Bringhurst — levels, leading, 2 families. Satori Graphics, visual hierarchy. Robin Williams "The Non-Designer's Design Book" — pairing, 6 categories, 6 channels, ≥ 1.25×. Butterick "Practical Typography" + Google Fonts Knowledge — pt → px, the 30 px floor, the scale, 30–45 characters, leading ↔ line length, tracking %, kern/tnum, ’ “ ” ʻ.
