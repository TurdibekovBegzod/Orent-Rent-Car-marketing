---
name: video-script
description: "Video scripts: Reels/Shorts and long YouTube — hook variants, learned techniques part by part, a reference video's style, adapting to the client, shot by shot, teleprompter."
version: 2.1.0
author: Marketolog
metadata:
  hermes:
    tags: [Script, Reels, Shorts, YouTube, Hook, Editing, B-roll, Teleprompter, Music]
    related_skills: [ai-video-prompt, content-plan, knowledge-library]
---

# Video script

The script is written in the client's language (SOUL language rule; Uzbek by default). The labels and headings of the output (sections 3 and 3a) are given in Uzbek — use them as written in an Uzbek script, translated otherwise.

## When to use

- Writing or fixing a script for Reels, Shorts, a story video or a YouTube video.
- "Shu videoga o'xshatib yoz" (write it like this video), "shu formatda" (in this format), "montajini ham yoz" (write the editing too), "teleprompter kerak".
- A script for a content plan item (the `content-plan` skill sends you here).

**Made with AI** (Higgsfield, Veo, Kling, Runway, HeyGen, ElevenLabs...)? First the script by this skill, then the prompts by the **`ai-video-prompt`** skill. The voice tone of every line (emotion, tempo, pause, stress) is mandatory for AI; in a script filmed with a camera — only when the client asks (otherwise a pause `/` and stress in **bold** in the teleprompter are enough).

## 1. Choose the size

