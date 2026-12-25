---
name: ads-history
description: "Target history — the analitik's section for the client's own Meta ad account over time (ads_report, free, read-only): what ran, results and cost per result by month, which goal, creative, audience and placement worked best, trends and lessons for the next campaigns; saved to the ads_history note. Decisions on running ads stay with the targetolog."
version: 1.0.0
author: Marketolog
metadata:
  hermes:
    tags: [Meta Ads, History, Trend, Cost per result, Creative, Audience, Report]
    related_skills: [weekly-report, instagram-analytics, competitor-analysis]
---

# Target history — what our ads did over time

The answer is in the client's language (SOUL language rule). You read the account; you never change it — pausing, boosting, budgets and the stop / keep / scale decisions on running ads are the targetolog's (`ads-analysis`). Your job is the longer view: what worked over the months and what the next campaigns should learn from it.

## When to use

- "Reklamalarimiz tarixi", "oxirgi 3 oyda reklama qanday ishladi", "qaysi reklamamiz eng yaxshi bo'lgan", "natija narxi qanday o'zgargan".
- Before planning a new campaign (the targetolog's `ads-launch`, the copywriter's ads): which goal, creative type, audience and placement brought the cheapest results before.
- The ads part of the weekly or monthly report.

## Calls — `ads_report` (free, read-only, Meta limits how often)

Plan the calls; never loop.
| Need | Call |
|---|---|
| The last 1-3 months, month by month | `ads_report(since, until)` per month (`level: "campaign"`, `compare: false`, `include_paused: true`) — at most 3 calls |
| Which creatives worked | one call at `level: "ad"` over the whole period, `include_paused: true`, `limit: 30` |
| Which audience / placement | one call with `breakdown: "age_gender"` or `"placement"` (or `"region"`) over the whole period |
| A short trend | `days: 30` (it compares with the 30 days before) |
| When to run an ad, until what hour | one call with `breakdown: "hour"`, `days: 90` (`include_paused: true`) — `breakdown.hours` |

### The hours — when the ads bring people

`breakdown.hours` (the ad account's time zone): `busiest_hours` hold `busiest_share_pct` of the people the ads brought (leads and Direct conversations), `first_to_last_busy` is the span from the first to the last of them, `dead_hours` spent with nobody coming or at over twice the usual cost. Say it as it is: "odamlarning 62% i 11:00–23:00 orasida yozgan; 02:00–07:00 da pul ketgan, hech kim yozmagan". Fewer than 30 people → say the hours cannot be chosen yet, never guess them. You name the hours; whether to schedule the ad by them (it needs a lifetime budget) is the targetolog's. Save the hours in the `ads_history` note under **"Reklama soatlari <sana>"** — the content plan reads them from there.
`ads_report` covers up to 90 days per call; for older months use `since/until`. `connected: false` → first line "Meta reklama kabineti ulanmagan" and what it gives; then work from the targetolog's `ads_log` note and what the client sent (an Ads Manager export → `document_read`).

## Reading it

- Quote the tool's numbers as they come (spend, results, cost per result, CTR, CPM, frequency) — don't recompute them; months are compared, never added into one cost per result.
- Compare like with like: results are counted by the optimization goal (Direct conversations, profile visits, engagement, leads) — never put a cost per conversation next to a cost per engagement as if they were the same.
- The target cost per result (TCPR), when the targetolog's `ads_log` or the client gave one, is the line every month is measured against; none — compare months with each other.
- Little data (a few results a month) — "ma'lumot kam — xulosa taxminiy".
- Meta counts results with its default attribution (7-day click / 1-day view) — Meta's numbers are usually higher than real sales; say so once.

## The answer

Item labels (in Uzbek; translate for another language):
- **Davrlar** — one line per month, one goal at a time: "Sentabr: sarf $60, 10 ta suhbat, bittasi $4.20; CTR 1,1% (ko'rganlardan bosganlar)" — no table.
- **Nima ishlagan** — the best campaigns / ads by cost per result, with what they were (goal, creative type, post, audience) and their numbers.
- **Nima ishlamagan** — money spent with few or no results, rising costs, fatigue that repeated.
- **Saboqlar** — 3 lessons for the next campaigns (goal, creative, audience, budget) — each with the numbers behind it.
- **3 ta aniq qadam** — each with its owner (the targetolog for the account, the copywriter / designer for new creatives) — and **Keyingi tekshiruv**.

## Save and hand off

- The `ads_history` note (`content_note_save`, `kind: ads_history`, title "Reklama tarixi: <client>") — the monthly lines and the lessons, with dates; update the same note, next time add the new month and compare.
- The targetolog's `ads_log` stays theirs — read it, never edit it.
- Kanban: the full answer in `metadata.text`; the lessons also in `metadata.decisions`; a change to running ads → `metadata.needs` (owner `targetolog`), new creatives → `copywriter` / `designer`.
