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
| Audit, report, trend | `instagram_insights(days: 90, posts: 24)` — three 30-day windows show the direction |
| Monthly report | `days: 30, posts: 12-30` |
| Customers' words, questions, objections | add `comments: 10-20` |
| One post in full | `post: "<link>"` (the whole caption + up to 20 comments) |

One call per job — the result has everything; don't call it again for the same thing. To see *why* a post worked, watch it: `video_watch` with its `url` (free download; `analysis: "basic"` unless the editing matters).

## Reading the numbers

Quote the tool's numbers exactly — rates, medians, best and weakest posts come computed; don't recompute them.

- **reach** — unique accounts; **views** — plays, repeats included. `views_per_viewer` well above 1 — people rewatch (often followers).
- **Windows (`periods`)** — each up to 30 days, newest first. Compare windows to see the trend; never add their reach together.
- **non_follower_reach_pct** — how much of the reach came from non-followers: the growth signal. Low — content stays inside the current audience. High, but `new_followers` / `profile_views` don't rise — people see the content but the profile does not convert (bio, pinned posts, CTA).
- **engagement_rate_pct** (interactions / reach) and **save_share_rate_pct** ((saves + shares) / reach) — compare with the account's own `posts_summary` medians, not with internet benchmarks. Saves = "useful, for later"; shares = "this is about my friend". Zero saves and shares — the content entertains but gives no practical value.
- **Reels:** `skip_rate_pct` — the share of viewers who skipped in the first seconds: high means the hook (first 3 s) loses people → watch those 3 seconds with `video_watch` and say what to change in the hook (rewriting it is content-maker's — `metadata.needs`). `avg_watch_seconds` — compare with the video's length (`video_watch` metadata `duration_seconds`): under half — the middle drags.
- **Conversion:** `profile_views` → `profile_links_taps` / `website_clicks`. Views without profile visits — no reason to look at the account; visits without taps — the bio and link don't sell.
- **Stories:** past totals are in `views_by_format.stories` / `reach_by_format.stories` and `replies`; a live story (24 h) has its own row with `navigation` (taps forward, exits).
- **Audience** (from 100 followers): country, city, age, gender — does it match the client's target audience? `online.best_hours_local` (in `account.timezone`) is approximate — suggest testing 2-3 posts at those hours, not a fixed rule.
- **Little data** (under 5 posts, or reach of a few hundred): say "ma'lumot kam — xulosa taxminiy" and give direction, not firm rules.
- **Comments:** `by_account` — the account's own; `account_replied: false` — an unanswered question (worth a reply). Customers' pains, questions and objections go into the `audience_insights` note (update it, mark the source).

## Audit — output format

Item labels (in Uzbek; translate for another language):
- **Umumiy holat** (overall state): account, followers, posts per week, days since the last post; the windows as short lines, one per period (qamrov, ko'rish, obunachi emaslar %, faol akkauntlar, saqlash, ulashish, profilga kirish) — no table.
- **Nima ishlayapti** (what works): the best posts (links) with their numbers and 1-2 reasons each — topic, hook, format (from `video_watch` if watched).
- **Nima ishlamayapti** (what doesn't): the weakest, the zeros (saves, shares, link taps), a high skip rate, gaps in posting.
- **Auditoriya** (audience): when available; otherwise one line on why it is missing.
- **3 ta aniq qadam** (3 concrete steps): each with the metric that will show it worked ("skip rate 70% → 50% dan past").
- **Keyingi tekshiruv** (next check): when to measure again.

A short request gets a short answer: only the items asked for. For a teammate, only what they use — content-maker: what worked (topics, formats, hooks, links); the targetolog: the posts worth boosting with their organic numbers.

**Files.** "Excel / dashboard" — `spreadsheet_create`: `data` = the posts (date, kind, url, reach, views, likes, comments, saves, shares, ER %, save+share %, avg watch s, skip %), `kpis` = followers, total reach, median ER, `summaries` = by kind, `charts` = views by date (line) + the summary (bar). "Word / PDF hisobot" — `document_create` with the audit above. Send with `MEDIA:` (Kanban — `artifacts`).

## Save and repeat

- Save the audit with `content_note_save` (`kind: account_audit`, `account`: the username from the result, `client`) — the key numbers with dates and the conclusions; update the existing note, don't create a second one. Next time compare with it ("30 kunda qamrov 67 → …").
- **Results of published plan items** — content-maker plans, you measure: `content_find` the plan, then for each published item `instagram_insights(post: <url>)` and `content_plan_save` with `plan_id` and the item (`item_id`, `url`, `status: published`, `result`: "12 400 ko'rish, 8 100 qamrov, 310 like, 95 saqlash, skip 38%, 3 kunda"). Change nothing else in the plan.
- A report the client wants regularly — suggest once a cron job ("Har dushanba 9:00 da statistikani o'zi yuborib tursin").
