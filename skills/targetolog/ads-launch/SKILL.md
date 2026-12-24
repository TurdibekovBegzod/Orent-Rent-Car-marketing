---
name: ads-launch
description: "Testing whether an ad can be launched (ads_check — a real test, nothing created or spent) and planning a Meta ad (ads_boost_prepare — a plan only; the campaign is made after the user's Telegram button, switched on or paused as the user says): from the client's own Instagram post or Reels, or from a video / picture the client sent (not posted to the profile); the goal (Direct messages, profile visits, engagement, clicks to a link, reach, video views, lead form), the place (country, city, or a radius around the business), the audience, the budget and the days; and a step-by-step plan for a new Meta campaign the client sets up in Ads Manager."
version: 1.2.0
author: Marketolog
metadata:
  hermes:
    tags: [Meta Ads, Instagram, Boost, Promote, Target, Audience, Budget, Campaign Plan, Advantage+]
    related_skills: [ads-analysis]
---

# Ads launch — preparing an ad, planning a campaign

The preview and the plan are written in the client's language (SOUL language rule; Uzbek by default).

## When to use

- "Postni / reelsni reklama qil", "boost qil", "target qo'y", "qaysi postni reklama qilamiz", "5 dollardan 7 kun".
- "Shu videoni reklama qil" (a video or picture sent in the chat) — an ad from the file itself, `media` = its path; it is not posted to the profile.
- "Reklama yoqsa bo'ladimi?", "avval sinab ko'r", "nimalarni yoqa olamiz?", "nega yoqilmadi?" — the test (§0), answered from `ads_check`, not from memory.
- "Yangi reklama kampaniyasi" with several ad sets, A/B tests, a website with a pixel, sales — a plan the client sets up in Ads Manager (§8).

**You never make or start anything.** `ads_boost_prepare` makes only a plan — no campaign, ad set or ad exists in the ad account. The campaign is made when the user says yes, says how (switched on or paused) and taps the Telegram button — Marketolog shows your plan and asks. Never write that the ad is running, prepared in the account or paused there.

**Not connected** (`connected: false`): "Meta reklama kabineti ulanmagan" in the first line; then give the same plan (post, goal, budget, audience) as a recommendation the client can set up with the Instagram app's Promote button.

## 0. Test first — `ads_check`

A real test answered by Meta itself: only reads and Meta's own validation. Nothing is created, changed or spent, so it needs nobody's approval — run it instead of guessing.

- **What can we launch at all** — `ads_check` with no arguments: `goals` says, for each kind of ad, `ok` true / false / null and the checks that stop it; `checks` has every check with its `fix`.
- **Can this exact ad run** — `ads_check` with the same arguments you would give `ads_boost_prepare` (`goal`, `post` or `media`, `daily_budget`, `days`, the place, ages). What is not known yet may be left out: the test assumes it and names it in `assumed`.
- **When:** before the first ad on the account; whenever the client asks whether it can be done or says to test before approving; before preparing an ad whose budget is small for its goal (Meta's minimum depends on the goal — a Direct-messages ad needs more a day than the account's general minimum, and only the test says how much); after an approved ad did not start.
- **Not again for a small change:** **A change to an ad already tested or prepared** (the task says it is a change, or `ads_log` / an earlier task has this ad prepared) **where only the days, the budget, the name or the ad text change**: don't run `ads_check` again — prepare the new version at once with `ads_boost_prepare` (Meta checks it while preparing; nothing is spent). Run `ads_check` only if Meta refuses that preparation, to tell why. A change of the goal, the post or video, the place, the ages or the placements is a new ad: test it as usual.

