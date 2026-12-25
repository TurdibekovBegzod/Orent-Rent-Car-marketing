---
name: competitor-analysis
description: "Competitors — the analitik's competitors section: who they are, their accounts, posts and Reels (what works for them), and the ads they keep paying for in the Meta Ad Library (meta_ads) and why; the competitor list and findings in the competitor note, as techniques for the copywriter, content-maker and designer."
version: 1.0.0
author: Marketolog
metadata:
  hermes:
    tags: [Competitor, Instagram, Reels, Meta Ads, Ad Library, Offer, Hook, CTA]
    related_skills: [social-media-research, video-deep-analysis, instagram-analytics, weekly-report]
---

# Competitors — their content and their ads

The answer is in the client's language (SOUL language rule). Two parts — do only the one the receiver needs: the copywriter's ads → part 2; content-maker's plan → part 1; the designer → the creatives of part 2 (and the visuals of part 1); the user's plain "raqobatchilarni tahlil qil" — both, briefly, content first. In "The answer" keep only the items that receiver uses.

## When to use

- "Raqobatchilar nima qilyapti", "@name akkauntini ko'r", "ularda qaysi Reels ishlagan".
- "Raqobatchilar qanday reklama qilyapti", "Ad Library", "qaysi reklamasi uzoq turibdi va nega".
- Before a plan, ad copy or creatives that should build on competitors (content-maker, the copywriter and the designer continue from your result).
- Watching competitors regularly (a cron job, the weekly report).

## 0. Who the competitors are — before any paid call

`instagram_discovery` is free (business and creator accounts); Apify charges per result (`instagram_profile` / `_posts` / `_reels`, `meta_ads` ~$0.006 per ad).
0. **The owner's list on the panel comes first.** `instagram_discovery()` with no `usernames` reads the competitors the owner listed on the client's panel (Marketing → Ulanishlar → Brendlar) — `competitor_list`, in the owner's order: the nearest ones (the same country and market) first, then the world's biggest accounts of the niche. They are **"tasdiqlangan"**: never ask who the competitors are while that list has names, never replace it with accounts you found. It reads 10 at a time — the rest are in `not_read_yet`: call again with them. Which of them to cover: all for "raqobatchilar tahlili"; the local ones only when the question is about the local market, prices or offers; the world's when it is about ideas, formats and what is trending.
1. `content_find kind: note, note_kind: competitor, client: …` — the saved competitors with their Instagram, Facebook page and `page_id`. Known → go straight to the part asked. Read the earlier findings in the note too: an account found in an earlier analysis (a big local account, the closest premium rival) stays on the list — cover it, or ask once whether to drop it; never forget it silently.
2. Nothing saved and the task names none — ask the client **everything in one message**: the competitors' names, their Instagram / Facebook pages or website, the country and city, the category, and what to learn (content, offers, creatives, CTAs, prices). Then stop — no paid call in the same turn, even if `clarify` returns nothing.
3. "O'zing top" / only a category ("noutbuk do'konlari, Toshkent"): ask only what is missing (country/city, 1-2 words customers use, in their language), then find candidates — `web_search` for accounts in the niche and city (free), or one `meta_ads(query)` when it works (its `pages` show who advertises in the niche: name, link, ads found, running since). The accounts you found yourself are **"topilgan akkauntlar"**, not "asosiy raqobatchilar": say how they were found and ask which of them the client really competes with (same cars, same city). A blogger or a car page with a big audience and no rental in the client's city is a content example, not a competitor — say which is which. Don't search again with other words.
4. Save the competitors the client named or confirmed: `content_note_save` (`kind: competitor`, `client`, title "Raqobatchilar: <client>") — per competitor: name, Instagram, Facebook page + `page_id`, category, city, and **"tasdiqlangan"** (the client named or confirmed it) or **"topilgan, tasdiqlanmagan"**. Update the same note every time: the list in its own section, the findings in dated sections (`note_id` + `section` — the rest of the note stays).
5. Kanban / cron with nobody to ask: use the note and the task body; if neither names a competitor — `kanban_block` with the questions (cron: say there is no competitor list and stop). Never search blindly.
6. Accounts of a city or country whose usernames you don't know (a foreign market): `instagram_discovery` needs exact usernames — find them first with `web_search` (`site:instagram.com rent a car <city>`, the local words), then check them. None found → "akkaunt nomini topa olmadim", never "topilmadi" or "yo'q".

