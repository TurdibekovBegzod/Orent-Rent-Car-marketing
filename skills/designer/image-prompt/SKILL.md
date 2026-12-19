---
name: image-prompt
description: "The main skill for image-model prompts: why prompts fail, the 7-part skeleton, the brand DNA modifier, remixing a reference into our version, edit prompts (change + keep), word order and realism, the consistency chain for series, model vocabulary, the negative list, draft → final, the design log."
version: 1.0.0
author: Marketolog
metadata:
  hermes:
    tags: [Design, AI Image, Prompt, GPT Image, Nano Banana, Brand, Reference, Edit]
    related_skills: [image-models, composition, color, text-layer, design-review]
---

# Image prompts (the main skill)

The difference between a plain sentence ("a nice post") and a professional result is this file. Templates: `references/templates.md`; terms: `references/glossary.md`; verbatim examples: `references/examples.md`. Prompts are always written in English.

## Why a prompt fails (5 reasons)
1. The reference was described in words, not attached → **pass it in `reference_image_urls`**.
2. "What" is said, "how" is not (light, camera, material, mood).
3. 3 contradicting wishes (minimal + rich detail + 5 texts).
4. Not speaking the model's language (`image-models`).
5. No brand DNA — colours and type are random; the brand kit first, then the prompt.

## Prompt skeleton — 7 parts, in this order
```
[0 BRAND DNA]   the 50-75 word modifier (below) — the start of every prompt
[1 SUBJECT]     who/what, pose, expression, clothing, product with its exact colour
[2 COMPOSITION] framing (close-up / medium / wide), placement (centered, left third),
                negative space for text (where), eye level
[3 ENVIRONMENT] background, props, depth (shallow / deep), clean or contextual
[4 LIGHT]       source + direction + effect ("soft window light from left creating rim light",
                golden hour, studio softbox, hard noon sun), shadows — not an adjective
[5 STYLE]       photo / editorial / 3D render / flat illustration / collage; camera + lens
                (85mm portrait, 35mm street, macro + "sharp detail", wide-angle architecture)
[6 COLOR]       palette of 3 HEX + which one is the accent; "accurate product color"
[7 CONSTRAINTS] no text (or: exact text "..." only), no watermark, no extra hands,
                no clutter, keep face natural, do not change product shape; the frame
```
Length 60–140 words (+ the modifier); 200+ words — the model loses what matters.

## Brand DNA modifier (prepended to every prompt)
A 50–75-word English paragraph in front of **every** image prompt. It is not invented each time: copy it from the brand kit ("Prompt modifier" — in your SOUL for the default client, the `brand_kit` note for others). If it is empty — build it from the brand kit, mark it 🟡 in your summary and save it into the `brand_kit` note.

Contents (1 paragraph, in this order): brand name + 1 sentence what it is · 3 HEX (the accent for CTA/highlights only) · type character (not a font name: `bold geometric sans-serif headlines`) · light mode (`soft diffused daylight, warm highlights, cool shadows`) · 3 mood words · 1 thing to avoid.

Template: `[BRAND] is a [1-line description]. Visual system: primary {HEX1}, secondary {HEX2}, accent {HEX3} for highlights only; {FONT CHARACTER}. Photography: {LIGHT MODE}, {CAMERA FEEL}, {ENVIRONMENT FEEL}. Mood: {M1}, {M2}, {M3}. Avoid: {FORBIDDEN}.`

