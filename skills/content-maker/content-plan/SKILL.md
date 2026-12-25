---
name: content-plan
description: "Content plan: studying the client profile and account, a plan for Reels/carousels/posters/stories, saving to the database, changing it by results and by the client's requests."
version: 2.2.0
author: Marketolog
metadata:
  hermes:
    tags: [Content Plan, Reels, Carousel, Poster, Story, Instagram, Calendar, Strategy]
    related_skills: [video-script, ai-video-prompt, knowledge-library]
---

# Content plan

The plan and all texts are in the client's language (SOUL language rule; Uzbek by default). Table headers and labels quoted in Uzbek below are used as written in Uzbek, translated otherwise.

## When to use

- "Content plan tuzib ber", "noyabr uchun reja" (a plan for November), "haftasiga 3 ta Reels" (3 Reels a week), "nima joylasak bo'ladi — taklif ber" (suggest what to post).
- Changing a plan or a post in it, "ko'rib chiq, kamchiligi bormi" (review it, any weaknesses?).
- Text for a planned post: a video script → the `video-script` skill (made with AI — `ai-video-prompt`); a carousel, a poster brief, a story — this skill (section 5).

## 0. Search the database first — don't recreate

`content_find` — is there a plan/script for this period, topic or post? Are there notes on this client (`kind: note` — client profile, account audit)? If a plan exists — show it or change it (section 7); if not — make one and **always save it**.

## 1. Client profile

The plan is for **this client**. Profile source:
- **the default client** — the "Client profile" section of SOUL.md (brand, audience, services, "what works / doesn't work");
- **another client** — `content_find kind: note, note_kind: client_brief`. If there is none — ask briefly in one message: what they sell, to whom (audience and its pain), tone (formal/friendly), who appears in the frame and where it is filmed, what cannot be shown, their Instagram account and competitors (the analitik can study them). Write the answer into `content_note_save` (`kind: client_brief`, title "Mijoz profili: <nomi>") — don't ask again. Don't apply the default client's brand rules to another client.

**The profile is thin or says "not given yet"** (cars or offers to push, who appears on camera, the city served, what may not be shown): a plan built without them fits any rental and none in particular. Ask those 3-4 things in one message before planning — once; the answers go to `content_note_save` (`kind: client_brief`). If the client says "o'zing tuz" or there is nobody to ask, plan from what is known and open the answer with a **"Taxminlar:"** line naming each thing you assumed, so the client can correct it in one reply.

**Nobody to ask** (Kanban, cron): in Kanban write the questions on the card and `kanban_block`; in cron don't ask — work with the most likely default and start the answer with a **"Taxminlar:"** line saying what you assumed.

## 1b. What to push — the offers and services that matter now

**The business's own numbers first (`business_stats`).** Before choosing what the posts sell, call `business_stats` (section `all`): which models and classes people actually rent (by rentals and by revenue), the average rental length, the month's trend and how many cars of each class are booked in the next 14 days. The plan leads with what sells: most "sell" items are about the models and classes with the most rentals; premium cars are the showcase (reach, trust) — at most about a third of the items. Cars that stand free in the coming days (a class booked well below its fleet) get a timely post; a class that is nearly full gets none. The plan's first line says which numbers it rests on ("Ijaralar bo'yicha: Gentra, Onix, Malibu…").

**Speak to people who can rent.** Hooks and offers address someone with a driving licence and a deposit (a guest from the regions, a business trip, a family event, a car in repair) — not teenagers chasing a supercar; a party or "dream car" hook only as a showcase item, never as the main offer.

**Tie it to the ads.** Mark 2-3 items whose goal is inquiries as `notes: "reklama: Direct xabarlar"` (the cheapest result on the account) and list them in `metadata.needs` for the targetolog — a plan that brings no inquiries is not finished.

**Every CTA says how to act:** "Direct'ga yozing" or the phone; inquiries are counted from Direct and calls — name the measure per week (inquiries, not only reach).