- **Simple** (the default) — section 3: what a business owner needs to film it — the idea, the opening lines, the words, what is shown in plain words, the chaqiriq, the caption. No seconds, no shot types, no tables.
- **Detailed** — only when the client asks ("sekundma-sekund", "kadrma-kadr", "montaj bilan", "montajchi uchun", "batafsil ssenariy"), or when the script goes on to an AI video prompt (`ai-video-prompt`) or to a video editor's task: section 3a. In a chat answer the scenes are labelled parts, not a table; a table goes into a file (`document_create`).
- **Long YouTube** (longer than 3 minutes) — section 4.
- "Qisqa" (short), "faqat g'oya" (just the idea) — the simple form cut to the idea, 2 opening lines and the words.
"Saqlama" (don't save), "faqat ko'rsat" (just show), "chatga yoz" (write in chat) are about saving only and don't change the form.

## 2. Preparation

1. **Search the database:** `content_find` — is there a script for this plan item, or the very script the client points to (its id, "shu ssenariyni…")? Then fix that one (a new version with `script_id`). A new request on a topic that only resembles an old script is a new script — never rewrite another script into it.
2. **Client profile:** the default client — SOUL.md; another client — `content_find kind: note, note_kind: client_brief` (no profile — `content-plan` skill, section 1). The account audit (`note_kind: account_audit`) — which hooks, lengths and editing worked for the client. The client's script preferences (for example "subtitr har doim" — always subtitles) — follow them.
3. **Knowledge — `lesson_find`** with the parts you need (`parts: ["hook", "structure", "editing", "cta", ...]`): learned video techniques and book chapters. For each part pick what suits the client best — the hook from one video, the editing rhythm from another, a rule from a book; if nothing fits, write it yourself. Never copy one video whole.
   - **"Faqat shu kitob bo'yicha"** (only by this book) — `lesson_find(book: ...)`: every rule from that book, and a **Solishtirish** line at the end (the book's advice vs `compare_with` — the client's own results; which one is expected to work better and why).
   - **"O'sha formatda"** (the saved format as a whole) — only when the client explicitly asks: `INDEX.md` → "Formatlar" → the template in `LESSON.md` becomes the style passport. Don't analyse the video again.
4. **A reference video is given** ("shunga o'xshatib", a link): `video_watch(url)` (the deep analysis for up to 5 minutes comes by itself), `vision_analyze` on the sheets, then a **style passport** (5-7 lines): hook construction (first 3 s, `cuts_in_first_3s`, on-screen text), editing rhythm (`avg_sec`, where it speeds up), music and editing (`cuts_on_accent_pct` against chance `accent_chance_pct`, `loudness_hits`, sound effects), voice (`audio.voice`), colour and shot types, structure with time. If the client wants more videos in this format — save the passport with `lesson_save` (`format_name`, `format_template`, `techniques`).
5. **Adapt to the client** — the technique is borrowed, the video is for **this client**:
   - resources: who appears in the frame (founder, employee, only screen/hands), place, equipment, who edits; if the client lacks something from the reference — substitute it (a top-down phone shot instead of a drone, a screen recording + voice instead of an actor);
   - tone and limits: formal/friendly, forbidden topics and phrases, brand colours, what cannot be shown;
   - what worked for the client: if the reference style contradicts the client's results — the client's results win;
   - gradually: don't offer again a technique the client rejected; use often what they approved and what performed well.
   If information is missing — 2-3 short questions (in Kanban write them on the card and `kanban_block`; in cron don't ask — work with a "Taxminlar:" line) and save the answers into `client_brief`.

## 3. Simple format (the default)

Uzbek labels, each part short; the same text is saved as the script's `body`:

**G'oya** — 1-2 sentences: what the video says and to whom (which pain, which service), how long (for example 30 soniya).

**Birinchi gap — 3 variant** — three opening lines of different kinds (a result, a painful question, a contrarian point, a demonstration), as a numbered list; then **Tavsiya:** which one and why, in one line.

**Nima deyiladi** — the whole spoken text in the order it is said, in short parts (an empty line between them), simple spoken language; about 2 words per second in Uzbek speech.

**Ekranda nima ko'rinadi** — 3-6 short lines in plain words: "Avval…", "Keyin…", "Oxirida…" — who is in the frame, what is shown on the screen, the words written on the screen.

**Chaqiriq** — one action ("Izohga + yozing").

**Post matni** — the caption with 3-6 hashtags.

**Suratga olish uchun** — 2-3 lines: who films, where, what to prepare, what to hide.

A reference video was given — one line on what you borrowed from it (the opening, the rhythm), not a style passport. The source (lesson, book) goes into `metadata.sources` / the saved record, not into the answer. End with one line offering the detailed version only if the video will be filmed by a team or made with AI ("Montajchi uchun sekundma-sekund variantini ham tayyorlab beraymi?").

## 3a. Detailed format (only when asked)

Use these Uzbek section headings in the script.

### Nomi va maqsadi
Name and goal: which pain, which service, the expected action; duration; format (9:16).

### Hook — 3 variant
Three hooks of **different types** (result/number; a painful question; a contrarian point or "a mistake"; POV; a demonstration):

| # | Turi | Kadr (0-3 s) | Gap | Ekran matni |
|---|---|---|---|---|

**Tavsiya:** which one is the main one and why; the others are for A/B testing.

### Uslub pasporti
The style passport — only when there is a reference video or a saved format.

### Mijozga moslashtirildi
3-5 lines: which part came from which lesson, video or book, what was changed and why.

### Kadrma-kadr

| Vaqt | Kadr turi | Kadrda nima | Gap / matn | Ekran matni | Montaj | Ovoz effekti |
|---|---|---|---|---|---|---|

- Shot type (Kadr turi): yaqin (CU), o'rta (MS), umumiy (WS), detal (ECU), ekran yozuvi, POV, ustdan.
- Editing (Montaj): to'g'ri kesish, jump cut, match cut, whip, zoom-in; cut on the beat or not; subtitles; speed ramp.
- Sound effects — only where needed (whoosh, pop, click, ding, riser, hit).
- Scenes are usually 1-3 s; at least 1-2 changes in the hook (a cut, a zoom or on-screen text).

### Musiqa
Genre and mood, approximate tempo, where the energy changes (for example a drop at 10 s — where the result is shown). With speech, the music is well below the voice — the speech must be clear (the editor checks by ear). Name a specific track only if its licence is clear; usually recommend picking from Instagram's audio library.

### B-roll ro'yxati
Each item: what, shot type, how many seconds, where it is used; screen recordings too (which window, what is shown, confidential data hidden).

### Teleprompter
Only clean readable text: no tables, short lines (5-8 words), an empty line between scenes, pause `/`, stress in **bold**; spoken, simple language. The length fits the duration: about 2 words per second in Uzbek speech (not measured — check at the first shoot and adjust to the client).

### Yakun va CTA
One action. The caption (with hashtags). Filming notes: who, where, what is needed, what must be hidden.

## 4. Long YouTube video (longer than 3 minutes)

- **Title** (3 variants, ≤60 characters) and a **thumbnail idea**: a face + 2-4 words of text + one clear object; it should not repeat the title's words.
- **First 30 seconds:** the promise (what the viewer gets), why this person is worth trusting, the video's structure in one sentence.
- **Chapters** with timestamps (YouTube chapters): each chapter — one idea or step; a short "what's coming" at the start of each, a bridge to the next at the end.
- **Retention points** every 60-90 seconds: a new example, a screen demo, a question, a small result, a change of shot.
- For each chapter: the main idea, an example or screen demo, a short version of the speech (bullet points, not word for word), b-roll.
- **Mid-video CTA** (subscribe or a free resource) — short; **ending**: a 3-point summary + the next video or a lead CTA.
- **Description:** a 2-3-line summary, the chapter list, links.
- Mark 2-3 places to cut **Shorts/Reels** from it (with time).

## 5. Check and save

1. Do the opening lines show a benefit or a pain at once, and are they of different kinds?
2. Does the spoken text fit the duration (word count ÷ 2 ≈ seconds)? Count the words line by line, without running code.
3. Can a business owner film it from the answer alone — plain words, no jargon, no table? (Detailed form: are shot types and editing written; does the b-roll match the scenes?)
4. With a reference: the style is borrowed, the content is the client's — no copied text or plot? Does it fit the client's resources and limits?
5. No invented numbers, unproven results, stock footage (the "does not work" list in the client profile)?

After checking everything and making sure the text is fully in Uzbek (Latin), save it **once**: `content_script_save` (`item_id` or `plan_id`, `format: reels`/`youtube`/`story`, `style` — if it is a format, `title`, `body`). The client corrects it — a new version with `script_id`, `feedback`, `change_note`. Wanted as a file — `content_export` (`script_ids`).
