---
name: instagram-formats
description: "Instagram sizes and safe zones (feed 4:5, square, story/Reels cover 9:16, Meta ads), the profile-grid crop, 12 carousel rules (hook, 1 idea per slide, one template, seamless backgrounds, bookend, 1 CTA) and the carousel production steps with image_generate, design_carousel_slice and design_text_layer."
version: 1.0.0
author: Marketolog
metadata:
  hermes:
    tags: [Design, Instagram, Carousel, Story, Reels Cover, Safe Zone, Format]
    related_skills: [typography, composition, text-layer, design-review]
---

# Instagram formats (2026)

## Sizes
| Format | Size | Ratio | `design_text_layer` canvas | Note |
|---|---|---|---|---|
| Feed post (main) | 1080×1350 | 4:5 | `post` | takes the most screen; the profile grid crops it to the centre (3:4 in the new grid, 1:1 in the old) → keep the focus in the central 60% |
| Square | 1080×1080 | 1:1 | `square` | no crop risk, less space |
| Carousel | 1080×1350 × 2–10 | 4:5 | `post` per slide | slide 1 = hook; one template on every slide; 9 = summary, 10 = CTA; use all 10 when there is enough content |
| Story / Reels cover | 1080×1920 | 9:16 | `story` | top 250 px and bottom 340 px are covered by the UI; text only in y 250–1580 |
| Reels cover in the feed | 1080×1920 → 4:5 centre | — | `story` | the feed shows the 4:5 centre of a Reels cover — the title goes there |
| Ad (Meta) | 1080×1080 / 1080×1350 / 1080×1920 | — | `square` / `post` / `story` | text ≤ 20% of the area is recommended (not required, but delivery is cheaper) |

## Safe zones
- Feed 4:5: text ≥ 72 px from the sides (margins 72 / 72 / 96 / 72); for the grid crop the focus and headline stay in the centre.
- Story: top 250 px and bottom 340 px empty (the layer keeps text out automatically); the right 15% holds reply/like icons. A "swipe up" CTA not in the bottom 20%.
- Carousel: hero text ≤ 50% of the area, 20–30% empty; on slide 1 the picture is cut at the right edge (a "more →" cue).
- `design_check` shows the grid crop and the story zones — look before delivering.