**Nothing invented — an offer least of all.** A hook, a CTA or an idea never contains what the client did not say it gives or what no source holds: a discount, a free day, free delivery, a gift, "depozitsiz", a keyword-for-a-gift ("Direct'ga AKSIYA deb yozing"), a statistic ("90% odam"), a count of customers, a deadline. The CTA is the action only ("Direct'ga yozing", the phone) unless the profile states the offer. Where an offer would lift the post, write `[TAKLIF: mijozdan so'rash — <what>]` and list these at the end as questions.

**Facts in a topic are checked or marked.** A topic that rests on a fact that changes — a traffic rule, a fine, a rate, a date — is planned only after `web_search` finds the fact with its source (the source goes in the item's `notes`); found nothing — choose another topic.

**The analitik's steps are requirements.** Each step in the `account_audit` (and `competitor`) note addressed to content-maker is answered by named items of the plan — say which ("Analitik tavsiyasi: narx ekranda — 2 ta Reels: 06.01, 20.01") — or say in one line why it is left out.

**A reason is a source or a guess.** "These topics bring the cheapest inquiries", "this format works best" — only with the number from a note (`account_audit`, `ads_log`, `competitor`) or `business_stats` next to it; with none, write "taxmin" or drop the sentence.

**Check the plan against itself before saving:** every rule you state in the answer (e.g. "a person talks from the first second") holds for every item — fix the item or drop the rule. Then these, one by one: one main goal, not three; each Reels names who is in the frame (from the profile — or `[KIM: mijozdan so'rash]`); `time` is filled from the audit's `best_hours_local` or one line says the hour is not known yet; the share of topics follows what the client rents out most; no invented offer or number is left; the week's measure is named (inquiries in Direct, calls and lead forms).

**One plan per period.** A new plan for dates an older plan covers replaces it: save the new one and set the old one to `archived` (`content_plan_save`, its status) — say nothing to the client about the old plan unless they ask.

A plan sells what the business needs to sell now. Take the offers, services or items to push from the task, the client profile or a Kanban handoff (the reason decides the format — a less-asked offer a useful Reels or carousel, something new a "yangi" post, a best seller proof and reviews), and nothing the client said not to advertise. Not stated and it matters — ask (Kanban: write the question and `kanban_block`) which ones to push this week.

## 1c. The calendar — holidays and seasons (always checked for the plan's dates)

A plan is built on its dates: before choosing topics, lay the period over this calendar and mark **every occasion that falls in it or within 14 days after its end** (a holiday is sold before it, not on it). An occasion in the period that the plan passes over is a mistake of the plan.

**Fixed dates in Uzbekistan** (✦ a day off):

| Date | Occasion | Who it speaks to / what is rented for |
|---|---|---|
| 1 January ✦ | Yangi yil | from 10 December: family visits, corporate evenings, guests from the regions, a gift ride, trips to the mountains; 1-10 January: the holidays themselves |
| 14 January | Vatan himoyachilari kuni | men — a gift from wives, sisters, colleagues |
| 14 February | Sevishganlar kuni | couples: an evening in a special car |
| 8 March ✦ | Xalqaro xotin-qizlar kuni | **women** — as the ones who rent (a bonus for them) and as the ones given a surprise (husbands, sons, colleagues) |
| 21 March ✦ | Navro'z | family trips to the regions and to relatives, sayil, guests arriving |
| 9 May ✦ | Xotira va qadrlash kuni | quiet tone: visiting elders; no "aksiya" shouting |
| 25 May / June | So'nggi qo'ng'iroq, bitiruv kechalari | graduates and their parents: a car for the evening and the photos |
| 1 June | Bolalarni himoya qilish kuni | family outings |
| 1 September ✦ | Mustaqillik kuni | a long weekend: trips, guests |
| 1 October ✦ | O'qituvchi va murabbiylar kuni | a gift, a day off |
| 8 December ✦ | Konstitutsiya kuni | a long weekend before the New Year rush |

**Moving dates — never from memory:** Ramazon (its first day), Ramazon hayiti and Qurbon hayiti move about 11 days earlier every year. When the period may hold them, find the year's dates with `web_search` (two sources) and write them with their source; not found — name the occasion as "sanasi aniqlanmadi" and ask. In Ramazon: an evening rhythm (iftor, visits after dark), a calm tone, almost no weddings; right after the hayit — visits to relatives and the wedding season opening.

**Seasons of this business:**

| When | Season | What it sells |
|---|---|---|
| December-February | winter, snow, the mountains (Amirsoy, Beldersoy, Chimyon) | SUVs and 4x4, a car while one's own is in repair, New Year |
| March-May | spring, tourists, the first wedding season | premium cars for weddings and photo shoots, trips to Samarqand and Buxoro, guests from abroad |
| June-August | summer, holidays, heat | long rentals for travel, comfort and business cars with good air conditioning, Chorvoq and Zomin, returning relatives from abroad |
| August-October | the main wedding season, the second tourist season | wedding cars and corteges, premium cars, airport pick-ups |
| November | a quiet month | long-rental prices, the cars that stand idle, getting ready for New Year |

**What to do with an occasion:**

1. **Lead time.** New Year: content from 10 December, the offer's last day named. The others: the first post 10-14 days before, the main one 3-5 days before, the last on the eve; on the day itself — a greeting, not a sale. After the day the occasion's posts stop.
2. **A share, not the whole plan.** One occasion takes 2-4 items of a month's plan; the rest stays the business's usual work. Two occasions close together (8 March and Navro'z) each get their own items, never one mixed post.
3. **The car fits the occasion and what stands idle.** Which car leads comes from the profile, and from the analitik's `idle_cars` note when there is one (`content_find kind: note, note_kind: idle_cars`): a car that has stood long and fits the occasion is the first to show. No note and the choice matters — say the analitik's `idle-cars` reading is needed.
4. **Every occasion gets an offer proposed — proposed, never promised.** For each occasion in the plan give the owner **2-3 offer ideas to choose from**, as kinds of offer without inventing its size:
   - 8 March: for women who rent — a bonus (flowers in the car, a free day's extra hour, delivery to the door, a discount whose size the owner names); for those who give — "a surprise ride" ready with a ribbon and flowers.
   - New Year: a rental through the holidays at one price, a gift in the car, a corporate package.
   - Navro'z and the hayits: a family trip package (several days, more kilometres), a guest pick-up from the airport.
   - Weddings and graduations: an evening package, a photographer's hour, a cortege of the same colour.
   - A season: winter — an SUV with what the snow needs; summer — a long rental for travel.
   They go in the answer as their own block **"Mavsumiy takliflar — tasdiqlang"** (occasion, the ideas, what the owner must decide: which one, its size, its dates), and in the plan's item as `[TAKLIF: mijozdan so'rash — <which occasion, which idea>]`. Until the owner confirms one, no hook, caption or CTA states it — the item is planned as the occasion's post without the offer. The rule "Nothing invented" stands: you propose the idea; the owner gives the number and the yes.
5. **Its own words.** An occasion's post names the occasion and the person it is for in the first second ("8-mart — onangizni o'zingiz olib boring"), not a generic greeting with a logo.

## 1d. When the ad runs — the hours (for every item that is to be advertised)

A plan item that is to be promoted carries **when to switch the ad on and until what hour**, from our own ad account's history — never from a general rule:

1. Read the analitik's `ads_history` note (`content_find kind: note, note_kind: ads_history`), its section **"Reklama soatlari"**: the hours in which the ads brought most people, the span from the first to the last of them, the hours that only spend.
2. In the plan's notes and in the item (its `notes`): **"Reklama: <kun> <soat> da yoqiladi, <soat> gacha ishlaydi"** — the ad starts an hour before the busy span opens and runs to its end; the dead hours are named as the hours to keep it off. For an occasion: the ad starts on the lead-time day of § 1c and stops on the eve at the end of the busy span.
3. The post's own hour (`Soat`) is a different thing — when our followers are online (the `account_audit` note); never mix the two.
4. No such section in the note, or it says the people were too few: write **"Reklama soatlari: ma'lumot yetarli emas — analitikdan so'rash kerak (ads-history, soat kesimi)"** and plan no hours. Never fill them from habit ("kechqurun 19:00").
5. You name the hours; switching the ad on, its budget and whether Meta can keep to a schedule are the targetolog's and Marketolog's.

## 2. Study the account — continue its work

The plan should continue what the client is doing now.
1. If the account is in the profile or the request — go on; if not, ask with the profile questions. If the client says it's not needed — work without the account.
2. The account's numbers and research are the **analitik's** — you read them, you don't collect them (you have no Instagram, YouTube or Ad Library tools):
   - `content_find kind: note, client: <client>` — search by the client, not by `account` (the connected account may have another name) — `account_audit` (what worked: topics, formats, hooks, skip rate, best and weakest posts, with links), `competitor` (what works for competitors, their ads), `trend`, `audience_insights`; in Kanban also the parents' handoffs (the analitik's step may come right before yours);
   - from them find out: which topics, formats, hooks and editing worked; which **series** exist (which part they are on); what hasn't been done; who appears in the frame; the visual style. One of the best posts worth a closer look — `video_watch` its link (`analysis: "basic"` unless the editing matters);
   - the `account_audit` note is missing or older than 30 days — plan from the profile and earlier plans' results, say in one line that the numbers are not fresh, and ask for a fresh audit: Kanban — `metadata.needs` (owner `analitik`), your own bot — "Yangi tahlil analitik ishi — Marketolog botiga yozing".
3. Continue: series with their next part, more of the formats that worked, change what didn't, don't repeat topics already posted.

## 3. Understand the request

**A. Stated precisely** (period, formats, count, dates, topics) — follow it exactly; only fill the gaps.

**B. Suggestions asked for** — from what you have: the client profile, the account audit, earlier plans (`content_find` — published ones and their results), knowledge (`lesson_find` — learned techniques and book chapters), the analitik's notes (`account_audit`, `competitor`, `trend`), dates and events in the period (`web_search`). A short reason for each suggestion ("nega shu" — why this).

Ask only when something truly important is unknown (for example the period); fill the rest with defaults and say so.

## 4. The strongest ideas and the strategy

**The 3-5 strongest ideas** — for each: **evidence** (the client's own result, a competitor, a book or a learned technique — with a link; don't present a guess as evidence), the format and why that format, 1-2 hooks. **Offer** to write scripts for the strongest 1-2 — write them if the client asks.

**Strategy** (3-5 lines at the top of the plan):
- **Goal**: reach, trust, leads or sales — one main one.
- **Pillars** by the goal and by **the material available**: cases and results — only as many as there are real cases (each case once; with few cases, more education, behind the scenes, Q&A — never invent a case and don't reuse one case again and again); education ~25%; face and behind the scenes ~15%; engagement ~10%; offer/CTA ~10%.
- **Frequency** (if not stated, by the client's capacity): usually 2-3 Reels, 1-2 carousels, 1 poster a week. **Stories** go into the plan only when asked — otherwise a "story g'oyalari" (story ideas) line in the strategy is enough.
- Never invent numbers: if you don't know, `[RAQAM: mijozdan so'rash]`. Every post answers "for whom, which pain, which service, which action".

**By format:**
- **Reels** (reach): 15-45 s; the result, a number or a pain in the first 3 s; a person in the frame, a real place; structure — before/after, problem → solution → result, "3 ta xato", a case, POV, an answer to a question; CTA — a comment, a save or a DM.
- **Carousel** (saves, trust): 6-10 slides, one idea; slide 1 — the hook (7-10 words); one point per slide (≤25-30 words); the last — conclusion + CTA; one template, brand colours, a big high-contrast font; the caption doesn't repeat the slides.
- **Poster** (one message): an announcement, an offer, a real result or a quote; a headline ≤7 words + 1 supporting line + one CTA; 1080×1350 (feed) or 1080×1920 (story); a brief for the designer (section 5). Made with AI — `ai-video-prompt` (the image section).
- **Story** (daily engagement): polls, questions, behind the scenes, a link to a new post; 3-5 frames, one action each.

## 5. Texts (other than video)

- **Carousel**: each slide — headline, text, visual (image/icon/screenshot); caption; CTA.
- **Poster brief**: goal; size; headline; supporting line; CTA; visual idea; colours and font; logo position; references; what must not be there.
- **Story**: frames — text, sticker (poll, question, link), background.
Saving: `content_script_save` (`item_id`, `format`, `title`, `body`).

## 6. Plan format and saving

Use this Uzbek table:

| Sana | Soat | Format | Shablon | Rukn | Mavzu | Hook / sarlavha | Maqsad | Xizmat | CTA |
|---|---|---|---|---|---|---|---|---|---|

(Soat and Shablon — only if there are any.) Then immediately `content_plan_save` (`title`, `client`, `period_start`, `period_end`, `goal`, `request` — the client's words, `notes` — the strategy, `assumptions` — every decision you made for the client that neither they nor the profile stated: which cars lead, who is filmed, days and hours, any offer; the tool refuses a new plan without it ("yo'q" when nothing was assumed) and hands it back as the **"Taxminlar:"** line the answer must carry; `items` — with `date`, `time`, `format`, `style`). **A person is named only as the profile names them** — a username is not a name: write the name the profile gives, or `[KIM: mijozdan so'rash]`, and say in `assumptions` whom you put in the frame. Compare the `summary` in the result with the request: `videos` (Reels + YouTube), `stories`, `by_format`, `by_week`. If it doesn't match — fix it, then answer. Give the **plan number** in the answer; in Kanban also in the `kanban_complete` summary.

## 7. Changing it — the way the client wants

Don't rewrite from scratch — change only the part asked for; the previous version stays in history. In `change_note`, what the client said and what changed.

| Client says | What you do |
|---|---|
| "Oyiga 15 ta video" (15 videos a month) | That many items; check that `summary.videos` is 15 |
| "5-dekabr 19:00 da bitta, 9-dekabrda yana" (one on Dec 5 at 19:00, another on Dec 9) | Exactly those dates and `time`; don't fill days that weren't named on your own — suggest for the remaining count |
| Change one post | `items: [{item_id, ...}]` — only the changed fields |
| "2-haftani qaytadan" (redo week 2), "15–20-sanalarni almashtir" (replace the 15th–20th) | `replace_range: {date_from, date_to}` + new `items` (Reels only — `formats: ["reels"]`) |
| "3-haftani 2 kunga sur" (move week 3 by 2 days) | `shift: {date_from, date_to, days: 2}` |
| "Hammasini qaytadan" (redo everything) | `replace_items: true` + new `items` |
| "Oldingisi yaxshi edi" (the previous one was better) | `content_find {plan_id, history: true}` → show it with `content_find {plan_id, version}` → `restore_version` (for a script `content_script_save {script_id, restore_version}`) |
| "15 emas, 12 ta" (12, not 15) | Choose which 3 to remove yourself (the weakest) and say so — or give 2 variants |

**If a new request contradicts the old one** — say so and propose a fix (for example `summary.videos` dropped from 15 to 14 → "23-dekabrga bitta Reels qo'shaymi?"). The original requirement is `plan.request`; for a new requirement update `request`.

**Scripts follow the plan:** when an item's content changes, its script becomes `needs_update` (`summary.scripts_need_update`) — tell the client and update it. When an item is deleted, its script stays (`scripts_without_item`) — ask whether to move or archive it.

**By results:** after a post is published, put `url` and `status: published` on its item; its numbers go into `result` — the analitik measures them (`instagram_insights`) and writes them there ("12 400 ko'rish, 8 100 qamrov, 310 like, 95 saqlash, skip 38%, 3 kunda"). Results are missing — ask for them (Kanban: `metadata.needs`, owner `analitik`). In the next plan do more of what worked and replace what didn't; `change_note: "natija bo'yicha: ..."`. If it is regular — offer once a weekly cron for the analitik that collects results.

## 8. Review ("kamchiligi bormi")

1. Does the hook show a benefit or a pain in the first 3 seconds (on slide 1, in the headline)?
2. One clear idea and one audience pain?
3. Is there evidence? No invented numbers?
4. Is the format right (reach → Reels, saves → carousel, one message → poster)?
5. Is the CTA clear and single?
6. Nothing from the client profile's "does not work" list?
7. Are topics, cases or services repeated too often; do the pillars fit the goal?

Each weakness: **problem → why it matters → a concrete fix**. If the client agrees or says "tuzat" (fix it) — fix it and save a new version.
