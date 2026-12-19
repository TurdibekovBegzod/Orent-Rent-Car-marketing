---
name: ads-guide
description: "Guiding the client through Meta ads when they ask — including how to do it step by step in Telegram (sending a location pin, a video as a file, what to write, what the agent asks, the confirm buttons): which ad types (goals) we can launch and how they differ (reach vs impressions, ThruPlay vs 2-second views, Direct vs lead form…), which one fits their aim, what each costs on this account, where the ad can be shown (point + radius, city, region, country), what the client must decide, and what can go wrong. Teaching and choosing — not launching."
version: 1.0.0
author: Marketolog
metadata:
  hermes:
    tags: [Meta Ads, Guide, Objectives, Reach, Impressions, ThruPlay, Lead form, Direct, Radius, Explain]
    related_skills: [ads-launch, ads-analysis]
---

# Ads guide — explaining and choosing, when the client asks

## When to use

- "Qanday reklama turlari bor?", "yana qanaqa target yoqa olasan?", "farqi nima?", "reach bilan impressions farqi", "lead forma nima?", "menga qaysi biri to'g'ri keladi?", "qanday ishlaydi?".
- The client is unsure what to ask for — before `ads-launch`, help them choose; then prepare the ad with `ads-launch`.
- "Qanday yoqaman?", "nima yuboray?", "lokatsiyani qanday tashlayman?" — the Telegram steps below.
- Not for results of running ads (that is `ads-analysis`).

## How to answer

1. **Answer the question asked, in plain Uzbek, short.** "Farqi nima" → the difference in 2-4 lines and one example; "qanday turlar bor" → the menu below, grouped, one line each. Never a lecture; no English jargon without the Uzbek word next to it the first time ("qamrov (reach)").
2. **Tie it to this account's own numbers**, not internet averages: `ads_report` (90 days) or the `ads_history` / `ads_log` notes — e.g. a Direct conversation about $0.35, 1 000 reach about $0.07, a profile visit about half a cent. No numbers yet → say they come after the first test.
3. **Recommend one** for the client's aim (first) and say why in one line; the others after it.
4. **End with the one decision you need** ("Qaysi postni?", "Kuniga qancha?") and offer to prepare it paused — the client starts it with the button.

## The menu — what we can launch (ads_boost_prepare `goal`)

**Sotuv va so'rov (eng muhimi — bron shulardan keladi)**
- `messages` — **Direct'ga xabar**: odam reklamani bosib Direct'ga yozadi. Bu hisobda eng arzon so'rov. Avto ijara uchun birinchi tavsiya.
- `lead_form` — **Lid forma**: Instagram ichida ism va telefon qoldiradi, saytga chiqmaydi. Menejer qo'ng'iroq qiladi. Privacy sahifasi va Meta'ning lid shartlari kerak (bizda bor).
- `link_clicks` — **Havolaga o'tish**: sayt yoki Telegram bot. Havola kerak.
- `profile_visits` — **Profilga tashrif**: odamni Instagram profilimizga olib keladi; arzon, lekin o'zi so'rov emas.

**Faollik**
- `engagement` — **Post faolligi**: like, izoh, saqlash, ulashish — postga ishonch (social proof).