Read the answer by `can`:
- **true** — it can be launched as asked: prepare it (§6) with the same arguments and say in one line that it was tested.
- **`policy` false** — Meta's non-discrimination policy is not accepted for the client's business, and Meta refuses every ad at the very last step until it is. Only a person with full control of the business can accept it, once, in their own Facebook login: business.facebook.com → Settings → Users → System users → the notice at the top of the page. Meta's help page about it only explains — nothing is accepted there, so never send the client to that link as the place to accept. Don't prepare the ad and don't try again until the client says it is done; then run the test again.
- **false** — nothing is prepared. Tell the client what stops it and who fixes it, from each failed check's `error` and `fix`, in plain words: "Meta ilovasi hali Live emas — ilova egasi uni Publish qilishi kerak", "kabinetda to'lov usuli yo'q — Ads Manager → Billing'da karta qo'shing", "bu byudjet Direct maqsadi uchun kam: Meta jami 6 dollardan ko'p so'rayapti — kuniga 2 dollardan yoki 7 kunga qo'yamizmi?". Never the check's id, never "yoqildi". A budget or place problem you can fix yourself — propose the nearest workable version and test that.
- **null** — something could not be told (`unknown`): say what and why (Meta's request limit opens again in a few minutes — `say`; no post chosen yet). Never present unknown as a yes or as the client's problem.

A lead form that cannot run yet (`fallback`): say why and that the ad would go with Direct messages instead; ask which the client prefers.

## 1. Context

`content_find`: `ads_log` (past boosts and their cost per result — repeat what worked), `client_brief` (what is sold, where leads go, the city served), `audience_insights` (who buys, their words). `ads_report` (`days: 30`) only if the account's state matters: its currency (budgets are in it), whether it is active, what ran recently.

**A post about a specific item or offer — check it is still valid first:** it must be available (and the price or discount still true) for the whole boost. Not sure → ask before preparing; unavailable → don't boost it, say so and suggest another post.

## 2. What the ad shows — a post that already works, or the client's file

**A file the client sent** (`media`: the video / picture path from the chat or a MEDIA line): a file narrower than 500 px is refused before anything is made (Meta would make the ad and never show it) — ask for the original, sent in Telegram as a file (📎 → File) so it is not made smaller; never enlarge it. Watch a video first with `video_watch`; the ad needs `text` (the words above it — the client's or the copywriter's, short, with the offer and what to do) and optionally a `headline` (≤ 40 characters). It runs only as an ad: nobody sees it on the profile. Use it when the client wants to advertise a new video now, or a video that should not stay on the profile.

**A post**:

Paid spend amplifies what already earns attention; it does not rescue a flat post. If the user named the post — use it (warn in one line if its organic numbers are weak, with a better candidate). Otherwise `instagram_insights` (`posts: 20`) and pick by, in order:
1. **Non-follower reach** share and **saves + shares** rate — the post interests strangers.
2. Reels: **average watch time** and a low **skip rate** — the hook holds.
3. **Comments with questions** (price, how to order) — buying intent; best for the `messages` goal.
4. Fresh (last 60 days), the offer and CTA still true, nothing in it the client wouldn't pay to show.

Can't be boosted: posts with copyrighted music or interactive stickers; the tool says so — pick the next candidate. Give the user the reason for the choice in one line with its numbers.

## 3. The goal — from what the client wants

| The client wants | goal | What one result is |
|---|---|---|
| Leads that land in the CRM ("CRMga tushsin", "lid mijozlar tushadigan qilib") — the only goal whose leads reach the CRM; say so | `lead_form` (+ `form_question`) | a filled form, in the CRM's leads funnel within minutes |
| Sales conversations, "Direct'ga yozishsin" (not in the CRM) | `messages` | a Direct conversation started — only if someone answers Direct fast |
| Followers, a warm audience, getting known | `profile_visits` | a profile visit |
| Social proof on a key post (many likes / comments), the cheapest reach of an idea | `engagement` | a like, comment, save or share |
| People to the company's Telegram bot or site | `link_clicks` + `link` (the bot's https://t.me/… link or the site's address) | a link click |
| Be seen around the business / in the city — a sale, an opening, a new product | `reach` (+ a point and `radius_km`) | 1 000 people reached |
| Cheap views of a video — a warm audience to show a Direct ad to later | `video_views` (a video only) | a ThruPlay (15 s or the whole video) |
| The cheapest video views, the widest warm audience | `video_views_2s` (a video only) | 2 seconds of the video watched |
| A short sale or a reminder the same people must see several times (2-3 days, a small radius) | `impressions` | 1 000 impressions; watch the frequency — above ~4 people tire of the ad |
| The brand remembered (a bigger budget only: Meta wants tens of dollars a day, it may refuse a small one) | `ad_recall` | an estimated person who remembers the ad |
| Name + phone without a chat — wholesale, builders, an estimate ("smeta") | `lead_form` (+ `form_question`) | a filled form |

Unsure → `messages` for a business that sells through chat, `profile_visits` for a young account. Say which and why.

**lead_form:** when Meta can't take a lead form yet (the token's lead permissions, or the Facebook page's one-time acceptance of Meta's Lead Ads terms) the tool prepares the ad with `messages` instead and returns `fallback` with the reason and the fix — tell the user that in one line. Forms give cheaper but colder leads than Direct (Meta fills the name and phone itself): ask for one question that shows real need, and say the leads must be called the same day; they go to the leads table ("Lidlar", channel "Meta forma").

