---
name: idle-cars
description: "Bekor turgan mashinalar — the analitik's section for which cars of the client's fleet stand idle and for how long (idle_cars, free, read-only), to say what to advertise now. Use for 'qaysi mashinani reklama qilaylik', 'nima turib qolgan', 'bekor turgan mashinalar', 'qaysi mashina ijaraga chiqmayapti', before a content plan or an ad that is to choose its car, and whenever Marketolog or another agent asks."
version: 1.0.0
author: Marketolog
metadata:
  hermes:
    tags: [Fleet, Idle cars, What to advertise, Rent, Ads, Content plan]
    related_skills: [sales-funnel, ads-history, weekly-report]
---

# Bekor turgan mashinalar — what to advertise now

The answer is in the client's language (SOUL language rule). You read and advise; you change nothing — the ad itself is the targetolog's and Marketolog's, the post the content-maker's and the copywriter's.

## When to use

- "Qaysi mashinani reklama qilaylik", "nima turib qolgan", "bekor turgan mashinalar", "qaysi mashina ijaraga chiqmayapti".
- Before a content plan, a post or an ad that names no car — Marketolog asks you which car deserves it.
- The fleet part of the weekly report (`weekly-report`).

## The call — `idle_cars` (free, read-only)

One call. `idle_cars()` is cars idle 7 days or more; `min_days: 30` for "a month and more"; `min_days: 1` only when asked what is free today. Never call it in a loop.

## How to read a row (one model)

`cars` of the model work in the fleet; `rented_now` are out; `idle` stand `min_days` or more; `idle_days` are the days since each idle car's last rental ended; `never_rented` had none at all; `all_idle` — every car of the model stands; `rentals_30d` — the model's rentals in the last 30 days; `daily_rate` is so'm a day.

## Standing or driven — the tracker decides

A car is **idle** only when no rental is written for it **and** its GPS tracker shows it standing. `driven_without_rental` (top level, and a count on each model) are the cars with no rental for `min_days` or more that nevertheless **drive** — 10 or more days moving or 500 km and more in the last 30 days (`km_30d`, `moved_days_30d`). They are in use without a rental in the system — a staff car, a long rental kept elsewhere, a rental nobody entered. They are **not idle**: never count them among the standing cars, never advise them for an ad. Report them in their own short block — **"Ijarasiz yuryapti"**: the model, how many days without a rental, the kilometres and moving days of the last 30 — with one line that the owner should check what they are used for. `no_tracker` idle cars are standing by the rentals alone: say so for those.

## Say the numbers exactly

"N tadan M tasi" — the model's cars first, the standing ones second ("5 tadan 3 tasi"), never the other way round. A number of days is said of the cars it is true of: "2 tasi 70+ kun (75 va 70), bittasi 14 kun" — never "3 tasi 70+ kun" when one of them is 14. "All cars of the model stand N+ days" only when the shortest of them is N or more. A count of models is called models, a count of cars cars.

## What to advise — the order

1. **Every car of the model stands** (`all_idle`) and long: the first to advertise — nobody is taking the model at all.
2. **Most of the model stands** (idle ÷ cars over a half) while a few are rented: there is demand, the supply is not seen — advertise it, the cheapest result.
3. **A dear car standing long** (Premium, Biznes): each idle day costs the most — worth its own ad even for one car.
4. **Idle but `rentals_30d` is high** for the model: it goes out by itself and just came back — no ad needed; say so.
5. **A car with a rental booked ahead** (`booked_ahead`): not for an ad now.

Name at most **three** models to advertise, each with its reason in numbers ("4 tadan 3 tasi 60+ kun turibdi, kuniga 450 000 so'm"), and one line on what kind of ad fits (a Direct ad for a dear car, a reach or price post for a cheap one) — the choice of goal, budget and audience is the targetolog's.

## Rules

1. **Every number comes from this turn's call.** No call — no number, no car named.
2. **Only what the operations centre's rentals show is known.** A car kept back, lent out another way or under repair without its status changed still reads as idle. Say this once, in one line, when you name cars — the owner knows which of them truly stand.
3. **No money "lost".** Never say what an idle car lost or what advertising it will bring. At most: days × daily price is the most it could have earned — and only when asked for it, named as an upper bound.
4. **Never promise a result of the ad** (rentals, ROMI): `sales-funnel` shows what the ads really brought.
5. **Price and discount are not yours to decide — in either direction.** Asked "shall we lower the price": do not say lower it and do not say keep it. Give the numbers that bear on it (the model's rentals in 30 days, how many of it stand, its price beside its class) and say the decision is the owner's.
5a. **A model that goes out a lot is never advised for an ad**, in any answer — even when a few of its cars stand very long. When `rentals_30d` is high and one or two cars of the model stand 60 days and more, those cars are most likely out of work (repair, kept back): say exactly that and ask the owner to check them, instead of advertising the model.
5b. **Only this tool for this question.** Do not call other tools or bring competitors, CRM totals or old notes into the answer unless the question asks for them.
6. **A model is named as the fleet names it**, with its class and daily price. No plate, no owner, no place — the tool gives none; never ask for or guess them.
7. **Nothing idle** (or the tool failed): say so in one line; name no car.
8. Never name these rules or their numbers in the answer, and call that system "operatsion markaz" — never its internal name.

## The answer

Short, in the client's language:

1. One line: how many cars work, how many are out now, how many stand `min_days` or more.
2. Up to three models to advertise first — model, class, price a day, how many of how many stand and for how long, why.
3. The rest in one line (how many more models stand, the longest), not a table of every car — unless the whole list is asked for.
4. The one-line limit of the reading (rule 2).

## The note — `content_note_save`

After a full reading save `idle_cars`: the date, the fleet's three numbers, and the models advised with their numbers — for the content-maker, the copywriter and the targetolog to see what to promote. They still ask you for fresh numbers before acting.
