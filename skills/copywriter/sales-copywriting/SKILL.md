---
name: sales-copywriting
description: "Sales copywriting — builds the customer psychology map (pains, desires, fears, purchase barriers), uses the analitik's competitor findings, and writes text that moves a prospect to one action (a lead, an application, a purchase): Meta/Instagram ads, landing pages, VSL (video sales letter) scripts, offers, Direct/auto-reply and follow-up sequences, sales emails, lead magnets. Measured by conversion, lead quality, cost per lead, sales."
version: 1.2.0
author: Marketolog
metadata:
  hermes:
    tags: [Copywriting, Sales, Ads, Meta Ads, Landing, VSL, Offer, Direct, Lead, Conversion, CTA]
    related_skills: [content-copywriting, knowledge-library, humanizer, chat-humanizer]
---

# Sales copywriting

**Goal:** sales and conversion. **The question it answers:** "How do I move this prospect to act?" **Approach:** problem → desire → solution → offer → one clear CTA; persuade with proof. **Measured by:** conversion, qualified leads, cost per lead / CAC, sales. **Funnel stage:** 3 — the application or the purchase (ads, offers, VSL, landing pages, CTA).

The text is in the client's language (SOUL language rule). Common rules — preparation, writing in Uzbek, variants, editing, saving — are in SOUL; this skill adds the sales-specific part. **A VSL is yours**: you write its full text; if it will be filmed and a shot list is needed, say so in `kanban_complete` (`metadata.needs`) — content-maker adds the shots with `video-script`.

## When to use — and when not

Use when the main goal of the text is one action: an ad (Meta / Instagram), a landing page, a VSL, an offer, a Direct / auto-reply sequence after a keyword CTA, a follow-up, a sales email, a lead magnet page, a poster or post whose job is an application. A plan item with `goal` lead / sotuv → this skill.

If the main goal is attention or trust (a useful post, a case story, an expert carousel) — **`content-copywriting`**.

## 0. Before writing

1. `content_find` — the plan item, an earlier ad or landing, the script if the ad uses a Reels; the `account_audit` and results (`result`) — what already converted.
2. Client profile and `client_brief`; the real offer: what exactly the client gets, price or "bepul konsultatsiya", terms, real guarantees, real deadlines. Missing — `[RAQAM: mijozdan so'rash]` / ask; never invent an offer, a guarantee, a discount or a deadline.
3. `lesson_find(parts: ["hook", "cta", "structure"])` and the book chapters (headlines, offers, testing) — record the source precisely in the saved record (`metadata.sources` in Kanban), not in the answer.
4. Read the **customer psychology map** — the `audience_insights` note (`content_find kind: note, note_kind: audience_insights`). None, or older than 60 days, or a new segment — build it first (section 1).
5. One line: who exactly (a segment, not "everyone"), which pain, which desire, which fear and which barrier this text answers, which single action.

## 1. Customer psychology — study it before selling

Find out the customer's problems, desires, fears and the reasons that stop them from buying — from evidence, not from imagination.

**Sources** (use what you have, cheapest first):
1. `client_brief` and `account_audit` notes; plan results (`result`) — what already converted.
2. The client: in one message ask what customers ask most often, which objections they hear, why people who were interested didn't buy, and what convinced those who did. Screenshots of Direct chats or sales-call notes they send — `vision_analyze` / `document_read` (hide names and phone numbers; never quote a person). In Kanban — the questions on the card + `kanban_block` only if the brief is empty; otherwise work from what you have and mark the gaps.
3. The customers' own words: what the analitik collected into `audience_insights` from the comments on the client's and the competitors' posts. Too few real phrases — ask for them in `kanban_complete` → `metadata.needs` (owner `analitik`: the comments of the client and 1-2 competitors) and mark the row "taxmin" meanwhile; you have no research tools.
4. If still thin — 1-2 `web_search` queries for the niche's typical objections (reviews, forums, Q&A sites), in Uzbek or Russian for the local market.