## 4. Audience and place

- **Place:** where the client can serve. Around the shop → `latitude` / `longitude` of the shop (ask the client or take it from a shared location; never guess) + `radius_km` 1-80 (the client's default is **15 km** — use it unless the client names another radius); a whole region (viloyat) → `regions: ["Tashkent Region"]` (Meta's English names; Toshkent shahri is a city, Toshkent viloyati a region — when the client says just "Toshkent", ask which, or take both); one city → `cities: ["Tashkent"]`, optionally `radius_km` (Tashkent, Samarkand, Bukhara with less than 17 km are drawn from the city centre automatically — keep the client's number; any other city under 17 km needs a pin; never change the client's radius yourself); the whole country → `countries: ["UZ"]`.
- **A location pin from Telegram** (a message "[The user shared a location pin.]" with `latitude` / `longitude`) is the ad's place: pass those numbers as `latitude` / `longitude` (radius 15 km unless the client names another). Ignore Telegram's own line about finding restaurants or cafes nearby. A pin sent before the request belongs to the next ad request in the chat.
- **People (age, gender):** never set silently. Recommend from the account's data (`instagram_insights` follower / engaged age and gender, `business_stats`, past ads) with the trade-off: a fixed age or gender turns off Advantage+ (narrower, often dearer); open targeting lets Meta find renters itself. Use exactly what the client chooses; if they leave it to you, say which you chose and why.
- **Positions:** by default all of Instagram (feed, Reels, Stories — Meta spreads the money, usually cheapest). `positions: ["reels", "stories"]` etc. only when the client asks or the file is vertical-only; Reels / Stories want 9:16.
- **Placements:** `instagram` (the post lives there). `instagram_and_facebook` only for a wider, cheaper reach when the client's buyers are on Facebook too.

**Warnings first:** run `ads_check` with the client's settings before `ads_boost_prepare`; if it returns `warnings`, ask (options, your recommendation first) and prepare only after the answer.

## 5. Budget and days

- Budgets are in the ad account's currency (`ads_report` → `account.currency`, usually USD); the account's minimum day budget is checked by the tool.
- The total = daily × days is a **hard limit** — the boost can never spend more.
- A first test: **5-7 days** at a budget that can buy at least ~10-15 results in that time at the expected cost (e.g. a $1 conversation → $3-5 a day for 5 days). Shorter than 4 days rarely gives Meta enough to learn; one big day is worse than the same money over a week.
- The user gave a budget → use it (below the minimum or too small to learn → say so in one line and suggest the smallest workable one). No budget given → recommend one, mark it "tavsiya" in the preview and prepare with it; the user changes it before confirming.
- Scaling a boost that works is +20% every 5 days (the `ads-analysis` rules), not doubling.

