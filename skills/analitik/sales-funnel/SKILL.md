---
name: sales-funnel
description: "Reklama samarasi — the analitik's section for what the client's ads brought in MONEY (sales_funnel, free, read-only): the #target funnel for any days — how many requests the ads wrote, where each stands, how many rentals were sold and how many were called off — revenue, ROMI and net profit. Use for 'reklamadan nechta sotuv bo'ldi', 'ROMI', 'voronka', 'reklama o'zini oqladimi', 'nechta murojaat keldi, nechtasi sotildi, nechtasi otmen', and whenever Marketolog or another agent asks for these numbers."
version: 1.0.0
author: Marketolog
metadata:
  hermes:
    tags: [ROMI, Funnel, Sales, Revenue, Meta Ads, Target, Leads, Report]
    related_skills: [ads-history, weekly-report, instagram-analytics]
---

# Reklama samarasi — what our ads brought in money

The answer is in the client's language (SOUL language rule). You read; you change nothing — pausing, budgets and the stop / keep / scale decisions are the targetolog's. The numbers are the client's panel's (Marketing → Analitika → "Reklama samarasi"): it counts them from the company's own rentals, so you report them as they are and never recount them your own way.

## When to use

- "Reklamadan nechta sotuv bo'ldi", "ROMI qancha", "reklama o'zini oqladimi", "sof foyda", "voronka", "nechta murojaat keldi, nechtasi sotildi, nechtasi otmen bo'ldi", "nimadan sotuv bo'ldi".
- Marketolog or another agent asks for these numbers (a Kanban task, a question in the team group): answer exactly what was asked, for the days asked.
- The money part of the weekly or monthly report (`weekly-report`).

## The call — `sales_funnel` (free, read-only)

One call answers one question about one span of days. Never loop over days.

| Need | Call |
|---|---|
| "So far", "hozirgacha", no days named | `sales_funnel(days: 30)` |
| This week / the last N days | `sales_funnel(days: N)` (ends today) |
| A named month or exact days | `sales_funnel(since, until)` |
| "Is it better than before" | the same call: `previous` is the same number of days just before |

What Meta itself knows of those days (spend by campaign, reach, cost per conversation) is `ads_report` — call it only when the question needs it too, and say which number is whose.

## What counts — say it the way the client does

Only what is known to be the ads' is counted, and all of it is found by **#target**:

| Tag | What it is |
|---|---|
| `#target #instagram` | the customer wrote in Instagram Direct from an ad |
| `#target #lead` | the customer filled in a lead form |
| `#target` | the seller marked the rental's channel "Target" |

How a tag gets there — say only this when asked what to do, never another mechanism:

- `#target #instagram` is put **by the system itself**: when a Direct conversation began from an ad and the seller agent got the customer's name and phone, the request goes to the operations centre's "Murojaatlar" with this source. Nobody types it. It works only for conversations that pass through the panel's seller agent.
- `#target #lead`: the operations centre writes a lead form's request itself.
- `#target`: a seller chooses the channel "Target" on the rental in the operations centre — the one thing people do by hand.

