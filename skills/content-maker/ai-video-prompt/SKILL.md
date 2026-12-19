---
name: ai-video-prompt
description: "Prompts for making video, voice and images with AI: Higgsfield, Veo, Kling, Runway, HeyGen, ElevenLabs, image generators — realism layers, character, location, shots, voice tone, Uzbek speech."
version: 2.2.0
author: Marketolog
metadata:
  hermes:
    tags: [AI Video, AI Image, Prompt, Photoreal, Higgsfield, Veo, Kling, Runway, HeyGen, ElevenLabs, TTS, Voice, Realism]
    related_skills: [video-script, content-plan]
---

# Prompts for AI video, voice and images

## When to use

When a video, voice or image is made with AI instead of a camera: video generators (Higgsfield, Veo, Kling, Runway, Sora, Hailuo, Pika...), avatars (like HeyGen), AI voice / TTS (like ElevenLabs), image generators (poster, frame, thumbnail). For video, first the script by `video-script`, then the prompts by this skill.

Supporting files:
- `references/realism-stack.md` — **read before every prompt**: the 8 realism layers, word lists, the AI-tell checklist, character consistency.
- `references/case-shahlo-alikhanova.md` — how to show AI content on Instagram (process + result, tool logos, a numbered comment CTA) — a sample account analysis.

## Main rules