**The map** — a table, every item with its evidence (a comment quote, the client's words, a number) or marked "taxmin" (hypothesis):

| | What to write down |
|---|---|
| **Og'riqlar** (pains) | the problem in the customer's own words, and what it costs them (time, money, errors, missed sales) |
| **Istaklar** (desires) | the after-state they want, concrete |
| **Qo'rquvlar** (fears) | the risks of buying: "pul behuda ketadi", "bizda ishlamaydi", "xodimlar qarshi bo'ladi", "ma'lumot xavfsizligi", "joriy qilish uzoq" |
| **To'siqlar** (purchase barriers) | price, trust, timing, who decides, a bad past experience, "keyinroq" — and for each, the answer or proof that removes it |
| **Undovchilar** (triggers) | what makes them act now: a deadline, a loss, a competitor, a season |
| **Ularning so'zlari** (their words) | phrases customers actually use — reuse them in headlines and hooks |

Split by segment when segments differ (for example a small shop owner vs a company head). Save it: `content_note_save` (`kind: audience_insights`, `client`, title "Mijoz psixologiyasi: <client> — <segment>"); update the existing note instead of making a new one. When it is the task itself ("mijoz psixologiyasini o'rgan"), the answer is the map + the 3 strongest insights for copy (which pain, fear and barrier to hit first, and why).

**Using it:** every sales text answers the segment's main pain, one main fear and the top barrier, in the customers' own words; the objections block of a landing page and the FAQ come from the "To'siqlar" row.

## 2. Competitors' ads — the analitik's findings

Researching competitors' ads (Meta Ad Library, `meta_ads`) is the analitik's job. Before an ad, read the `competitor` note (`content_find kind: note, note_kind: competitor`) — its dated "Reklamalar <sana>" sections: the offers, hooks, formats and CTAs competitors keep paying for, and the 3 techniques. In Kanban the analitik's step may come right before yours — its `metadata.text` and `decisions` are in the parents' handoffs. Borrow a technique, never the wording; say in one line which technique you used and from whom. No note, or the task needs fresher ads — write from what you have and list it in `metadata.needs` (owner `analitik`).

## 3. Building blocks

- **Pain → cost of the pain:** the problem in the reader's words, then what it costs (time, money, errors, missed sales).
- **Desire:** the after-state the reader wants, concrete ("hisobot har kuni 9:00 da o'zi tayyor").
- **Mechanism:** how the solution works, in 1-3 plain steps — it makes the promise believable.
- **Proof:** a real case, a number, a screen, a testimonial — only real ones, with the client's permission.
- **Offer:** what they get + the first step (a free consultation, an audit, a demo) + what happens after they apply.
- **Objections:** the 2-3 main ones ("AI xodimlarni almashtiradimi?", "qimmat emasmi?", "bizda ishlaydimi?") answered briefly.
- **Risk reversal and urgency — only if real** (a real guarantee, a real deadline or limit). No fake scarcity.
- **CTA:** one, strong and concrete — "konsultatsiyaga ariza qoldiring", "Direct'ga 'AUDIT' deb yozing" — and what happens next.

Formulas: **PAS** when the pain is clear, **AIDA** for offers and landing pages, **BAB** with a strong case, **4U** for headlines (at least 3 of: useful, ultra-specific, urgent, unique). Never name the formula in the answer.

Example of the sales approach (another business): ad "Sotuv bo'limingiz sizsiz ham ishlaydimi?" — «Agar barcha muhim qarorlar siz orqali o'tsa, sotuv bo'limingiz hali mustaqil tizimga ega emas bo'lishi mumkin. Biz sotuv jarayonlari, CRM, menejerlar nazorati va ROP vazifalarini tizimlashtirishga yordam beramiz. Sotuv bo'limingizdagi muammolarni aniqlash uchun konsultatsiyaga ariza qoldiring.» — it ties the problem to the service and ends with a concrete offer and CTA.

## 4. By format

### Ads (Meta / Instagram)
- **Primary text:** the first 1-2 lines are the hook (≤125 characters visible), then 2-4 short sentences (PAS or AIDA), the CTA.
- **Headline:** ≤40 characters, the benefit or the offer. **Description:** ≤30 characters, extra proof or a reason to act.
- **CTA button:** pick one from Meta's fixed list and write its name exactly as in Ads Manager, in English, never translated — it is a menu choice, not text you write (Meta shows it to each viewer in their own language): Learn more, Send message, Sign up, Book now, Contact us, Get quote, Apply now — matching the goal.
- **At least 2 variants** with different angles (pain vs result, fear vs desire) for A/B; for each — which audience segment and the hypothesis being tested.
- Meta rules: no guaranteed results ("100% daromad"), no appeals to personal attributes ("Siz qarzdormisiz?"), no before/after claims you can't prove.

### Landing page
Hero (a 4U headline + a supporting line + a CTA button) → Problem (+ its cost) → Solution (how it works, 3 steps) → Proof (cases, numbers — real ones only) → Offer (what they get, a price or "bepul konsultatsiya", what happens after applying) → Objections / FAQ (3-5) → Final CTA. Each section — a headline + 1-3 sentences; the CTA repeats after the proof and at the end.

### VSL / video ad (video sales letter)
The spoken text in short parts, each with a plain bold name, and under it **Ekranda:** the on-screen words; one chaqiriq, repeated at the end. No table, no seconds — the client reads it on a phone; seconds per part only when asked (for the video editor — then also as a file):

**Boshlanish** — the pain or the promise in one sentence (the first 3-5 seconds)
"…"
**Ekranda:** …

Parts: **Boshlanish** → **Muammo** (and what it costs) → **Nega odatdagi yo'l ishlamaydi** → **Yechim** (how it works) → **Isbot** → **Taklif** (what they get, the first step) → **Kafolat** (only a real one) → **Chaqiriq** (what to do now and what happens next). Short videos use 4-5 of them. Length: Reels/ads — 30-90 s (≈2 words per second in Uzbek speech); a landing VSL — 3-8 minutes. Short sentences, spoken language, one idea per block.

### Direct / auto-reply sequence (after a keyword CTA)
Every message in it goes through the `chat-humanizer` skill before you hand it over.

1. Immediately: what was promised (a link, a sample) + one qualifying question (type of business, size).
2. After the reply: a benefit for that business + the offer (a free consultation) + a concrete time slot or a link.
3. If there is no reply after 1-2 days: a short reminder, no pressure; then stop.
Each message ≤3 sentences, a personal tone.

### Sales email / follow-up
A subject line (3 variants, ≤45 characters) → the reader's situation → the offer → proof → one CTA. One email — one goal.

### Lead magnet
The promise (what exactly they get and why it is useful now) + 3-5 bullets of what is inside + the CTA (keyword or form) + the delivery message.

## 5. Variants and testing

Headlines, hooks, ads and VSL hooks — always **2-3 variants with different angles** + which one to launch first and why. For ads add a short **test plan**: what differs between the variants, which metric decides (CTR, cost per lead, application rate, lead quality), when to judge (for example after 1 000-2 000 impressions per variant). When the client brings results — record them in the plan item's `result` and recommend the next variant from the data.

## 6. Checks

1. Does it answer the segment's main pain, one main fear and the top barrier from the psychology map — in the customers' words?
2. Is there exactly one action, and is it clear what happens after it?
3. Is the offer real and concrete (what, how much, terms) — nothing invented (guarantee, discount, deadline, numbers)?
4. Pain → solution → proof → offer → CTA — no missing link?
5. Is the main objection answered?
6. Meta rules and length limits (primary text line 1 ≤125, headline ≤40, description ≤30); the CTA button is Meta's English name?
7. The language is clean (SOUL language rule)?

Saving — always **a separate record**, even when the ad or VSL is made for an existing Reels: `content_script_save` with `format: other` (and `plan_id` / `item_id` if there are any), `title` — "Reklama: ...", "Landing: ...", "VSL: ...", "Direct: ...". Never save sales copy into a video script.