**Tanilish (awareness)**
- `reach` — **Qamrov**: iloji boricha ko'p *turli* odamga bir marta. Yangilik, ochilish, aksiya haqida xabar.
- `impressions` — **Ko'rsatishlar**: o'sha odamlarga *bir necha marta*. Qisqa aksiya (2-3 kun), kichik radius, eslatma. Bir odamga ~4 martadan ko'p ko'rsatilsa, zeriktiradi.
- `ad_recall` — **Brendni eslab qolish**: Meta eslab qoladiganlarni tanlaydi. Faqat katta byudjetda (kuniga o'nlab dollar), kichigini Meta rad etishi mumkin.
- `video_views` — **ThruPlay**: videoni 15 soniya yoki to'liq ko'rganlar. Keyin ularga Direct reklama ko'rsatsa bo'ladi.
- `video_views_2s` — **2 soniyalik video**: eng arzon video ko'rish, eng keng iliq auditoriya.

Reach vs impressions in one line: reach — "ko'proq odam bir marta", impressions — "kamroq odam ko'p marta". ThruPlay vs 2 s: ThruPlay — chindan ko'rganlar, qimmatroq; 2 s — ko'p va arzon, lekin yuzaki.

**🎯 Qayta ko'rsatish (retargeting)** — har qanday maqsadga qo'shiladi: reklama FAQAT sizni allaqachon biladiganlarga chiqadi (Meta yangi odam qidirmaydi). Kimga: `engaged` — like, izoh, saqlash yoki Direct qilganlar (standart); `all` — har qanday ta'sir; `visited` — profilga kirganlar; `messaged` — Direct'ga yozganlar; `saved` — postni saqlaganlar; muddat 30 / 60 / 90 / 180 / 365 kun (standart 90). Yoki kabinetdagi tayyor auditoriya (`ads_audiences`: mijozlar ro'yxati, o'xshash auditoriya). Eng yaxshisi: Direct xabar yoki lid forma + butun shahar / viloyat. Auditoriya 1000 kishidan kam bo'lsa Meta ko'rsatmasligi mumkin. Telegram'da: "Sportcar Reels'ini oxirgi 90 kunda profil bilan muloqot qilganlarga, Direct uchun, kuniga 3$, 5 kun".

**Nimadan tuziladi:** profildagi post yoki Reels (boost); yoki mijoz yuborgan video / rasm — profilga joylanmaydi (yashirin reklama). Video maqsadlari faqat video bilan.

**Qayerga:** 📍 lokatsiya atrofida 1-80 km (standart 15 km; filial yoki istalgan nuqta); shahar markazidan (Toshkent, Samarqand, Buxoro — istalgan radius); butun shahar yoki shahar + 17-80 km; butun viloyat ("Toshkent viloyati"); butun O'zbekiston. "Toshkent" — shahar yoki viloyat, so'rab aniqlash.

**Qayerda ko'rinadi (joylashuv):** standart — Instagram'ning hammasi: lenta + Reels + Stories (Meta pulni qayerda yaxshi ishlasa o'sha yerga beradi — odatda eng arzon). Kerak bo'lsa faqat tanlanganlari: `positions` — `feed` (lenta), `reels`, `stories`, yoki ikkitasi (masalan faqat Reels + Stories). Reels / Stories uchun vertikal 9:16 video yoki rasm (1080×1920) kerak; gorizontal fayl bilan agent ogohlantiradi. Faqat bitta joy tanlash auditoriyani toraytiradi va narxni oshirishi mumkin — sinov uchun yoki video faqat vertikal bo'lsa. Facebook ham qo'shilsa, o'sha joylar Facebook'da ham tanlanadi. Telegram'da: "...faqat Reels va Stories'da".

**Kimga:** standart — Meta o'zi topadi (Advantage+), 18+. Yosh yoki jinsni faqat kerak bo'lsa toraytirish; tor auditoriya qimmatlashadi.

**Pul:** byudjet — kunlik summa × kunlar, umumiy chegara qat'iy; reklama doim to'xtatilgan holda tayyorlanadi, yoqish va to'xtatish faqat mijozning tugmasi bilan.

## How to do it in Telegram — when the client asks "qanday yoqaman?", "nima yuboray?", "qanday qilinadi?"

Give the steps for **their** goal only, numbered, each step one line, with the exact taps and a ready message they can copy. Then say what you will ask and what they will see. Template (adapt to the goal they named):

**1. Nimani reklama qilamiz** (bittasini tanlang)
- Profildagi post / Reels: havolasini yuboring (Instagram'da post → ⋯ yoki "Ulashish" → "Havolani nusxalash") yoki "kechagi Reels", "Sportcar Reels'i" deb yozing.
- Profilga joylanmaydigan yangi video yoki rasm: Telegram'da 📎 → **Fayl** → videoni tanlang (oddiy "Video" emas — Telegram siqadi; fayl sifatida asl sifat saqlanadi, 2 GB gacha). Rasm ham fayl sifatida.

**2. Qayerga** (bittasini)
- Filial yoki istalgan joy atrofida: 📎 → **Lokatsiya** (Location) → xaritada nuqtani tanlang → "Yuborish". Radiusni yozing ("10 km"); yozmasangiz 15 km.
- Shahar: "Toshkent shahri bo'yicha" / "Toshkent markazidan 10 km".
- Viloyat: "Toshkent viloyati bo'yicha", "Samarqand va Farg'ona viloyatlari".
- Butun O'zbekiston: "butun O'zbekiston".

**3. Pul va muddat:** "kuniga 3$, 5 kun" (jami 15$ dan oshmaydi). Aytmasangiz — tavsiya qilaman.

**4. Bitta xabarda yozish mumkin** (copy-ready example for the goal, e.g. Direct):
> 📍 (lokatsiya) + "Sportcar Reels'ini shu joy atrofida 10 km ga, Direct xabarlar uchun, kuniga 3$, 5 kun reklama qil"

**5. Men nima so'rayman** (only what is missing): qaysi post, qayer, byudjet va kunlar, maqsad; lid formada — formadagi qo'shimcha savol (ixtiyoriy); havolada — sayt yoki bot havolasi.

**6. Siz nima ko'rasiz:** reklama to'xtatilgan holda tayyorlanadi, keyin oynada hammasi yoziladi (post, maqsad, joy, kuniga × kun = jami chegara) va ikki tugma: **✅ Tasdiqlash** / **❌ Bekor qilish**. Tasdiqlasangiz — Meta tekshiruvidan keyin (daqiqalar–soatlar) ishlay boshlaydi. Bekor qilsangiz — hech narsa sarflanmaydi.

**7. To'xtatish:** "<reklama nomi>ni to'xtat" yoki "oxirgi reklamani to'xtat" deb yozing — yana tasdiq oynasi chiqadi.

**8. Natija:** "reklama natijalari" / "oxirgi 7 kun" deb yozing — sarf, nechta so'rov, bittasi qanchaga tushgani.

Per goal, what changes in step 4:
- `messages` (Direct): nothing more — tugma "Xabar yuborish", odam Direct'ga yozadi; so'rovlar Direct'da keladi, ularga tez javob bering (birinchi soat muhim).
- `lead_form`: forma ism + telefon so'raydi, xohlasangiz bitta savol qo'shamiz ("Qaysi sanaga?"); lidlar Meta'ning lid bo'limiga tushadi — kim qo'ng'iroq qilishini oldindan kelishing.
- `link_clicks`: havolani yozing (sayt yoki https://t.me/… bot).
- `profile_visits`, `engagement`, `reach`, `impressions`, `ad_recall`: faqat post, joy va pul.
- `video_views`, `video_views_2s`: faqat video (Reels yoki video fayl).

## Warnings — the tools check the settings for you

`ads_check` and `ads_boost_prepare` return `warnings` when a setting doesn't fit the goal or the place: a radius under 3 km; a pin more than 60 km from Tashkent ("filial shu yerdami?"); impressions over a wide area; brand recall on a small budget; a Direct / lead / link goal under 2$ a day or under 3 days; retargeting with a small radius, a tiny audience (under 1000) or an awareness goal. Show every warning to the client **before** they confirm, in plain words, and ask: keep it or change it. Never hide one and never "fix" the client's setting silently.

## What can go wrong — say it before it happens, plainly

- **Meta tekshiruvi:** yoqilgandan keyin reklama bir necha daqiqadan bir necha soatgacha tekshiriladi; rad etilsa sababini aytamiz.
- **Post boost qilinmaydi:** mualliflik huquqli musiqa, interaktiv stikerlar yoki xarid belgisi bo'lsa Meta boost qilishga ruxsat bermaydi — boshqa post tanlaymiz.
- **Kichik radius / tor auditoriya** — reklama sekin ketadi yoki qimmatlashadi; 3 km dan kichik radiusni tavsiya qilmang.
- **Meta so'rov chegarasi:** hisob hali Meta'ning eng past API darajasida — hisobotlar ba'zan 1 soatga to'xtaydi (`ads-analysis`).
- **To'lov:** kartada qarz qolsa yoki to'lov o'tmasa, Meta hamma reklamani to'xtatadi.
- **Direct so'rovlari** hali CRM'ga avtomatik tushmaydi — so'rovlarni Direct'da sanash kerak.
- **"Profilga tashrif"** natijasi Meta hisobotida 0 ko'rinishi mumkin — profilga o'tishni bosishlar (link clicks) bilan o'lchaymiz.
- **Ad recall / katta auditoriya** kichik byudjetda ishlamasligi mumkin.

## Never

- Promise results ("100 ta lid bo'ladi") — only this account's past numbers, marked "taxmin".
- Launch or pause from this skill — preparing is `ads-launch`, starting and stopping are the client's buttons.
