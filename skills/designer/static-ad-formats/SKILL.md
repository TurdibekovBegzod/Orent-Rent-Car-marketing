---
name: static-ad-formats
description: "Scroll-stopping static ad and post formats: a library of 14 formats (SKU colour columns, mascot, testimonial, FAQ, headliner, headline + bullets, collage, IG-organic story, breakup letter, us vs them, before-after, native UI, money math, offer), headline rules, how to choose a format, what goes to the image model and what to the text layer."
version: 1.0.0
author: Marketolog
metadata:
  hermes:
    tags: [Design, Static Ads, Meta Ads, Instagram, Hook, Creative, Format]
    related_skills: [design-idea, composition, typography, image-prompt, text-layer]
---

# Static ad formats (distilled from Dara Cottrell)

Static = one benefit, fast and clean (middle and bottom of the funnel). The hook is the picture or the colour; the text comes second. Background and object — the image model (`image_generate`); text, panels, UI mock-ups — `design_text_layer`. The `composition` rules work inside these formats. The words themselves come from the copywriter (upstream text in the task); you shorten and place them, you don't invent the offer.

## Rules
1. **Colour is the first hook.** In a paid ad the background is 1–3 saturated colour blocks; at 300 px colour and product read first. A white background only for IG-organic / native UI (organic minimal posts follow `composition` 14).
2. **The picture stops the scroll.** Remove the picture — if the ad dies, the picture is right. A familiar product ≥ 30% of the area, not cropped; a mascot ≥ 40% of the width. Stock "person holding their head" is forbidden.
3. **1 ad = 1 benefit = 1 headline ≤ 8 words.** A second benefit only in a bullet.
4. **The reason is in the brief.** One reason from "why do they buy" is written down; without it, no design starts.
5. **≥ 1 phrase in the customers' own words** (from reviews, comments, the `audience_insights` note). Ad words ("premium", "innovative") = 0.
6. **Reading chain of 4 steps.** Picture → headline in the top 25% "who it is for" → subtitle "the result" → CTA in the bottom 15%. Size step ≥ 1.5×.
7. **Exactly 1 social proof, in the top 20%.** A comment frame (white card, avatar from the audience's demographic, name, 1–2 sentences, ❤) or "★ 4.8/5 · 2000+ sharh". Only real reviews — never invent one; none given — leave this format out.
8. **Price with an anchor.** The habit's cost > the product's price, both in the frame; the anchor number in the headline.
9. **3 bullets × ≤ 3 words, facts.** 4+ bullets are not read.
10. **Don't use the niche's usual format** — find the competitors' format (the `competitor` note, the task, the reference) and pick another.
11. **In a native format, no design is the design.** Brand colour + 1 font + product PNG (~20°); no logo, button or discount. IG-organic: a phone photo, the hand = the target customer's hand, 4–6 separate white panels.
12. **3+ variants, 1 variable, measured by CPA.** v2 = the same format with 1 element changed. The winner is the lowest CPA.

## Format library
| # | Format | Structure | When | Image model / text layer |
|---|---|---|---|---|
| 1 | **SKU colour columns** | 3 colour-block columns: name on top, 3 note panels in the middle, the product in a hand at the bottom; bottom 15% black panel: offer, CTA, logo | many variants, scents/flavours | 3 photos / columns, notes, panel |
| 2 | **Mascot** | block background; headline top-left in 2 lines; a funny 3D mascot on the right 45%; a burst panel + 3 "No…" on the left; CTA button | a heavy topic (health, money) | mascot / text, button |
| 3 | **Testimonial frame** | product + props fill the frame; top 20% a comment card or 1 quote ≤ 15 words at 52 px + ★; bottom 12% CTA | the decision moment; scales best | product, avatar separately / card, ★ |
| 4 | **FAQ** | brand background; 1 question "Is this safe for ___?" + 1 word "Yes."; 1 product | one clear objection | product / question-answer |
| 5 | **Headliner** | top 30%: headline in 2 lines ≥ 10% of the height + a subtitle panel; product on a pedestal, 2–4 hands, flying pieces; round CTA bottom-right | repeat purchase | pedestal, hands / headline, CTA |
| 6 | **Headline + 3 bullets + ★** | question 64 px on top; 3 bullets 36 px on the left; product on the right 50%; ★ 30 px; CTA bottom-left | the base; when the niche doesn't use it | product on the right half / text |
| 7 | **Collage 2×2** | product / dark block with a question / 3 white panels + website / a person photo; 1 colour family, 3–4 shades. Variant: 4 products | universal | 2 photos / grid, blocks |
| 8 | **IG-organic story** | 9:16 phone photo, the product in a hand; bottom 45%: 5 white panels: bought → result → feeling → aha → soft CTA; no logo | soft sell, whitelisting | snapshot, the hand's gender / 5 panels |
| 9 | **Breakup letter** | brand background; "Dear ___," + 3–4 paragraphs + P.S. ≤ 90 words; 1 font 56/36, margin 72, width 60%; product PNG bottom-right at 20°, 35% wide; no logo/CTA | quitting an old habit | flat background / text, PNG |
| 10 | **Us vs them** | 50/50: "You" + product / "The other guy" + competitor; or a ✗/✓ list | a measurable difference | 2 products / labels, ✗/✓ |
| 11 | **Before-after** | 2 pictures ✗/✓ with the same composition; 1 headline + CTA below | the result is visible | 2 photos / ✗/✓ |
| 12 | **Native UI** | an offer inside iMessage / Notes / AirDrop; white background, system font | retargeting | no prompt / all in the text layer (panels, rounded boxes, Inter) |
| 13 | **Money math** | anchor number 120 px; N habit items in a row, the last one is the product | price objection | flat lay / number, 2 prices |
| 14 | **Offer panel** | "30% OFF" circle + "As seen in" logos + product | promotions only | product / circle, logos |

## Headline rules
- 3–8 words, 1 thought, a question or a claim; a number goes first; say who it is for; a full stop is fine ("Think small.").
- **1+1=3**: the picture doesn't repeat the headline — picture A + headline B = a new meaning C. "Robot" in the headline and a robot in the picture — redo it.
- **Each works alone**: cover the headline — is picture + logo clear? Cover the picture — is the headline clear? Both "no" = no idea, back to `design-idea`.
- **Max 4 element groups**: the headline · the picture · one supporting group (a subtitle, OR 3 bullets, OR 1 social proof) · the CTA/logo; a 5th group is deleted — every extra group weakens the rest. Format 6's bullets and ★ sit in one column and count as the one supporting group.
- **The gap**: a question in the headline, the answer in the subtitle, the caption or the 2nd frame; the reader completes the thought.
- Adjectives ("very", "the most", "amazing") = 0, fact/number ≥ 1; wordplay only when it is 10/10 — in doubt, say it straight.
- The product/category name ("AI", the brand) ≤ 1 in the headline; the problem frame first, the product ≤ 25% of the area (except native / IG-organic).
- **3-second test**: 3 of 5 people say it back in 1 sentence within 3 seconds — passed; 1 second — shallow; 5+ — lost.
- Price anchor: the habit's cost ("$500/year on cartridges") > the product ("$84 once"), both in the frame.
- Customers' words: ≥ 1 phrase verbatim from reviews; a quote ≤ 15 words.
- Social proof exactly 1: stars + review count, or a comment frame.
- Numbers: 3 notes / 3 bullets / 1 anchor — no counting past 3.
- CTA ≤ 3 words; optional in a letter / native UI — the PNG itself is the CTA.
- Long text ≤ 90 words, 5 paragraphs; if it doesn't fit — delete a line, don't shrink the size.

## Choosing a format
1. Brief: product, funnel stage, 1 reason (rule 4), audience (whose hand / face).
2. 5 competitors' ads in the niche (the `competitor` note, the copywriter's competitor-ad analysis, the task) → write down their dominant format. Nothing known — say so and pick by "When".
3. Don't use that one; pick 3 other formats by the "When" column.
4. One skeleton per format → 3 variants; 300 px test (`design_check`): colour + product visible, headline readable.
5. v2/v3 = the same format, 1 variable (text / SKU / review). Judged by CPA.

