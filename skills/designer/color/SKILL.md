---
name: color
description: "Colour decisions: 4 answers before a palette, 60-30-10, the brand colour as accent, 1 hue + black + white, hue / saturation / brightness by goal and audience, contrast pairs, tone matching, harmony angles, colourful products, the feed context — a palette algorithm from a reference + the brand kit, prompt phrases and exact HEX in the text layer."
version: 1.0.0
author: Marketolog
metadata:
  hermes:
    tags: [Design, Color, Palette, Brand, Contrast, Instagram]
    related_skills: [composition, typography, image-prompt, design-review]
---

# Colour (Albers + Flux Academy "How To Select Colors" + brand practice — distilled)

## Rules
1. **4 answers before any colour:** constraint (the brand kit, the format) · existing material (product photo, reference) · what the viewer should do · what they should feel. No palette before these are written.
2. **60-30-10:** 60% dominant = background · 30% secondary = panels / text · ≤ 10% accent = only the hook word and the CTA / price (`typography` 3). One accent colour, in those 2 places at most; not in body text.
3. **The brand colour is the accent or the 30%, not the 60%.** A whole background in the brand colour = a billboard; even a brand with 5 colours puts 1 of them in a post.
4. **Start from 1 hue + black + white.** Every extra hue = a chance of error. ≥ 3 hues in a mobile Instagram frame = noise (`design_check` counts them).
5. **Hue** = "the colour a 2-year-old would name" + local associations (football clubs, politics) + the goal: sale / urgency → warm (H 0–40°); trust / technology → cool (H 200–260°); premium → black / cream + gold.
6. **Saturation and brightness decide the audience, not the hue:** young / energy → S 80–100, B 85–100; mature / calm → background S 5–12, B 80–85.
7. **Contrast pair:** background and text differ by ≥ 50 points of B (dark background + light text or the reverse). "Medium + medium" is unreadable on a phone.
8. **Text is black / white / off-black.** Off-black = the background's H, S 10–20, B 15–25. Coloured text with S > 60 is forbidden; colour only on 1 headline word or a label.
9. **Tone matching:** all palette colours in one zone — S spread ≤ 25, B spread ≤ 20 points. The accent is the most saturated colour but inside the zone (S +20–30, B +10 over the dominant); pure RGB (#FF0000) never enters a muted palette.
10. **Harmony angles:** monochrome = 1 H (S/B change); analogous = H ±30°; complementary = +180°; split = +150° / +210°. Square / tetrad — not used.
11. **A colourful product (≥ 3 hues) → background and panels only white / black / grey + 1 accent.** The product and skin colour must not shift — prompt "accurate product color #HEX", then check the result.
12. **Feed context:** look at the client's last 6 posts (`instagram_posts` or the `design_log` note); if the dominant H is within ±15° of the neighbouring post — change S/B or the scheme.

## Palette algorithm
1. The 4 answers (rule 1) → mood and audience are clear.
2. Take 3 HEX from the reference: dominant, secondary, accent (`design_check` on the reference gives the palette with HSB). Write each one's S/B zone.
3. Replace **one** colour with the brand's — usually the accent (brand accent); the alternative is the brand primary as the 30%. Replace all three and the reference's mood is gone.
4. If the brand colour falls outside the zone — keep the brand H, copy S/B from the reference zone (the HEX changes, the hue stays). The exact brand HEX goes only on the logo and panels.
5. Text: dominant H at B 15–25 (off-black) or #FFFFFF — check the B difference ≥ 50.
6. Accent: from the dominant H by the scheme (rule 10), S/B inside the zone, ≤ 10% of the area.
7. Check: readable · CTA visible in 1 second · accent in ≤ 2 places (hook word + CTA) · S spread ≤ 25, B ≤ 20 · matches the brand kit · matches the 4 answers.

## Reference analysis
hue + scheme: [dominant H°, scheme: mono / analogous / complementary / split; 2nd colour H°] · S/B zone: [S min–max, B min–max; spread ≤ 25 / ≤ 20?] · neutral share: [white/black/grey %; 1 hue + B/W?] · accent: [H°, area %, place: CTA / price / label; used in text?] · text: [black / white / off-black HEX; coloured text?] · product ↔ background: [colourful product on a calm background?] · feed: [clash of dominant H with the last 6 posts?]

## Into the prompt
Image models read HEX only approximately — in the prompt give the mood + the zone + approximate HEX; the exact colour goes in the text layer.
- Palette: "color palette: deep navy background (#0B1D3A), warm cream subject (#F3EDE4), single coral accent (#FF6B4A); no neon, no rainbow".
- Zone: "very low saturation sage background, calm mood" / "all colors equally muted, matching saturation and brightness, no pure RGB primaries".
- Scheme: "analogous palette within 30 degrees, yellow-green to green" / "split-complementary: blue (#2066D9) with warm yellow (#E8B22A)".
- Strict: "strict palette: single red accent with black and white only, no other hues".
- Product: "colorful product on a neutral white studio background, no competing background colors, accurate product color #HEX".
- Text: "no text, no colored text" — text never goes to the model.
- Accent: "accent color under 10% of the frame".

## In the text layer (exact HEX)
Text, panels, CTA, price, labels get exact HEX.
- Text: #111111 or #FFFFFF; off-black = hsb(H_background, 15, 20) → e.g. H120: #2B332B.
- Panel: the brand kit's secondary HEX, or the background H with S +10, B −10.
- CTA / accent: the brand kit's accent HEX; zone check: hsb(120, 5, 83) = #C9D4C9 background → button hsb(120, 35, 90) = #95E695.
- A product colour is never corrected in code — regenerate.

## Quick error list
- Brand blue + yellow + orange in one post in equal shares (3, 4).
- A saturated coloured headline (8).
- #FF0000 next to muted beige (9).
- Colourful product + coloured panel + coloured background (11).
- Background and text with the same B — no contrast (7).
- The accent in 3 places: CTA, headline, border (2).
- "Green = eco" at S100 for a mature audience (6).
- The whole background in the brand colour (3).
- All 3 reference HEX replaced by brand colours (algorithm 3).

## Sources
Josef Albers "Interaction of Color" — contrast, colour interaction. Flux Academy "How To Select Colors: Step By Step" — HSB, tone matching, 60-30-10, examples (Fender: black/white + 1 red; sweetgreen: analogous 60/30/10, S ≤ 40; Byoma: 4+ hues as the anti-example).
