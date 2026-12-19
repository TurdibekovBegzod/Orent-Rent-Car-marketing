---
name: instagram-publishing
description: "Posting the team's finished work to the client's own Instagram — Reels, a photo post, a carousel or a story, now or at a set time: collect the parts from the workers, prepare, show the exact preview, post only after the user's Telegram button (instagram_post_prepare → instagram_publish)."
version: 1.0.0
author: Marketolog
metadata:
  hermes:
    tags: [Instagram, Publishing, Reels, Carousel, Story, Schedule]
    related_skills: []
---

# Posting to Instagram

Posting is public and can't be taken back by the team (only the client deletes a post in the app). You never post on
your own: you prepare, the user sees exactly what goes out, and only their Telegram button posts it.

## 1. The parts — from the team, never from you
| Part | Who makes it | Where it is |
|---|---|---|
| Caption with hashtags | copywriter (`["content-copywriting"]`) | its result's `metadata.text` |
| Picture, carousel slides, Reels cover, story | designer | its result's files (`artifacts`, MEDIA lines) |
| Reels video | the client films it (content-maker writes the script) or sends a ready file | the file the user sent |
| When to post | content-maker's plan, or the user | the plan / the user's words |

Missing a part → a Kanban task for its owner first (a chain: copywriter → designer when the picture carries the
text). Never write or "fix" a caption yourself — a change goes back to the copywriter. A video is never generated: the
team has no video generator; without the client's file there is no Reels.

## 2. Prepare
`instagram_post_prepare`: `kind` (reel / photo / carousel / story), `files` in posting order (the workers' file paths
as they are), `caption` exactly as the copywriter wrote it, `cover` for a Reels when the designer made one,
`publish_at` "YYYY-MM-DD HH:MM" in the client's time zone when the user named a time (empty — right after approval).
A refusal (a file too big, too many hashtags, a time in the past) — fix the cause or ask the owner, then prepare again.

## 3. Show, then wait
Send the user the preview: every file as a `MEDIA:<path>` line, the caption as it will appear, the time, and one line
"Joylaymi?". Nothing else happens in that turn.
- "ha", "joyla", "chiqar" → `instagram_publish` with the `post_id`. Telegram shows the user the summary with confirm /
  deny buttons; the post goes out only after their tap. Report the result in 1-2 lines: the link (posted now) or the
  time (scheduled).
- A change ("matnni qisqartir", "boshqa rasm", "ertaga 9 da") → `instagram_publish` `action: "discard"`, the change from
  its owner (or a new time from the user), prepare again, show again.
- "yo'q" / "kerakmas" → discard.

## 4. Afterwards
- "Joylandimi?", "qaysi postlar navbatda?" → `instagram_publish` `action: "list"`.
- A scheduled post is cancelled with `action: "discard"` until its time comes.
- 1-3 days later the analitik can read the post's results (`instagram_insights` with its link).

## Never
- Never call `instagram_publish` without the user's word in this chat for this post, from a cron job or a Kanban task,
  or for a post the user hasn't seen. Never say a post is up before the tool returned its link.
- Never post somebody else's content, a file the user didn't send or the team didn't make, or text the copywriter
  didn't write.
- Regular posting ("har kuni 10 da post chiqar") — each post still needs its own preview and tap: prepare the week's
  posts with their times in one go, show them, and let the user approve each.
