---
name: image-models
description: "What the image generator can do and how to use it for each job: image_generate (OpenAI GPT Image by default, FAL models when configured) — sizes, reference images and edits, a series with one character, packaging to 3D, text in the image, translation edits, sketch to photo, product shots, real people, logos; the draft → final order and the generation budget."
version: 1.0.0
author: Marketolog
metadata:
  hermes:
    tags: [Design, AI Image, Image Generation, GPT Image, Nano Banana, Reference, Edit]
    related_skills: [image-prompt, text-layer, design-review]
---

# Image models — what `image_generate` can do

The generator is set per installation (`image_gen` in the designer profile config), not per call:
- **Default — OpenAI GPT Image 2** (`image_gen.provider: openai`, quality tier `gpt-image-2-medium`; low / high or GPT Image 2.5 Flare / Sunburst can be set). Sizes: `square` 1024×1024, `portrait` 1024×1536 (2:3), `landscape` 1536×1024. Up to 16 source images per call (edit / reference mode). Strong: following long natural-language prompts, edits that keep everything else, short Latin text.
- **With a FAL key** (`image_gen.provider: fal`, `image_gen.model`): Nano Banana Pro (references, brand series, packaging → 3D), FLUX 2 Pro (photorealism), Ideogram v3 (typography), Recraft v4.1 (vector, exact palette), Z-Image Turbo (cheap drafts) and others.

The result's `model` field says which one ran — write it into the design log. **Only this generator is connected** (your SOUL names it). Higgsfield, Midjourney, Canva, Leonardo and video generators are not: when an order names one, say so in the first line ("Higgsfield ulanmagan — rasmni … bilan qilaman"), make it with the connected generator and, if they want that service, add the ready English prompt to paste there. Never imply an image came from a service you didn't call. If a job needs a model that isn't configured (a vector logo, many references at once), do the best possible with the active one and name the better model in one line of your summary for Marketolog.

## Job → how
| Job | How with `image_generate` | Note |
|---|---|---|
| Repeat a reference post's style (an image exists) | pass the reference in `reference_image_urls`; prompt "from the attached reference image" + what to keep / replace (`image-prompt` remix) | references go as images, never only as words |
| Branded series (logo + palette + type kept) | up to 6 references with roles: logo, 2 product angles, a palette card, a type sample, a moodboard; name each role in the prompt | the logo itself goes on in the text layer, not by the model |
| Character / mascot series (one face, many scenes) | the reference = **the last approved result**, not the first original; "the same character from the reference image" | otherwise the face drifts |
| Flat packaging (dieline) → 3D product shot | the dieline as reference + "all the text and branding from the reference must be accurately reproduced on the 3D box" | check every letter; a mistake → the text layer or a client photo |
| Text inside the image required (Latin, ≤ 12 words, ≤ 3 blocks) | `exact text: "..."` with a font name; check letter by letter | over the limit → `text-layer` |
| Translate / swap text in a finished creative, keeping the layout | edit: "Translate all text into X keeping design, colors, graphics and layout identical" | Cyrillic, oʻ gʻ, prices, phones → no generation, the text layer on a clean version |
| Change a font in an existing image | edit with the font name + "keep all other elements identical" | Latin, ≤ 12 words only |
| Sketch / wireframe → photo | draw the wireframe with `design_text_layer` (boxes on a flat background), pass it as reference: "keep the exact layout of the reference sketch" | the layout is kept |
| 3-shot storyboard in one image (a Reels plan) | `landscape`: "three-panel storyboard: wide, medium, extreme close-up" | 1 generation, 3 panels |
| Product shot + background (e-commerce) | the client's product photo as reference + "do not change the product shape or label" | the product must stay the real one |
| A real person (the client, their staff) | their real photo as reference; never generate a real person's face from words | no photo → ask, or a composition without a face |
| Logo / icon / vector panel | not with the image model: use the brand kit's logo file; panels and shapes in the text layer | Recraft (FAL) for vector work, when configured |
| Cheap draft / choosing a variant | 1 image per idea first, look, then refine the chosen one | the quality tier is fixed per installation |
| Extend 4:5 to 9:16 | generate `portrait` again with the same prompt + the post as reference, or `design_text_layer` `fit: contain` on a brand-colour field | — |
| Upscale for print | not available here — the layer only fits sizes; say so if print is asked | — |

## Rules
1. **A reference image goes in as an image** (`reference_image_urls`, local paths are fine) — a text-only description loses half of it.
2. **Draft → final.** First 1 image per idea (or the safest idea), look at it, then refine only the chosen one with one change at a time (`image-prompt` edit formula). Don't render all 3 ideas in full.
3. **Budget:** every call costs money. ≤ 3 generations per idea and ≤ 8 per task unless the task says more; after 2 failed rounds stop and report 2 variants instead of trying again.
4. **Many references — ≤ 6, each role named in the prompt** (`logo from image 1`, `color palette from the attached card`). 6 images without roles = the model chooses, the brand breaks.
5. **Packaging → 3D, translation, font swaps** — always as edits of the given image, never from words.
6. **Series = a chain:** from image 2 on, the reference is the last approved result, 1 variable changes + "keep all other elements identical, including colors, layout, and typography style".
7. **Ratios:** feed post → `portrait` (2:3, the layer crops to 4:5 — keep the subject in the central 80% of the height); story → `portrait` (cropped at the sides); square → `square`; carousel background → `landscape` + `design_carousel_slice`.
8. **After every generation look at the result** (`vision_analyze`) before using it: fingers, faces, product shape and colour, stray text or UI (pagination dots, arrows, logos the model invented).

## Sources
AI Master, Nano Banana Pro (character chains, the 6-reference brand pack, packaging → 3D, translation and font edits, sketch → photo, storyboard); the Hermes image generation providers (OpenAI GPT Image 2 / 2.5, the FAL catalog).
