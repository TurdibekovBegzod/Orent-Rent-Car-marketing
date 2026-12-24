---
name: instagram-analytics
description: "The team's own Instagram account through the official API (instagram_insights, free): account audit, statistics report and dashboard, what works and what doesn't, audience, comments, results of published posts."
version: 1.0.0
author: Marketolog
metadata:
  hermes:
    tags: [Instagram, Insights, Statistics, Audit, Report, Dashboard, Reach, Reels]
    related_skills: [competitor-analysis, weekly-report, social-media-research, video-deep-analysis]
---

# Instagram analytics — the own account

The analysis is written in the client's language (SOUL language rule; Uzbek by default).

## When to use

- "Akkauntimni tahlil qil", "statistika", "hisobot", "qaysi post yaxshi ishladi", "nega ko'rmayapti", "auditoriyam kim".
- The account audit content-maker's plans start from (the `account_audit` note), and the results of published posts.
- One own post: "shu reel nega ko'p ko'rildi / ko'rilmadi".

**Which account.** The connected account is the one whose token is in `data/.env` — `instagram_insights` returns it in `account` (with `company` — the company name from data/.env). Don't assume a handle from memory or the profile text. If the result has `account_warning` — say it in the first line of the answer (the token belongs to another account).

**Not connected** (`connected: false`): first line "Instagram API ulanmagan" and what it means — reach, saves, shares, watch time and audience are not available. Public likes, comments and plays can still come from `instagram_posts` / `instagram_reels` (Apify, paid) — use them only if the client agrees. Never use the Apify tools for the connected account: they cost money and show less (the tool refuses them anyway).

Competitors are not in this API — their accounts and ads are the `competitor-analysis` section (Apify, paid).

## Calls

| Need | Call |
|---|---|
| Audit, report, trend | `instagram_insights(days: 90, posts: 24, comments: 10)` — three 30-day windows show the direction |
| Monthly report | `days: 30, posts: 12-30` |
| Customers' words, questions, objections | add `comments: 10-20` |
| One post in full | `post: "<link>"` (the whole caption + up to 20 comments) |

One call per job — the result has everything; don't call it again for the same thing. To see *why* a post worked, watch it: `video_watch` with its `url` (free download; `analysis: "basic"` unless the editing matters).

**Numbers only.** When the client (or the task) asks for the numbers alone, don't `video_watch`; every reason is then marked "taxmin (matnidan)".

## Reading the numbers

Quote the tool's numbers exactly — rates, medians, best and weakest posts come computed; don't recompute them.

