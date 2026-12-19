---
name: video-deep-analysis
description: "Deep video breakdown with video_watch: every cut, pace, music sync, colours, voice and on-screen text — the fields and how to read them; plus the breakdown of a competitor's ad video (why it sells)."
version: 1.0.0
author: Marketolog
metadata:
  hermes:
    tags: [Video, Reels, Ads, Editing, Music, Colour, Deep Analysis, Competitor]
    related_skills: [social-media-research, competitor-analysis, video-script]
---

# Deep video analysis

Run it with `video_watch(url, analysis: "deep")` (a video up to 5 minutes, or a `start/end` range); `auto` does the same for videos up to 5 minutes. Then `vision_analyze` on `contact_sheets`, `shot_sheets` and `palette_strip`. The answer is in the client's language.


## The fields (`video_watch` → `analysis`)

`mode: deep` — a video up to 5 minutes or a `start/end` range. `mode: map` — a longer video (a light map).

## Frame by frame

`fps` gives frames every second of the video or a part: `fps: 1` for a whole Reels (one frame a second, up to 120), `fps: 5` with `start: 0, end: 3` for the hook (a frame every 0.2 s — how the first second is built). Read the sheets in order; compare neighbouring frames to see the movement, text appearing, zooms.

## deep

- `shots` — every cut and scene: start, duration; `count`, `avg_sec`, `median_sec`, `shortest_sec`, `longest_sec`, `cuts_per_minute`, `cuts_in_first_3s`. Each scene has `brightness`, `saturation`, `contrast` (0-100), `warmth` (+ warm, − cool) and its 3 main colours.
- `shot_sheets` — one frame from every scene (`#n start · duration`) — look at it with `vision_analyze`: transitions, shot type, on-screen text.
- `palette_strip` — an image of colours by scene. Where the colour changes sharply (for example cool → warm at the climax) and why.
- `music_sync`:
  - `cuts_on_accent` / `cuts_on_accent_pct` — cuts that land on accents in the music (kick, snare, hit); `accent_chance_pct` — the chance of landing there by accident. Say "edited to the music" only if the percentage is **1.5-2 times** above chance.
  - `bpm`, `beat_confidence` — the beat; if it is unreliable, a `beat_note` comes back — then judge the editing rhythm by `cuts_on_accent` and don't name a tempo.
  - `cuts_on_beat_pct`, `beat_chance_pct` — only when the beat is reliable.
- `loudness_hits` — places where the sound jumps (a drop, a hit) and whether a cut matches (`cut_within_0.15s`).
- `silences` — silences.
- `audio` — the sound measured on this server (free, approximate — it hears no words, genre or track names; the words are in the transcript):
  - `per_second` — every second: `sound` (speech / speech_over_music / music / silence / other), `loud_db`, `pitch_hz` (the voice), `syllables`;
  - `voice` — `register` (low / medium / high), `intonation` from `pitch_range_semitones` (monotone < 4, natural 4-8, very expressive > 8), `pace` from `syllables_per_sec`, `loudness_steadiness`, `emphasis` (stressed moments with time);
  - `music` — `present`, `where`, `energy` (builds / steady / drops), `under_speech` (a music bed under the voice), the tempo when the beat is reliable;
  - `sound_effects` — short bursts by kind (low hit, click, whoosh, ding) with time; `audio_hook` — the first 3 s; `changes` — the moments where the sound, the loudness or the voice pitch shifts — match them to the cuts and the frames;
  - `audio.gemini` — Gemini's own listening (genre, mood, emotion), only when it is connected.
- `timeline` — in `bucket_seconds` steps: cuts, loudness (`loud_db`), silence percentage, brightness, saturation, beats.
- `legend` — field descriptions (also in the result itself).

## map (a long video)

`timeline` by segment: `visual_changes` (places where the picture changes sharply — from keyframes, approximate), `loud_db`, `silence_pct`, `bright`, `sat`; `silences` (longer than 2 s). Many changes = editing/b-roll; few = a screen recording or a talking person; a long silence = a demo or a pause. Find the needed part and watch it deep with `video_watch(url, start, end)`.

## In the deep-analysis answer

- **Montaj ritmi** (editing rhythm): how many scenes, average length, where it speeds up/slows down, the cuts in the hook.
- **Musiqa va montaj** (music and editing): landing on beats (number and chance), what happens at the drop, where the sound effects are.
- **Ranglar** (colours): the main palette, warm/cool, brightness changes and why.
- **Ovoz** (voice): register, intonation (monotone or lively), pace, stresses — and what changes in the sound at the key moments (with times), next to what happens in the picture.

## A competitor's ad video — why it sells

Use the fields above plus these questions, in this order:
- **First 3 seconds:** what is shown and said (`cuts_in_first_3s`, the first frames, `audio_hook`), what makes a scroller stop.
- **Scenes:** the order of scenes with time — product, person, place, screen, price tag; what each scene is for.
- **Words:** the spoken text (`transcript`) and the on-screen text, line by line; where the offer and the CTA appear (second).
- **Offer and proof:** the offer shown (price, installment, gift, delivery), the proof (stock, real shop, reviews, numbers).
- **Rhythm and sound:** length, `avg_sec`, cuts on the music (against chance), music mood, voice tone.
- **Why it most likely brings leads:** which pain, desire or purchase barrier it removes, why this format and length, why this CTA — together with the ad's signals from `meta_ads` (days running, relaunches, placements).
- **What the client borrows:** the technique, not the content — 2-3 concrete moves ("1-soniyada narx va 'nasiya' yozuvi", "do'kon ichidan qo'lda olingan kadr").