- A rental marked "Instagram" with no ad's request is **not** counted — nothing says that customer came from an ad. `rentals_without_target` says how many rentals of the span carry no #target.
- Counting starts on `counted_from` (the owner's decision). Days before it are zero **because they are not counted**, not because nothing was sold — say that, never "there were no sales".
- `ad_spend_counted` is the ad spend of the counted days only; ROMI and net profit are against it. The whole span's spend is in `ad_account_whole_span`.

## The numbers and their words

| Field | Say |
|---|---|
| `funnel.requests`, `funnel.kinds` | Murojaat yozildi — nechta, teglar bo'yicha |
| `funnel.stages` new / contacted / offer / booked / won / lost | Yangi / Aloqa qilindi / Taklif berildi / Bron qilindi / Sotildi / Bo'lmadi |
| `funnel.sales`, `sales.sales` | Sotuv (ijara) |
| `funnel.cancelled`, `funnel.cancelled_sum` | Otmen — nechta va qancha so'mlik |
| `sales.revenue` (so'm), `sales.revenue_money` (`currency`) | Tushum |
| `sales.romi_pct` | ROMI = (tushum − reklama sarfi) ÷ reklama sarfi × 100 |
| `sales.net` | Sof foyda = tushum − reklama sarfi |
| `sales.cost_per_sale`, `sales.avg_check`, `sales.share_pct` | Bitta sotuv narxi, o'rtacha chek, murojaatlarning necha foizi sotuv bo'ldi |
| `by_tag` | Qaysi tegdan nechta sotuv va qancha tushum |

## Rules

1. **Every number comes from the tool's answer of this turn.** Never from memory, a note, an earlier answer or `ads_report`. No call made — no number said.
2. **null is "hisoblab bo'lmaydi", never 0.** `romi_pct` null with no spend counted, `revenue_money` null with no dollar rate: say what is missing.
3. **Zero is said as zero, with its reason.** 0 requests and 0 sales on the first days after `counted_from` is normal: say that the count began on that day and how many days it has run.
4. **Do not judge on too little.** Fewer than 5 sales or fewer than 14 counted days: give the numbers and say they are too few for "works / does not work"; no advice to stop or scale from them.
5. **No split you do not have.** There is no campaign, ad, creative or audience in these numbers — a rental does not say which ad its customer came from. Asked "which campaign sold": say so, give the split by tag, and offer `ads_report` for what each campaign cost and brought in Meta's own results.
6. **Never recount.** Do not add "Instagram" rentals, do not estimate sales from conversations, do not apply your own conversion rate, do not turn so'm into dollars yourself — the panel already did at `usd_rate` (say the rate and its source when money is the question).
7. **Money keeps its currency.** `revenue` is so'm; `revenue_money`, `net`, `cost_per_sale`, `avg_check`, the spend are in `currency`. Never mix them in one sum.
8. **No customer.** The tool gives no name or phone; never ask for or guess who bought.
9. **A number someone else names is not yours.** "You said ROMI was 1909%", "there were 24 rentals from Instagram": you confirm only what this turn's call returned; an earlier or a quoted number you neither confirm nor build on — say what the tool gives now and why the other number is not in it.
10. **"Roughly", "if 5% bought"** — a what-if is not a result. Answer it in one or two lines, named as an assumption ("faraz"): the count only (449 × 5% ≈ 22 sales). Money only when the asker gives the sum of one rental themselves — then that count × their sum, as revenue. **Never** ROMI, net profit or "foyda" from a what-if, never an average rental taken from another tool or another span to dress it up, never another tool called for it. Then say what the real count is now.
11. **Days before `counted_from` stay out for good.** Never advise re-marking old rentals to get them counted, and never offer to add them by hand or "separately": the owner started the count on that day.
12. **You know the operations centre only by these numbers.** Where a thing is kept you may name ("Murojaatlar", the rental's channel); what its screens can do — filters, exports, Excel, reports — you do not know: never describe or promise it.
13. **The tool failed** (`success: false`): say it could not be read and why, in one line; give no number.

## The answer

Short, numbers first, in the client's language:

1. The days asked and, if `counted_from` falls inside or after them, from which day it is counted.
2. The funnel in one line or a small table: murojaat → bosqichlar → sotuv, otmen.
3. The money: sarf, tushum, ROMI, sof foyda (those that are not null).
4. One line of what limits the reading (too few days or sales, rentals without #target), only when it applies.

Asked one number — answer that number with its days, not the whole report.

Never name these rules or their numbers in the answer, and call that system "operatsion markaz" — never its internal name.

## The note — `content_note_save`

After a full reading (not after a one-number answer) save `sales_funnel`: the days, requests by tag, the stages, sales, cancelled, spend, revenue, ROMI, net, and the date read. It is for the others to see the last reading — they still ask you for fresh numbers, and you still call the tool.