- **reach** — unique accounts; **views** — plays, repeats included. `views_per_viewer` well above 1 — people rewatch (often followers).
- **Windows (`periods`)** — each up to 30 days, newest first. Compare windows to see the trend; never add their reach together.
- **Paid or organic — say it first.** `paid_reach_pct` / `paid_views_pct` is the share of the period that came from ads (`ads` in `reach_by_format` / `views_by_format` — Instagram counts them whoever ran them: another ad account or the Boost button too); `organic_reach` is the rest. When it is there, the period's line gives both ("qamrov 36 527, shundan 83% reklamadan; organik 6 325") and every conclusion about content rests on the organic part. Our own ad account showing no spend does not make these views organic — say that the ads ran from another account or the Boost button.
- **non_follower_reach_pct** — how much of the reach came from non-followers: the growth signal **only when little of the reach was paid**. With a high paid share it mostly shows who the ads reached — say so, don't call it growth. Low — content stays inside the current audience. High, but `new_followers` / `profile_views` don't rise — people see the content but the profile does not convert (bio, pinned posts, CTA).
- **engagement_rate_pct** (interactions / reach) and **save_share_rate_pct** ((saves + shares) / reach) — compare with the account's own `posts_summary` medians, not with internet benchmarks. Saves = "useful, for later"; shares = "this is about my friend". Zero saves and shares — the content entertains but gives no practical value.
- **Reels:** `skip_rate_pct` — the share of viewers who skipped in the first seconds: high means the hook (first 3 s) loses people → watch those 3 seconds with `video_watch` and say what to change in the hook (rewriting it is content-maker's — `metadata.needs`). `avg_watch_seconds` — compare with the video's length (`video_watch` metadata `duration_seconds`): under half — the middle drags.
- **Conversion:** `profile_views` → `profile_links_taps` / `website_clicks`. Views without profile visits — no reason to look at the account; visits without taps — the bio and link don't sell.
- **Stories:** past totals are in `views_by_format.stories` / `reach_by_format.stories` and `replies`; a live story (24 h) has its own row with `navigation` (taps forward, exits).
- **Audience** (from 100 followers): country, city, age, gender — does it match the client's target audience? `audience.home_city` (when `CLIENT_CITY` is set) is computed for you — the share of followers in the client's own city and region against everywhere else: its two numbers go into the Auditoriya part of every audit, with what follows from them. Put the top cities next to where the cars are handed over and where the ads are aimed (client profile; the `ads_log` note): followers mostly elsewhere is a finding of its own — guests from the regions do rent when they come, so ask the client once whether such guests are customers; if not, the content is drawing the wrong city. Only what the data says: age, gender, place — never an adjective it does not hold ("to'lovga qobil", "sifatli auditoriya"). `online.best_hours_local` (in `account.timezone`) is approximate — suggest testing 2-3 posts at those hours, not a fixed rule.
- **Posting pace:** `posts_per_week` counts up to today and `days_since_last_post` is the pause; `posts_last_30_days` is the month's count. A pause is said as a pause — never "haftasiga 2,7 ta post" for an account silent for weeks.
- **Little data** (under 5 posts, or reach of a few hundred): say "ma'lumot kam — xulosa taxminiy" and give direction, not firm rules. **A post younger than 48 hours is still collecting views**: give its numbers as "hozircha", compare only its rates (skip rate, average watch) and draw no rule from it — one post is never a pattern; say what to check when it is 3 days old.
- **Why a post worked — watch it before you say why** (the result's `next_step` names the videos and is not optional). For an audit, watch the best 3 and the weakest 1-2 (`video_watch` with the `url`, `analysis: "basic"`, transcription on) and give the reason from what is on the screen and said in the first 3 seconds; longer average watch means little without the length (`duration_seconds`). Not watched, or numbers only — the reason is a guess from the caption: write "taxmin (matnidan)" next to it.
- **`data_conflict`** — Instagram's own totals for that period contradict each other and were left out: do as it says, never fill them in from memory or an older note.
- **`duplicate_uploads`** — the same video uploaded twice: an upload slip, said once; never the account's weak content.
- **Comments:** call with `comments: 10` for every audit and every report where the period has comments; `by_account` — the account's own; `account_replied: false` — an unanswered question (worth a reply). The answer has a **"Mijozlar nima so'rayapti"** part: the 2-4 questions, pains or objections that repeat, in the customers' own words, and how many were left unanswered. They also go into the `audience_insights` note (`content_note_save` with `section` — update it, mark the source and date).

## Audit — output format

Item labels (in Uzbek; translate for another language):
- **Umumiy holat** (overall state): account, followers, posts per week, days since the last post; the windows as short lines, one per period (qamrov, ko'rish, obunachi emaslar %, faol akkauntlar, saqlash, ulashish, profilga kirish) — no table.
- **Nima ishlayapti** (what works): the best posts (links) with their numbers and 1-2 reasons each — topic, hook, format (from `video_watch` if watched).
- **Nima ishlamayapti** (what doesn't): the weakest, the zeros (saves, shares, link taps), a high skip rate, gaps in posting.
- **Auditoriya** (audience): when available; otherwise one line on why it is missing.
- **Mijozlar nima so'rayapti** (what customers ask): from the comments, when there are any.
- **3 ta aniq qadam** (3 concrete steps): each with the metric that will show it worked, **from this account's own number to a target** ("boshida o'tkazib yuborganlar 70% → 50% dan past", "profilga kirgan 1 046 kishidan havolani bosgan 3 ta → 30 ta"). The measure follows what the client sells with — inquiries and bookings (Direct, calls, lead forms, link taps), not followers, unless followers are the stated goal. A price or cost target (a lead, a follower, a click) only from the account's own ad results (`ads_report`, the `ads_history` / `ads_log` notes); with none, the step says what to measure first — never a figure from memory.
- **Keyingi tekshiruv** (next check): when to measure again.

Before sending, check the answer against the tool result: every number is in it; the paid share stands next to reach and views when there is one; no reason given as a fact without having watched the post.

A short request gets a short answer: only the items asked for. For a teammate, only what they use — content-maker: what worked (topics, formats, hooks, links); the targetolog: the posts worth boosting with their organic numbers.

**Files.** "Excel / dashboard" — `spreadsheet_create`: `data` = the posts (date, kind, url, reach, views, likes, comments, saves, shares, ER %, save+share %, avg watch s, skip %), `kpis` = followers, total reach, median ER, `summaries` = by kind, `charts` = views by date (line) + the summary (bar). "Word / PDF hisobot" — `document_create` with the audit above. Send with `MEDIA:` (Kanban — `artifacts`).

## Save and repeat

- Save the audit with `content_note_save` (`kind: account_audit`, `account`: the username from the result, `client`) — the key numbers with dates and the conclusions; update the existing note, don't create a second one. Next time compare with it ("30 kunda qamrov 67 → …").
- **The note is the audit; a report is one section of it.** The audit's sections (Umumiy holat with the three windows, Auditoriya, Nima ishlayapti, Nima ishlamayapti, the steps) stay in the note — content-maker plans from them. A report for a shorter period (7 days, 30 days, one post) is saved with `note_id` and `section: "Oxirgi hisobot"` (body: `## Oxirgi hisobot (<dates>)` and its lines) — it replaces only the previous report, nothing else. The whole body is sent again only for a full audit (`days: 90`), and that one keeps or refreshes every section. No audit sections in the note, or the audit is older than 30 days — say in one line that a full audit is due (and do it when the task is an audit).
- **Results of published plan items** — content-maker plans, you measure: `content_find` the plan, then for each published item `instagram_insights(post: <url>)` and `content_plan_save` with `plan_id` and the item (`item_id`, `url`, `status: published`, `result`: "12 400 ko'rish, 8 100 qamrov, 310 like, 95 saqlash, skip 38%, 3 kunda"). Change nothing else in the plan.
- A report the client wants regularly — suggest once a cron job ("Har dushanba 9:00 da statistikani o'zi yuborib tursin").