## 1. Their content — accounts, posts, Reels

1. `instagram_discovery` (free, up to 10 at once, `posts: 12`; `posts: 30` when the best videos are asked) — who they are, followers, bio, link, the latest posts with likes, comments and Reels views, medians, engagement per follower, posts per week, the best posts, the `window` and the boosted posts (`paid_reach_likely`).
2. Apify only for what it can't give: an account it doesn't find (personal or private) → `instagram_profile` / `instagram_reels`; the customers' own words → `instagram_posts` with `comments: 10` (`limit: 12`, `skip_pinned: true`). Say that these are paid. Without `APIFY_TOKEN` these tools fail — then don't offer them.
3. Take out the `paid_reach_likely` posts, then sort by `views` (photos: likes + comments), relative to followers: the best 3 are `best_by_views` (boosted posts already left out), the weakest 1-2.
4. Watch every chosen video, picture and voice, the way `references/video-cards.md` says: `video_watch(url, analysis: "basic")` with transcription on (never `transcribe: false` — the hook is often only spoken); `deep` (`video-deep-analysis`) only when the editing is the question. Its public like count 3+ times the discovery likes → that post was boosted too: move it out of the best and take the next organic one — never keep a post you call "maybe boosted" in the best list.
5. One card per video (1-soniya: the on-screen text, the frame and the first words; Nima bor; Olamiz) and the same 4 marks for every video (1-soniyada yozuv, odam kadrda, hazil, narx) — `references/video-cards.md`. The conclusion comes from the marks across all videos: medians with / without a mark only from `document_create` `summaries` `flags`, counts in a chat answer; how often they post; collabs (`coauthors`). From a recurring pattern (3+ videos), not from a single video.
6. **Against the client — always, in one short part:** `own_account` in the result is the team's account by the same public numbers. Per account, `median_views_pct_of_followers` next to ours ("@x: obunachisining 85% i ko'radi, bizda 16%") and posts per week on both sides. Size alone (followers, one viral video) is not the comparison. Deeper numbers of our own account: the `account_audit` note.
7. A target in the steps comes from these numbers ("median ko'rishni 1,1 mingdan @x darajasiga — 3 mingga"), never "2 baravar" from nowhere.
8. An account silent for months (`days_since_last_post`) is dropped from the analysis with one line saying so. The client asked for numbers only → no `video_watch`, and whatever comes from a caption is marked "matnidan (video ko'rilmadi)": the caption's first line is not the hook.

### 1a. The videos that fly — and why (always in a competitor analysis)

For each account you cover, name its videos that **fly**: the organic ones (`paid_reach_likely` left out) whose views are **3 times the account's own `median_views` or more** — against its own usual level, not against ours or another account's. None reaches 3× → say the account has no flying video in the window and give its best one with how far above the median it is.

- Take at most **2 flying videos per account and 12 in the whole analysis**, the highest multiples first, and **watch each** (`video_watch`, basic, transcription on) — "why it flies" is said only of a video you watched.
- **Why**, from what is on the screen and in the sound, in this order: the first second (the text on screen, the frame, the first words); the idea in one line (what happens); the format (a person talking, a car alone, a skit, a price list, before/after, a trend sound); the length; what makes people send or save it (a price, a surprise, a joke, a famous face, a rare car). One line per reason, each with what you saw — never "sifatli montaj", "qiziqarli kontent".
- A reason that repeats in 3 or more flying videos across accounts is a **pattern** — name it and count it ("7 tadan 5 tasida narx 1-soniyada ekranda"). One video is an example, not a rule.
- The world's accounts and the local ones are read apart: what flies in Dubai or Miami is an idea to adapt, what flies in Tashkent is what this market already buys.

### 1b. Where we stand now — before any advice

Advice is given **from our own position**, so know it first, in this turn:

1. The `account_audit` note (`content_find kind: note, note_kind: account_audit`): 14 days old or newer → use it. Older or none → `instagram_insights` for the last 30 days and `video_watch` (basic) of **our last 5 Reels and our best 1** — the same marks as the competitors' videos.
2. Our state in four lines: how often we post and in what formats; our usual views against our followers (`median_views_pct_of_followers`) and what our best video was; what our videos open with in the first second and who or what is in the frame; what we never do that the flying videos do.
3. Then the advice, each line as **"bizda … — ularda … — shuning uchun manabuni qiling: …"**: a gap you saw on both sides, the one thing to do about it, in whose hands it is (content-maker, copywriter, designer, targetolog). At most three, the cheapest to try first. A technique from a world account comes with how it fits here (the cars we have — ask `idle-cars` when a car is to be chosen —, the prices in so'm, the language).
4. Never advise what our account already does well, and never a thing you did not see on their side or ours.

YouTube competitors: `youtube_channel` (`kind: shorts`/`videos`, `sort: popular`) → `video_watch` the best ones.

**A Word report of the videos** ("Word qil", "hisobot", "dashboard"): the layout in `references/video-cards.md` § 6 — the table of all videos with ● / –, the marks table and chart (`flags`), the findings, 3 steps, then every video as a card with its first-second picture (`cards`, `[[cards]]`).

## Numbers you can stand behind — check before any conclusion

1. **Bought reach is not content.** A `paid_reach_likely` post was boosted with ads: Meta counts its paid views but leaves out the likes of the promoted copy, so it shows huge views and a few likes. It answers "do they advertise?" (yes, around its date) and never "what works": don't explain its views by the hook or the idea, don't list it among the best. Name the boosted ones in one line ("reklama qilingan: 3 ta Reels, 23–27.11").
2. **"Do they advertise?" — evidence, never a guess either way.** `meta_ads` results when it works; otherwise the boosted posts and their dates — that is proof from Meta's own numbers, not a hint: write "reklama qilgan (23–27.11)" plainly, and only whether they advertise *today* needs the Ad Library; otherwise "bilmayman". Never conclude "raqobatchilar xalaqit bermaydi", "ularda Direct yo'q" or a cost comparison without data. When `meta_ads` can't run (no `APIFY_TOKEN`), say so once and give the free way in one line: facebook.com/ads/library → Mamlakat: O'zbekiston → Barcha reklamalar → the brand's name — every active ad with its start date.
3. **One window, said out loud.** Every median, best or max comes with its `window` ("oxirgi 30 post, 12.09–20.12"). A number from another window in the same conversation — name both windows, so 46K and 712K never look like a contradiction.
4. **Like with like.** Compare our organic numbers (`instagram_insights` or the `account_audit` note) with their `median_views` (boosted posts already left out; never the `*_with_boosted` totals), both per follower — never their paid views with our organic ones. "Eng kuchli raqib" only from organic views, followers and posting together.
5. **Exactly what was asked.** N videos per competitor → N for every competitor named (fewer only if they don't exist — say so). "Yangi / oxirgi" = the last 60 days; a competitor with none — say that and give its newest one, not its old hits. The count in your summary and `metadata.text` matches what the answer shows.
6. **Check against demand.** Before advice on positioning or a "faqat bizda" angle, check what customers ask for (the client profile: rentals, lead-form answers; the `audience_insights` note). A segment customers don't ask for is not an opening, even if no competitor is there.

## 2. Their ads — why they keep running them (`meta_ads`)

Meta does not publish results, targeting or budgets outside the EU — you work from signals and say so. A known page → `meta_ads(page: <page_id or link>)`; one search per competitor, `country` set, `limit` 10 (30 at most).

**Read the signals** (`winner_score`, `signals`, `days_running`):
- running **30+ days** — advertisers switch off losing ads fast, so a long run means it pays off;
- **the same text relaunched** in several ads, or many `variants` — the budget is being scaled on a winner;
- **3+ placements** (Facebook, Instagram, WhatsApp, Audience Network) — broad delivery;
- **a chat CTA** (WhatsApp, Telegram, Direct) — a lead-generation ad: success is counted in conversations, not clicks.

**Study the videos only when the client asks for an analysis** ("tahlil qil", "nega ishlayapti", "videosini o'rgan", or the task says so) — otherwise list the ads with their signals and offer the analysis in one line. Then the top 1-3 by `winner_score`:
- **The video — deep:** `video_watch(video_url, analysis: "deep")` and the `video-deep-analysis` skill (its "why it sells" section). Images and carousels — `vision_analyze` on `images` / `video_preview`.
- **The text:** the first line (hook), the offer ("boshlang'ich to'lovsiz", "bepul yetkazib berish", a price, a gift), the proof, the urgency, the CTA and where it leads.
- **The reason:** which pain, desire or purchase barrier the ad removes (link it to the `audience_insights` note when there is one), why this format and length, why this CTA.

## The answer

In the SOUL's "One shape for every answer": the bold first line answers the question asked with the finding itself ("Grand reklama qilyapti: 23–27.11 da 4 ta Reels; Caravan avgustdan beri yo'q"), never with what failed — the Ad Library gap and the free way go into Batafsil; the numbers — one line per competitor, the number first; asked videos go into Batafsil, one line each (date, views, link, the reason in a few words), their cards (1-soniya · Nima bor · Olamiz) under them; **Tavsiyam** — the technique to test first; Batafsil ends with one line naming every other competitor in the notes this answer didn't cover, each by its username with a few words on why it matters ("Eslatmalarda yana: @a (premium, narxni ochiq yozadi), @b (aeroport transfer) — ular ham kerak bo'lsa ayting") — never "va boshqalar". The shape, for "reklama qilyaptimi? 3 tadan eng yaxshi videosi":

```
**Grand reklama qilyapti, Caravan va City — yo'q**
*23–27.11 da Grand'ning 4 ta Reels'i reklamada · videolar 22.10–21.12, reklamasiz*

**23 ming** Grand'ning odatiy Reels ko'rishi, haftasiga 3 post
**1 ta** Caravan'ning 60 kundagi Reels'i — deyarli to'xtagan
**1,1 ming** City'ning odatiy ko'rishi, 50 ming obunachi bilan

> **Tavsiyam:** Gentra/Onix/Malibu yonida, ekranda narx bilan Reels — Content-maker'ga.

**> Batafsil: eng yaxshi videolar, nima uchun ishlagan, usul, cheklovlar
> Grand: [28.10 · 712 ming](link) bonus zinasi · [12.12 · 46 ming](link) narx ekranda · [10.12 · 37 ming](link) kalit o'yini
> Caravan: faqat [3.12 · 2,6 ming](link)
> …
> Eslatmalarda yana: @a (…), @b (…) — ular ham kerak bo'lsa ayting||

**Savol:** <one question with its options>
``` Item labels (in Uzbek; translate for another language):
- **Kim** — per competitor: page, followers, how often they post, how many active ads.
- **Bizga nisbatan** — views per follower and posts per week, theirs and ours.
- **Uchayotgan videolar** — per account: the video (date, views, how many times its usual level, link) and why it flies, one line each; then the patterns that repeat.
- **Bizning holat** — where our account stands now, four lines (§ 1b).
- **Kontentida nima ishlayapti** — topics, formats, hooks that repeat, with links and numbers.
- **Reklamalari** — the longest-running ads, their offers, hooks, formats, CTAs; for each top ad the signals and why it most likely brings leads; the limits ("bular signallar, natija raqamlari emas").
- **Bizga 3 ta maslahat** — each "bizda … — ularda … — manabuni qiling" (§ 1b), what to borrow as a technique (never a copy), which one to test first — each with its owner (content-maker, copywriter, designer, targetolog).
- **Keyingi tekshiruv.**
Links to videos and the Ad Library — when the client asks (`video_url` works for a few days; `library_url` stays).

**Save it for the team:** dated sections in the `competitor` note ("Kontent <sana>", "Reklamalar <sana>") — the copywriter writes ads from them, content-maker plans, the designer takes the creative patterns. Pains, fears and objections you meet (their comments, what their ads answer) — add to `audience_insights` (mark the source).

**Hand off** (Kanban): the full answer in `metadata.text`; the 3 techniques also in `metadata.decisions`; writing the client's own ads, scripts or visuals is the others' (`metadata.needs` when the task asked for it and no such step follows).
