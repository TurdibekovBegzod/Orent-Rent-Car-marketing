---
name: weekly-report
description: "The weekly (or monthly) team report — one answer from the analitik's sections: the own Instagram account this week against the last, what changed at the competitors, how the ads did, and 3 actions with owners. Often run by cron."
version: 1.0.0
author: Marketolog
metadata:
  hermes:
    tags: [Report, Weekly, Instagram, Competitor, Ads, Dashboard]
    related_skills: [instagram-analytics, competitor-analysis, ads-history]
---

# The weekly team report

One short report that puts the sections together — each part follows its own section's skill; this one decides how much of each and the order. In the client's language (SOUL language rule); from cron, start with a **"Taxminlar:"** line.

## The parts

1. **Instagram** (`instagram-analytics`) — `instagram_insights(days: 14, posts: 12)`: this week against the previous one (the two windows), the best and the weakest post of the week with links and why. Monthly report — `days: 60, posts: 30`.
2. **Raqobatchilar** (`competitor-analysis`) — what is new since the last dated section of the `competitor` note. `instagram_discovery` is free — use it for the competitors' latest posts; a new paid call (Apify `instagram_*`, `meta_ads`) only when the task or the cron job names it — then one call per competitor with a small `limit`; otherwise only the note, and say how old it is.
3. **Reklama** (`ads-history`) — `ads_report(days: 7)` (free, compares with the week before): spend, results and cost per result by goal, the change; the targetolog's verdicts from its `ads_log` note, quoted with their date. Never your own stop / keep / scale verdicts — those are the targetolog's. Not connected → one line.
4. **Shu hafta 3 ta ish** — each with its owner (content-maker, copywriter, designer, targetolog, the client) and the number that will show it worked.
5. **Keyingi hisobot** — the date.

A part with no data is one line, not a section. The whole report fits on a phone screen or two: short lines, no tables — numbers as "Qamrov: 63 → 80" (o'tgan hafta → bu hafta).

## Save

- The week's Instagram numbers — a dated line in the `account_audit` note; the ads numbers — a dated line in the `ads_history` note; competitor findings — a dated section in the `competitor` note. Next week compares with them.
- A file asked for ("PDF", "Excel dashboard") — `document_create` / `spreadsheet_create`; deliver with `MEDIA:` (Kanban — `artifacts`).
- Asked once and not yet automated — suggest a cron job once ("Har dushanba 9:00 da o'zi yuborib tursin").