## From a reference to our version (the "remix" formula)
Reference analysis (`composition`, the reference card in `design-idea`) → each line **keep / replace**:
- layout, focus type, hook mechanism, light character → **keep**
- the person (face, gaze — toward the camera), clothes, setting, props → **from the brand** (the brand kit's photography direction), never copied from the reference [lesson from the client, 2026-10-10]
- the object (their person/product → ours), the accent colour, the text → **replace**

Start (whenever a reference is attached): `Use the attached images as brand reference. Match the exact product colors, typography style, and brand tone precisely. Recreate the composition and mood of the reference image, but replace the subject with ...` — list the changes. End: `Keep everything else consistent with the reference.` The product: 1–3 real photos (PNG/JPG).

## Edit prompts: the "change + keep" formula
Editing an existing image (background, clothes, light, retouch, removal): every prompt = **1 change + ≥ 2 "maintain / preserve" clauses** (face and expression, proportions and pose, shadows, product colour and shape, perspective).
- Background: `Replace the background with [X], maintain natural lighting on subject, preserve original shadows, clean edges`
- **Removal → say what fills the place**: `Remove [X], seamlessly fill with [sky / wall], maintain lighting and perspective` — without it the place looks strange.
- Strength words: effects are **"subtle"**; "dramatic" — on 1 element only. Skin: `realistic pores and character lines`; UGC: `candid, genuine, not posed`. All variants — `references/templates.md` 7–15.

## Word order and realism
- **First = dominant.** Subject + camera angle first; style / light / genre in the middle; grading and camera/film at the end. To strengthen a term, move it to the front.
- **The realism formula (all three together):** 1 angle (`low angle`, `close-up`) + 1 grade (`muted tones`, `warm tones`) + 1 camera/film (`35mm`, `shot on an iPhone`, `Kodak Portra 160`). One missing — the "AI look" stays.
- **Light in 2–3 terms:** source + direction + effect — `soft window light from the left, shadows on face, rim light on hair`. One word (`nice lighting`) is a reject.
- **≤ 7 terms:** 1 angle · 1 lens/film · 1–2 light · 1 grade · 1 genre/mood · max 1 booster (`cinematic` **or** `dramatic`, not both).
- **A person always gets an expression** (`happy`, `tired`, `confident`) — otherwise a neutral "mannequin". Clothes: the big item first; the product's colour before the product's name.
- 53 terms, contradicting pairs, 5 ready combinations — `references/glossary.md`.

## The consistency chain (series, character, brand pack)
- **Chain:** generate → the **last result** becomes the reference → exactly **1 variable** changes (setting / text / audience) + `keep all other elements identical, including colors, layout, and typography style`. In a series attach the last approved result, not the first original — otherwise it drifts.
- **Point at the reference:** when an image is attached, the prompt must contain `from the attached reference image` / `the same character from the reference image` / `matching the attached color palette exactly` — without it the reference is ignored.
- **Brand pack = up to 6 references:** logo · 2 product angles · a palette card · a type sample · a moodboard. Name each role: `Brand logo clearly visible on the label... matching the attached color palette exactly... label design matches the reference images precisely`.
- **Character:** 1 portrait (age, hair, clothes, expression) → the result becomes the reference → `The same character from the reference image at ...` — one face, 4+ scenes. **Flat packaging → 3D:** the dieline as reference + `all the text and branding from the reference must be accurately reproduced on the 3D box`.

## Model vocabulary
- **GPT Image (default)**: full natural sentences, the 7-part order; edits: `change only the background` + `keep the person identical`; text: `exact text: "SALE 50%" in bold sans-serif, centered` (Latin, short).
- **Nano Banana (Pro / 2)**: natural sentences, Subject + Action + Environment + Art style + Lighting + Details; edit `change only the background` + `Keep the person identical`; product `macro lens, sharp detail on [label]`; a font by name (`Poppins Bold`).
- **Ideogram**: `typography poster, text "...", font style: bold geometric sans`. **FLUX Kontext**: short sentences; `Transfer the style of image 1 to the scene of image 2`. **Seedream**: `Make the bottle 20% larger, keep label legible`.
- **Recraft vector**: `flat vector, 3 colors, no gradients` + its colour list. **Photoreal people**: `candid iPhone photo, slightly imperfect framing, natural skin texture`.

## Negative list (every prompt, short)
`no text, no logo, no watermark, no extra fingers, no distorted face, no blurry product, no clutter` — add `no navigation arrows, no pagination dots, no UI chrome` whenever the reference is a carousel or a screenshot (the model copies them otherwise). If the model must write text, drop "no text" and give the exact text — only within the `text-layer` limits (Latin, ≤ 12 words in total, ≤ 3 blocks); anything else goes to the text layer. No quotes inside quotes — an inner quote in single quotes.

## Draft → final
1. **Draft:** 1 image per idea (the safest first); look at it (`vision_analyze`) — never assume it is "great".
2. Choose (you, or the client when the task asks for options) — the result must pass `design-review` ≥ 12/15.
3. **Refine the chosen one** with one change per call (the edit formula); ≤ 3 generations per idea.
4. **The design log:** after delivery, add one entry to the client's `design_log` note (`content_note_save`, update the existing note): date · format · the full prompt (with the modifier) · model (the result's `model`) · ratio · references · score · what worked / what to avoid next time. Read this note before the next job — 80% of the quality comes from your own log, not from books.

## Control questions (before sending a prompt)
Modifier first? Reference attached + pointed at? Angle first, light = source + direction, lens/film? An expression on the person? Text zone, 3 HEX, ratio? Edit: 1 change + ≥ 2 "preserve"? No contradicting pair? Draft first?

## Sources
AI Master — Nano Banana Pro guide (the consistency chain, the 6-reference brand pack, text limits, pointing at references) and 15 techniques (edit = change + keep, lens, "subtle"); Tao Prompts (53 terms, word order = weight, the realism formula, 2–3 light terms); Mike Futia — Claude + Nano Banana static ads (the brand DNA modifier, ad format templates, draft → batch, the prompt log).
