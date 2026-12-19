# video_study — a video that couldn't be downloaded (Gemini)

Only when `video_watch` couldn't download the video (usually a YouTube video longer than 10 minutes) or the user asks for Gemini. Gemini opens the YouTube link itself, watches and listens (public videos only, up to 4 hours). Say that the result is what Gemini saw.

1. **Map:** `video_study(url)` — timestamped segments: topic, mode (`talking_head`, `screen_demo`, `slides`, `b_roll`), what is on screen, the key points; `zoom_worthy: true` — a place where a concrete action is shown on screen. If the question is specific, put it in `question` (for example "how are subtitles added") — the map marks segments by it.
2. **Pick:** 1-4 segments that fit the question, starting with the `zoom_worthy` ones. Don't watch everything.
3. **Zoom in:** `video_study(url, mode: "zoom", segments: [{start, end}], question)` — step by step: buttons, menus, values, the author's tips, time. Map times can be off by 1-2 minutes — the tool adds 60 s on each side. Works for silent, screen-only videos too. Don't invent a value marked as unreadable.
4. **Result:** what is at which minute and the steps; give times as links (`youtu.be/ID?t=3140`).

Don't ask for the same video's map again and again — keep the result. If it is a lesson — `lesson_save`.

Cost: Gemini Flash-Lite, the map and zooms are cheap (the exact amount isn't measured — it shows in Google AI Studio Billing). `gemini_tokens` in the tool result is under-reported for YouTube videos.