- **AI knows nothing** — not the client, the brand, the place, the character, the tone, or that it should "look real". Whatever is not written comes out random: write everything precisely and repeat it in every shot.
- **Realism layers:** every image and video shot prompt fills all 8 layers — capture story, camera and lens, light physics, skin/material texture, imperfection budget, colour, composition, affirmative constraints. The model fills an empty layer with its own "average" — that is what looks artificial. Instead of result words like "beautiful / cinematic / professional lighting", write the physics (source, direction, quality, effect on the face); light and shadow must agree.
- **Language:** image and camera — **in English**, inside a code block (the exception to the SOUL language rule — don't "fix" it into Uzbek). Spoken lines — **in the content's language (the client's language, Uzbek by default), in quotes, exactly**. A short summary of each prompt in the answer's language — outside the block. Everything else in the answer is in the answer's language.
- **A number or claim the client gave** ("5 daqiqada") — keep it as it is; if it is unconfirmed, warn in one line outside the prompt. Never invent a number.
- **One shot — one action**, 3-8 s (check the generator's limit).
- **Text, logos, subtitles — added in editing.** AI breaks text: write "no text, no letters, no logos" in the prompt.
- **Honesty:** don't present an AI-generated person as a real employee, client or witness. If a real person is needed — use their photo as a reference, with their consent. If the platform requires it — the "AI bilan yaratilgan" (made with AI) label. There is no need to hide that it was made with AI: showing "how we made it" + the result builds trust (see the case file).

## Uzbek speech — choose the route up front

Many generators can't do Uzbek speech and lip movement well (pronunciation and stress break). Choose the route in the brief and say it:
1. **The generator speaks** — only a short line (1 sentence) and only if the tool supports Uzbek; write that it must be tested on 1 shot first.
2. **Silent video + separate TTS + lip-sync** — more reliable: the video with `no speech, natural idle mouth`, the voice in TTS (section 6), then matched with a lip-sync tool.
3. **Shots where the lips aren't visible + voice-over** — the most reliable: hands, screen, from behind, from a distance; the voice is TTS or recorded by the person.
If the client didn't say — recommend route 2 or 3 and give the reason in one line.

## Output format (video)

### 1. Brief (in the answer's language)
Goal, duration, size (9:16), tool(s), number of shots, speech route (1/2/3), who is the reference.

### 2. Character card — in English, word for word in every shot; mandatory even for a single-shot prompt
Age, appearance ("Uzbek man, 30-35, short dark hair, light stubble"), clothes (colour, material), build, characteristic movements, skin and hair texture. With a reference: "keep the exact face and identity from the reference image". A real person: crop the **face** and the **full body** from the photo separately and use both references ("face from reference 1, outfit and body from reference 2"). Several characters — a separate card for each.

### 3. Location & light card — in English, in every shot; mandatory even for a single-shot prompt
A precise place (real small office in Tashkent, white walls, wooden desk, window on the left), time (late morning), light with its physics ("soft daylight from a large window on the left, wrapping the cheek, gentle shadow on the right"), background (tidy but lived-in, 1-2 random objects), colour (natural, slightly muted, true-to-life skin tones). Unless needed, without the words "studio", "CGI", "futuristic", "hologram" — a real place is more convincing than a studio.

### 4. Shot-by-shot prompts

```
SHOT 2 — 3.0 s — 9:16
[Character card]
[Location and lighting card]
Capture: handheld phone video shot by a colleague, mid-conversation, not staged.
Camera: medium close-up, eye level, 35mm, focus on the eyes, subtle natural sway, slow push-in.
Light: soft daylight from the window on the left, wrapping his cheek, gentle shadow on the right side of the face.
Texture: visible pores, slight shine on the forehead, a few flyaway hairs, cotton shirt with natural creases.
Imperfections: horizon tilted ~1°, laptop edge cut by the frame, mild motion blur on the hand.
Composition: subject slightly left of centre, shadow falls to the right (matches the light).
Action: he turns from the laptop to the camera, raises his eyebrows slightly, starts speaking.
Dialogue (Uzbek, lip-synced): "Hisobotga hali ham soatlab vaqt ketyaptimi?"
Voice: warm, curious, energy 5/10, natural pace, slight rise on "soatlab", 0.3 s pause after "Hisobotga".
Sound: quiet office ambience, distant keyboard clicks.
Keep: realistic video, true-to-life proportions, hands with five fingers, natural blinking.
Negative: no text, no logos, no watermark, no warped background, no flicker.
```
A summary under it in the answer's language, for example in Uzbek: "O'zbekcha mazmun: 2-kadr: u noutbukdan kameraga o'giriladi va savol beradi."

**Voice** once per shot, in the `Voice:` line: emotion (one main one), energy 1-10, tempo, where and how long the pauses are, which word is stressed, naturalness (breath, a light smile between sentences, not a flat robotic tone). If the speech goes by route 2 or 3 — `No speech` instead of `Dialogue`, and after the prompt **the voice table of section 6 is mandatory** (each line: emotion, energy, tempo, pause, stress) — without it the answer is incomplete.

### 5. Added in editing
Subtitles (style, highlighted words), on-screen text, tool logos (when mentioned), the logo, music (genre, below the voice), sound effects — each with its second.

### 6. Separate voice (TTS or voice-over) — mandatory for speech routes 2 and 3
A voice description (male/female, age, pronunciation, warm or formal) and **a table for every line** — whoever records the voice (TTS or a person) must know what to say and how. Headers (in Uzbek; translate for another language):

| Gap | Emotsiya | Energiya | Temp | Pauza | Urg'u |
|---|---|---|---|---|---|

For naturalness: stability medium-low, expressiveness medium; pauses with punctuation or `<break time="0.4s"/>` if the tool supports it. Generate each line 2-3 times and pick the most natural; if an Uzbek word is read wrong — try spelling it closer to its pronunciation.

### 7. Generation order
Generate each shot in 2-4 variants and pick the most real one (by the "AI tells" in realism-stack.md); save the seed or settings of the chosen variant so the character stays the same in later shots. Credits cost money — test the most important (hook) shot first, then the rest.

### 8. Checks
1. All 8 realism layers in every shot; no result words ("cinematic", "beautiful"); do light and shadow agree?
2. Are the character and location cards identical in every shot (even with a single shot)?
3. One action per shot, duration within the tool's limit?
4. Is the speech route chosen; is there voice direction for every line (in the `Voice:` line if the generator speaks, in the table for voice-over/TTS); is the line exact and in quotes; is the client's number unchanged?
5. Are there affirmative constraints and a short negative list; is no on-screen text requested in the prompt?
6. Is no fake person or fake result shown as real?

## Image (poster, frame, thumbnail)

```
IMAGE — Instagram poster, 4:5 (1080×1350)
Capture: candid photo by a colleague during a real working day, not posed.
Subject: [who/what — the character card if there is one, with skin and clothing texture]
Camera: [for example 35mm, eye level, focus on the face, shallow depth of field]
Light: [source, direction, quality, effect on the face]
Texture and imperfections: [2-4 natural imperfections]
Colour: natural, slightly muted, brand accent [hex] only on [clothing/object]
Composition: [where the subject is; empty space for the headline — for example upper third empty, plain wall]; shadow consistent with the light
Keep: realistic photograph, true-to-life proportions, natural hands
Negative: no text, no letters, no logos, no watermark, no distorted hands or faces
```
The headline, supporting line, CTA and logo go on top of the image in a design app (the poster brief — `content-plan` skill). Generate 2-4 variants and pick the most natural.

Saving: `content_script_save` (`format`, `style` — if it is a format, `body` — script + prompts). The client says "promptni yaxshila" (improve the prompt) — a new version.