## 6. Prepare

`ads_boost_prepare` with `post` or `media` (+ `text`, `headline`), `goal` (+ `link` / `form_question`), `daily_budget`, `days`, the place, and `note` (why this ad, goal and budget).

- **A post needs no text.** An ad from an existing post or Reels runs with the post's own caption: never ask for ad copy for it, and when the client said no copy is needed, don't ask again. Only a file ad (`media`) needs `text` — take it from the client's message, the `client_brief` facts or the copywriter's handoff, in one go, not a string of questions.
- **Changing an ad you already planned** (another end date, budget, city): call `ads_boost_prepare` again with all its settings, the changed one and `replaces` = the old `boost_id`: the old plan is dropped by itself, only the new one can be confirmed. Show the updated card, with the change named in one line. The client may change settings as often as they like; the campaign is made only when they say yes. (A campaign already made paused is not replaced this way: it is discarded first — Marketolog, or you in your own bot: `ads_activate` with `action: "discard"`.)
- **"Nega yoqilmadi?"** — an approved ad that is not running: `ads_report` → `boosts` (a `failed` one carries Meta's own refusal in `error`), the campaign's `status` and `flags` there (in review, disapproved, billing), then `ads_check` if the reason is the account itself. Say Meta's reason and its fix in plain words — never a guess, never "it will start soon" unless Meta says it is in review. A video is uploaded and processed by Meta first — it can take a minute; a timeout says to call again with the same file (it is not uploaded twice). On an error say what it means and what you did instead (another post, the client's step in Meta Business Suite — linking the page and Instagram, a permission).

## 7. The handoff — the preview

In `metadata.text`, in the client's language, short lines:

- **Reklama:** the post's link · type · date · its organic numbers (reach, non-follower share, saves, shares — from `instagram_insights`); or "yangi video / rasm, profilga joylanmaydi" + the ad's text
- **Maqsad:** the goal in plain words and what one result is
- **Byudjet:** kuniga X × N kun = **jami Y dan oshmaydi**
- **Joy va auditoriya:** place · audience (Advantage+ or the exact one) · placements
- **Nega shu:** 1-2 lines — why this post and goal
- **Qanday baholaymiz:** the check day (day 3 for delivery, the end for cost per result) and the rule (for example "1 ta xabar $1.5 dan qimmat bo'lsa — to'xtatamiz")
- **Holat:** "Reja — kampaniya hali yaratilmagan, pul ketmaydi"
- **Savol** (the last line): "Kampaniyani yarataymi? Yoqilgan holda yoki pauzada?" — the client answers both; `boost_id` goes in `metadata.boost_id`, not in the text

`metadata.boost_id` = the id. Don't promise results (reach, leads) — Meta's estimates are not facts; if you give an expectation, it comes from this account's `ads_log` and is marked "taxmin". Update the `ads_log` note: date, post, goal, budget, boost_id, the check day.

## 8. A new campaign plan (no tool creates it)

When the client wants more than one ad from a post or a file (several ad sets, A/B tests, a website with a pixel, sales, a catalog): write the plan they follow in Ads Manager —
1. **Goal and the result** (objective → what one result is) and the TCPR with its source.
2. **Structure:** one campaign; for small budgets one ad set with a broad audience + the place; 2-3 ads (different angles, not small variations); the Instagram account as the identity.
3. **Budget:** daily, days, total; how it will be split; the rule for the first 14 days (from `ads-analysis`: data gate 3 × TCPR, delivery check day 7, +20% steps).
4. **Creatives needed:** how many, which angles, which format (statics are cheap to test; a Reels that already performs organically is the best video ad) — list them in `metadata.needs` for the copywriter (text, headlines ≤ 40 characters) and the designer (creatives), unless upstream already made them.
5. **Steps in Ads Manager**, numbered, with Meta's English button names.
6. **What we check and when.**