## Into the prompt
Grid, px and text stay in the text layer. End every prompt with `no text, no logo, no watermark`:
1. `product held in a hand, flat solid {color} background, product in lower half, empty upper half` ×3
2. `cute 3D cartoon {product} character, big eyes, arms and legs, bold flat {color} background, centered right, empty left half`
3. `product on checkered cloth with fresh {flavor} props, warm window light, empty top third` + `friendly woman in her 40s, natural portrait`
4. `single product in lower third, flat {brand color} background, empty upper half`
5. `{product} on a round pedestal, four hands reaching in from the edges, flying {pieces}, warm {color} gradient, empty top third`
6. `{product} on the right half, {brand color} seamless background, left half empty`
7. `product on pale {brand color} background` + `tired {person} at laptop, hand on forehead`
8. `iPhone snapshot, a woman's hand holding {product}, kitchen counter, slightly imperfect framing, 9:16`
9. `flat solid {brand color} background, 4:5, empty, soft studio light` (or no image: `design_text_layer` with `background`)
10. `two product shots side by side, same angle and lighting, left {our product}, right generic competitor`
11. `same person, same room, {without: tense}` / `{with: calm}` — 2 generations
12. no prompt — panels and text in `design_text_layer`
13. `{N} coffee cups in a row, last one replaced by {product}, flat lay`
14. `single product centered, {brand color} background, empty corners`

## Quick error list
- White background, product < 30% — no colour hook (1, 2).
- Remove the picture and the ad still "works" — the hook is in the text (2).
- 2 benefits in one headline or 9+ words (3).
- Design started without the reason in the brief (4).
- The niche's usual format — lost in the feed (10).
- The review at the bottom / tiny, no avatar; 2+ social proofs; an invented review (7).
- Price without an anchor; 4+ bullets or 4+ words per bullet (8, 9).
- Logo + CTA in native / IG-organic; the hand doesn't match the audience; native UI drawn by the image model (11).
- Both the format and the text changed in a variation (12).
- Headline and picture say the same thing — 1+1=2, no hook.
- 5+ groups: headline + subtitle + 3 bullets + a separate ★ badge + CTA + logo + offer — none is read (max 4 groups).
- Answer and question both in the headline; "the most / very / No. 1" adjectives, a context-free number ("98.84%").

## Sources
Dara Cottrell, "500 static ads" and "Static Ads Ultimate Guide" (formats, colour/picture/review, text, anchor, variation, CPA); Sullivan / Barry / Heath (headline ↔ picture pairing, 3-second test).
