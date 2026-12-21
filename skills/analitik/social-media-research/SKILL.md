---
name: social-media-research
description: "Instagram/YouTube/TikTok research: watching a video, Reels or carousel someone sent (including the deep editing analysis), another account at a glance, trend research on YouTube and the web."
version: 2.2.0
author: Marketolog
metadata:
  hermes:
    tags: [Instagram, YouTube, TikTok, Reels, Shorts, Carousel, Video, Competitor, Trend]
    related_skills: [instagram-analytics, competitor-analysis, video-deep-analysis]
---

# Social media research

The analysis is written in the client's language (SOUL language rule; Uzbek by default), whatever language the video or the tool results are in.

## When to use

- A link or a video file is given: "ko'r" (watch), "tahlil qil" (analyse), "nega ishlagan?" (why did it work?), "montaji qanday?" (how is it edited?).
- Finding the needed part inside a long video (a podcast, an interview, a competitor's webinar).
- A trend on a topic; another (non-competitor) account at a glance.

The `youtube-content` skill and `fetch_transcript.py` don't work on this server — watch videos only with `video_watch` (main) or `video_study` (fallback).

## Which tool

| Task | Tool |
|---|---|
| Any link or file: Reels, post, carousel, YouTube video/Shorts, TikTok (untested — report an error if it fails), .mp4, a video sent from Telegram (up to 2 hours) | `video_watch` → `vision_analyze` on the contact sheets and images |
| A YouTube playlist | `video_watch` → the video list, then the needed ones one by one |
| `video_watch` couldn't download it (YouTube blocks the server, longer than 10 minutes) | `video_study` — Gemini watches the link itself → `references/video-study.md` |
| **The team's own connected account** — statistics, audit, its posts' results, comments | `instagram_insights` (official API, free, full) → the `instagram-analytics` skill; never the Apify tools for it |
| Another account: who, followers, bio, its posts and best Reels | `instagram_discovery` (official, free, up to 10 at once; business and creator accounts). Its `paid_reach_likely` posts were boosted with ads — their views were bought: `median_views` and `best_by_views` already leave them out — learn from those, never explain a boosted post's views by its idea; usernames only exact — find unknown ones with `web_search` first |
| An account `instagram_discovery` doesn't find (personal, private), comment texts, shares | `instagram_profile` / `instagram_posts` / `instagram_reels` (Apify, paid) |
| A YouTube channel / search by topic | `youtube_channel` (`sort: popular`) / `youtube_search` |

**Money and cache.** `instagram_insights` and `instagram_discovery` are free; the Apify Instagram tools and the YouTube tools are paid. Don't raise `limit` beyond need (usually 12 posts, 10 search results); `include_about` and `include_shares` cost extra — only when needed. Results are cached for 6 hours (`apify.cached` — say how many hours old; `fresh: true` for a new one). If the result has `apify.hint` — suggest a cron job to the client once, plainly (SOUL.md "Cost"). Video downloads (yt-dlp) are free; YouTube, however, `video_watch` downloads through Apify (up to 10 minutes, charged per MB).

**Search:** start with one precise query — in English for global trends, in Uzbek or Russian for the local market; if the results are thin, 1-2 more. At most 3 in total; don't search the same thing again in other words. If the author is known, `youtube_channel` is cheaper and more precise.

## Watching a video

1. **Choose the mode** (`analysis`):
   - only the content is needed (carousel text, what was said, a short summary) → `analysis: "basic"` — fast and cheap;
   - editing, hook construction, music, colours are asked for, or it is studied as a reference → default (`auto`: `deep` up to 5 minutes — every cut, sync with the music, colours, Gemini listens to the sound);
   - a long video → a `map` comes back; find the needed part and watch it deep with `start/end` (up to 5 minutes).
   The timeline step depends on the request: second-by-second editing → `bucket_seconds: 1`; overall structure → 5-10; across a long video → 60.
2. Call `video_watch` (for fast-cut Reels `max_frames: 20-24`). `vision_analyze` on every `contact_sheets` image (and in a deep analysis `shot_sheets`, `palette_strip`). A sheet reads left to right, top to bottom; each frame is marked `#n time`. In a full video frames #1-4 are the first 3 seconds (the hook).
3. Combine the frames + `transcript` + `metadata` (caption, views, likes, comments) + `analysis`. The deep-analysis fields and how to read them → the `video-deep-analysis` skill.
4. An empty transcript usually means music only; the on-screen text is then the main text.
5. **A carousel / image post** — `slides` come in order: `vision_analyze` every image, don't skip any; slide 1 is the hook.
6. **A long video** — about 1 frame per minute, `[H:MM:SS]` marks in the transcript; if it is very long, `transcript_file` (read it with `read_file`). First the overall map, then the needed part close up with `start/end`. The video stays in the cache for 12 hours — it isn't downloaded again.

## Output format

Item labels (in Uzbek; translate for another language):
- **Hook (0-3 s):** what is on screen, the first line or text, why it stops the viewer.
- **Tuzilma** (structure): sections with time (`0:03-0:10 muammo`, `0:10-0:25 yechim`).
- **Montaj va vizual** (editing and visuals): number of scenes and their average length, cutting pace, shot types, on-screen text/subtitles; with a deep analysis — whether cuts land on the music's beats (percentage, against chance), how the colours change.
- **Ovoz** (sound): tone of the speech, mood of the music, sound effects (what Gemini heard, in a deep analysis).
- **CTA:** what is asked at the end.
- **Raqamlar** (numbers): views, likes, comments; relative to followers.
- **Nega ishlagan** (why it worked): 2-3 concrete reasons.
- **Mijozga qanday o'tkazamiz** (how we transfer it to the client): the technique (not a copy) — adapted to the client profile (SOUL.md for the default client, `client_brief` for another client); concrete: "1-3 s da 2 ta kesish, zarbga".

A short request gets a short answer: give only the items asked for. Say which source a conclusion rests on (frames, transcript, Gemini's audio) only when reliability matters.

**A lesson or course to study** ("o'rganib chiq", to keep its techniques) is content-maker's — the library is theirs: say so in one line (Kanban: `metadata.needs`). **Save what others will build on:** a competitor's patterns — the `competitor` note (a dated section per competitor); a trend — the `trend` note (topic, angle, links, date); customers' pains and words from comments — the `audience_insights` note (update it, mark the source). A one-off Reels analysis is not saved.

## Competitors

A competitor's account, its posts and Reels, and its ads — the `competitor-analysis` skill (its own section). Here only a single competitor video someone sent to be watched.

## Trend research

1. `youtube_search` (the search rule above), `sort: views`, `date_filter: month` or `year`.
2. Pick out videos whose views are far above the channel's size — that shows the topic worked.
3. `video_watch` the strongest 2-3.
4. Conclusion: which angle, title and hook type work; which suits the client's audience.

## Errors

- **"Apify credits are exhausted"** — say so, don't try to work around it.
- **YouTube didn't download** (`video_study` in `next_step`) — watch that link with `video_study`.
- **Longer than 2 hours** — ask which part is needed; for YouTube `video_study` (up to 4 hours).
- **Instagram story** — only with a login (cookies); pass the error on.
- **"post not found"** — deleted or a private account; ask to check the link.
- **Another site blocks it** — pass the error on exactly; say cookies or a proxy are needed, don't set them up yourself.
- **Gemini 429** — retry a bit later; private/unlisted YouTube doesn't work — say so.