## Carousel rules
1. **Hook = result / objection / time + a number.** A promise ("7 usul…"); ≤ 8 words, 1 size. Write 10 variants, pick 1. A question hook — rewrite it into a promise (a question works only in a static ad that names the audience's pain).
2. **1 slide = 1 idea.** ≤ 25 words per slide (hero ≤ 8, CTA ≤ 15); 2 paragraphs = error. Heavy slides only after slide 5. The hook and slide 2 don't repeat the same sentence.
3. **2 sizes per inner slide + one fixed small label; ≤ 4 sizes across the carousel; 1–2 families.** Hero ≥ 2× body. Weight difference ≥ 2 steps (Regular → Bold). Build the template from the slide with the LONGEST text.
4. **One alignment, one position.** Everything left-aligned. Icon, number, signature, arrow — the same coordinates on every slide (±0 px, the same `x`/`y`). A speech-bubble tail always on the same side.
5. **Breathing room.** Leading ≥ 1.2; the hero word/object doesn't touch the edge. Don't enlarge "because it reads big on a phone".
6. **One visual language.** 1 palette (≤ 3 colours), 1 picture style (all photo OR all flat). No new texture/colour on slides 8–9. Stock look — reject.
7. **Seams match to the HEX.** When the background runs from slide to slide, the colour at the border is exactly the same → generate the wide background once and cut it (`design_carousel_slice`). A line/wave running across slides is a strong connector.
8. **One "more" cue, in one place.** A thin chevron bottom-right; on the last slide it points to the comments.
9. **Bookend.** Slide 9 = a summary list (3–5 points, answering the hook). If it doesn't answer the hook — rewrite slide 9.
10. **1 CTA.** Slide 10 = 1 action (comment OR share). A sales/PDF CTA only after 5+ useful posts. The CTA slide uses the same template and is the most beautiful one.
11. **Template words never reach the text** ("home stretch", "summary slide" etc.). Portraits only of the client's people, all faces in one quality.
12. **Clean text.** Apostrophe ’ (not a prime), quotes “ ”, spelling checked, contrast ≥ 4.5:1 (no white text on a light background) — the layer fixes the marks and measures the contrast.

## Carousel production
1. Text: the slide texts come from the copywriter / the content plan (the task); if you write the hook — 10 variants → 1; count words per slide (> 25 → shorten); 9 = the hook's answer, 10 = 1 CTA.
2. Template: from the longest slide decide `level`s, positions and the arrow coordinates; apply the same `design_text_layer` settings to every slide (2 sizes, 1 family, left, the same arrow `x`/`y`).
3. Background: `image_generate` with `aspect_ratio: landscape` (1536×1024) as one piece for 2 slides (3+ slides: a calm horizontal background — gradient, horizon, texture — because the crop is strong); `no text`, nothing important at the seams. Repeat one style string word for word in every prompt of the series. Or flat colours with no image (`background`).
4. Cut: `design_carousel_slice` (`slides` = how many share the background) → 1080×1350 pieces whose seams match exactly.
5. Text layer: `design_text_layer` per slide with the template.
6. Check: look at every slide — word count, number of sizes, arrow position, apostrophes, contrast, safe zone, one visual language; `design_check` on the cover and one inner slide.

## Into the prompt (carousel background)
Only the BACKGROUND and the HERO object go to the model; text / sizes / arrows / numbers / signatures — the text layer.
- Hook slide: "single bold object related to [topic], cut off at the right edge, flat background, no text".
- Text slide: "subject on the right 40%, left 60% clean solid background for text".
- Breathing room: "generous negative space, subject at most 50% of the frame, calm uncluttered composition".
- Series: "same palette: #hex, #hex, #hex; same lighting; [flat vector / cinematic photo] style" — identical in all prompts.
- Wide background: "seamless extra-wide background, continuous horizontal gradient from #hex to #hex, no objects at the seam".
- Portrait (CTA): "bust portrait, 50 mm lens look, no wide-angle distortion, soft studio light" — the face is the client's real person (a reference photo), not generated.

## Generation ratio
`image_generate` `aspect_ratio`: feed post → `portrait` (2:3; the layer crops it to 4:5 — keep the subject and its head inside the central 80% of the height), story / Reels cover → `portrait` (cropped at the sides to 9:16), square → `square`, wide carousel background → `landscape` + slicing.

## Quick error list
- The hook is a question/description, no promise (1).
- 2 paragraphs / > 25 words on a slide (2).
- 3 sizes, 2 families on an inner slide; sizes change from slide to slide (3).
- Left ↔ right alignment jumps; the arrow moves (4, 8).
- The hero touches the edge, no breathing room (5).
- A new texture on slides 8–9; the CTA slide from another world (6, 10).
- A visible line at a background seam (7).
- 3 CTAs; the words "home stretch" left in (10, 11).
- Prime ', typos, white text on light yellow (12).

## How a mentor fixes it (Chris Do critiques)
- A line at the background seam → one wide background, the seam colour identical.
- Hook "Why you find writing painful" → "Writing doesn't have to be painful"; 10 variants.
- Every slide designed separately, size/alignment changing → a template from the longest text, left only, 1 font.
- A crowded frame: phone + texture + giant letters, 2 paragraphs → shrink, 1 idea per slide.
- Yellow plaster on slides 8–9, a CTA in another style → one palette, the CTA in the same template.
- Slide 9 doesn't answer the hook, 3 CTAs + a PDF ad → bookend, 1 CTA, value first.

## Sources
The Futur, Chris Do — Carousel Clinic (13 cases).
