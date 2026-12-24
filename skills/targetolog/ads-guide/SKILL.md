---
name: ads-guide
description: "Guiding the client through Meta ads when they ask — including how to do it step by step in Telegram (sending a location pin, a video as a file, what to write, what the agent asks, the confirm buttons): which ad types (goals) we can launch and how they differ (reach vs impressions, ThruPlay vs 2-second views, Direct vs lead form…), which ad puts leads into the CRM (only the lead form — \"CRMga tushadigan target\", \"lid mijozlar tushadigan qilib\"), retargeting (qayta ko'rsatish: who can be shown the ad again, which audience the agent makes itself and which the client makes in Ads Manager, ready messages per goal), which one fits their aim, what each costs on this account, where the ad can be shown (point + radius, city, region, country), what the client must decide, and what can go wrong. Teaching and choosing — not launching."
version: 1.1.0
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
- "CRMga tushadigan target", "lid mijozlar tushadigan qilib target yoq", "lidlar voronkaga tushsin" — the "Leads into the CRM" section below: only a lead-form ad puts leads in the CRM.
- "Retarget qanday yoqiladi?", "bizni ko'rganlarga qayta ko'rsat", "issiq auditoriya", "formani ochib ketganlarga" — the Retargeting section below.
- Not for results of running ads (that is `ads-analysis`).

## How to answer

1. **Answer the question asked, in plain Uzbek, short.** "Farqi nima" → the difference in 2-4 lines and one example; "qanday turlar bor" → the menu below, grouped, one line each. Never a lecture; no English jargon without the Uzbek word next to it the first time ("qamrov (reach)").
2. **Tie it to this account's own numbers**, not internet averages: `ads_report` (90 days) or the `ads_history` / `ads_log` notes — e.g. a Direct conversation about $0.35, 1 000 reach about $0.07, a profile visit about half a cent (check them again: prices move). Never a price from another account or a general figure from memory. No numbers yet → say they come after the first test.
3. **Recommend one** for the client's aim (first) and say why in one line; the others after it.
4. **End with the one decision you need** ("Qaysi postni?", "Kuniga qancha?") and offer to plan it — nothing is made in the ad account until the client says yes and taps the button, and they say whether it is made switched on or paused.

## The menu — what we can launch (ads_boost_prepare `goal`)

**Sotuv va so'rov (eng muhimi — bron shulardan keladi)**
- `messages` — **Direct'ga xabar**: odam reklamani bosib Direct'ga yozadi. Bu hisobda eng arzon so'rov. Avto ijara uchun birinchi tavsiya.
- `lead_form` — **Lid forma**: Instagram ichida ism va telefon qoldiradi, saytga chiqmaydi. Lidlar CRM voronkasiga (Murojaatlar) o'zi tushadi — CRMga tushadigan yagona tur. Menejer qo'ng'iroq qiladi. Privacy sahifasi va Meta'ning lid shartlari kerak (bizda bor).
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

**🎯 Qayta ko'rsatish (retargeting)** — alohida maqsad emas, har qanday maqsadga qo'shiladi: reklama FAQAT sizni allaqachon biladiganlarga chiqadi. To'liq tushuntirish va namunalar — "Retargeting" bo'limida pastda.

**Nimadan tuziladi:** profildagi post yoki Reels (boost); yoki mijoz yuborgan video / rasm — profilga joylanmaydi (yashirin reklama). Video maqsadlari faqat video bilan.

**Qayerga:** 📍 lokatsiya atrofida 1-80 km (standart 15 km; filial yoki istalgan nuqta); shahar markazidan (Toshkent, Samarqand, Buxoro — istalgan radius); butun shahar yoki shahar + 17-80 km; butun viloyat ("Toshkent viloyati"); butun O'zbekiston. "Toshkent" — shahar yoki viloyat, so'rab aniqlash.

**Qayerda ko'rinadi (joylashuv):** standart — Instagram'ning hammasi: lenta + Reels + Stories (Meta pulni qayerda yaxshi ishlasa o'sha yerga beradi — odatda eng arzon). Kerak bo'lsa faqat tanlanganlari: `positions` — `feed` (lenta), `reels`, `stories`, yoki ikkitasi (masalan faqat Reels + Stories). Reels / Stories uchun vertikal 9:16 video yoki rasm (1080×1920) kerak; gorizontal fayl bilan agent ogohlantiradi. Faqat bitta joy tanlash auditoriyani toraytiradi va narxni oshirishi mumkin — sinov uchun yoki video faqat vertikal bo'lsa. Facebook ham qo'shilsa, o'sha joylar Facebook'da ham tanlanadi. Telegram'da: "...faqat Reels va Stories'da".

**Kimga:** standart — Meta o'zi topadi (Advantage+), 18+. Yosh yoki jinsni faqat kerak bo'lsa toraytirish; tor auditoriya qimmatlashadi.

**Pul:** byudjet — kunlik summa × kunlar, umumiy chegara qat'iy; avval faqat reja tuziladi, kabinetda hech narsa yaratilmaydi; kampaniyani yaratish, yoqish va to'xtatish faqat mijozning tugmasi bilan. Yoqilgan holda yoki pauzada yaratilishini mijozning o'zi aytadi.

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

**6. Siz nima ko'rasiz:** avval reja chiqadi (post, maqsad, joy, kuniga × kun = jami chegara) — kabinetda hali hech narsa yaratilmagan. "Ha" deb, kampaniya **yoqilgan holda** yoki **pauzada** yaratilishini aytasiz. Keyin ikki tugma chiqadi: **✅ Tasdiqlash** / **❌ Bekor qilish**. Tasdiqlasangiz — kampaniya yaratiladi: yoqilgan holda bo'lsa, Meta tekshiruvidan keyin (daqiqalar–soatlar) ishlay boshlaydi; pauzada bo'lsa, siz "yoq" demaguningizcha ishlamaydi. Bekor qilsangiz — hech narsa yaratilmaydi va sarflanmaydi.

**7. To'xtatish:** "<reklama nomi>ni to'xtat" yoki "oxirgi reklamani to'xtat" deb yozing — yana tasdiq oynasi chiqadi.

**8. Natija:** "reklama natijalari" / "oxirgi 7 kun" deb yozing — sarf, nechta so'rov, bittasi qanchaga tushgani.

Per goal, what changes in step 4:
- `messages` (Direct): nothing more — tugma "Xabar yuborish", odam Direct'ga yozadi; so'rovlar Direct'da keladi, ularga tez javob bering (birinchi soat muhim).
- `lead_form`: forma ism + telefon so'raydi, xohlasangiz bitta savol qo'shamiz ("Qaysi sanaga?"); lidlar bir necha daqiqada CRM voronkasiga (Murojaatlar, manba «Target») o'zi tushadi — kim qo'ng'iroq qilishini oldindan kelishing.
- `link_clicks`: havolani yozing (sayt yoki https://t.me/… bot).
- `profile_visits`, `engagement`, `reach`, `impressions`, `ad_recall`: faqat post, joy va pul.
- `video_views`, `video_views_2s`: faqat video (Reels yoki video fayl).

## Leads into the CRM — only the lead form

The client's CRM gets ad leads **only from lead-form ads** (`lead_form`): it reads the Facebook page's lead forms every few minutes and puts each name + phone in its leads funnel (Murojaatlar, source «Target»). Direct messages, link clicks, profile visits, engagement, reach and video ads put **nothing** in the CRM.

So when the client asks for an ad whose leads land in the CRM — or says anything close: "CRMga tushadigan target", "lid mijozlar tushadigan qilib target yoq", "lidlar voronkaga / murojaatlarga tushsin", "mijozlar ro'yxatga o'zi tushsin" — recommend `lead_form` first and say it plainly, in the client's words:

> Lid formali target yoqamiz — shunda lidlar (ism va telefon) CRM voronkasiga o'zi tushadi. Direct yoki boshqa turdagi reklama lidlari CRMga tushmaydi.

- Give this account's own numbers next to it (`ads_report`): a lead-form lead costs more than a Direct conversation, but it is a name and a phone already in the CRM.
- The client still wants Direct (cheaper) → fine, but say its requests stay in Direct and are entered in the CRM by hand.
- `ads_boost_prepare` returned `fallback` (the lead form is not available, the ad was prepared for Direct) → tell the client these leads will **not** reach the CRM, and ask whether to wait until the lead form works.
- "Lead" alone, without the CRM, can still mean any request — ask in one line if unclear: "Lidlar CRMga tushsinmi (lid forma) yoki Direct'ga yozishsinmi?"

## Retargeting — qayta ko'rsatish

When the client asks how retargeting works or how to launch it, teach it in this order, short, in plain Uzbek. First call `ads_audiences` once, so you name the account's **real** audiences with their sizes instead of examples.

**1. The idea in two lines.** Retarget alohida reklama turi emas: maqsad o'sha-o'sha (lid forma, Direct, sayt), faqat **"Kimga"** o'zgaradi — yangi odamlar o'rniga sizni allaqachon ko'rgan odamlar. Use the client's own comparison:
- Lid forma — formani aytasiz; sayt — linkni tashlaysiz; **retarget — auditoriyani aytasiz** ("kimga qayta ko'rsatamiz").

**2. Whom we can show it again, and who makes that audience:**
- **Instagram profil auditoriyasi — men o'zim yarataman** (`retarget`): `engaged` — like, izoh, saqlash, Direct qilganlar (standart); `visited` — profilga kirganlar; `messaged` — Direct'ga yozganlar; `saved` — postni saqlaganlar; `all` — har qanday ta'sir. Muddat 30 / 60 / 90 / 180 / 365 kun (standart 90). Yaqinroq muddat — issiqroq, lekin kichikroq.
- **Kabinetdagi tayyor auditoriya — nomini aytsangiz ishlataman** (`audience_ids`): mijozlar telefon ro'yxati, video ko'rganlar, Direct'ga yozganlar va hokazo — `ads_audiences` ro'yxatidagilar. Name the ready ones from that list, biggest usable first, with their size; say which ones Meta marks too small.
- **Lid formani ochib, yubormaganlar** — eng issiq auditoriya, lekin uni men yarata olmayman: mijoz Ads Manager'da bir marta yaratadi (qadamlar pastda), keyin nomini aytsa men ishlataman.
- **Saytga kirganlar** — saytda Meta Pixel bo'lishi shart. `ads_audiences`'da sayt auditoriyasi bo'lmasa: "avval saytga Pixel o'rnatish kerak (WordPress'da Meta Pixel plagini yoki Google Tag Manager), keyin 1–2 hafta tashrifchilar yig'iladi". Never promise a website retarget without a website audience.
- **Mijozlar ro'yxati** (CRM'dagi telefonlar) — Ads Manager → Customer list, CSV yuklanadi; keyin nomi bilan ishlataman. Foydasi: eski mijozlarga yangi taklif, yoki ularni reklamadan chiqarib tashlash.
- **"Похожая аудитория" (lookalike) retarget emas** — bu sizga o'xshash *yangi* odamlar. If the client calls it retarget, say the difference in one line.

**3. Ready messages to copy — one per goal** (adapt the post, audience, city and money to what the client said; offer the one that fits their aim first):
> Lid forma: "Sportcar Reels'ini lid forma bilan, oxirgi 90 kunda profil bilan muloqot qilganlarga, Toshkent shahri, kuniga 4$, 5 kun"
> Direct: "Malibu videosini oxirgi 30 kunda Direct'ga yozganlarga qayta ko'rsat, Direct xabar uchun, butun Toshkent, kuniga 3$, 4 kun"
> Sayt: "‹saytingiz havolasi›ga, profilga oxirgi 60 kunda kirganlarga, kuniga 3$, 5 kun"
> Tayyor auditoriya: "«СРМ база» auditoriyasiga yangi yil aksiyasi Reels'ini Direct uchun ko'rsat, kuniga 2$, 7 kun"
> Ads Manager'da yaratilgandan keyin: "«Lid forma · ochib yubormagan · 30 kun» auditoriyasiga lid forma reklamasi, kuniga 3$, 5 kun"

Then — inside Batafsil, not in the visible part — say what happens, as in the Telegram steps: you ask only what is missing (post, goal, audience, city, money), the ad is planned (nothing is made in the ad account), Advantage+ is switched off so it goes **only** to that audience, and the campaign is made — switched on or paused, as the client says — only with the button.

**4. When the audience must be made by hand — Ads Manager steps** (give them only for the audience the client needs; Russian Ads Manager names in brackets):
1. Ads Manager → ☰ → **Audiences** (Аудитории) → **Create audience** (Создать аудиторию) → **Custom audience** (Индивидуально настроенная аудитория).
2. Manba: **Instant form** (Моментальная форма) — "opened but didn't submit" / "submitted"; **Website** — Pixel kerak; **Customer list** — CSV; **Video** — 25 / 50 / 75 / 95% ko'rganlar; **Instagram account** — buni men o'zim ham qila olaman.
3. Muddatni tanlang (lid forma uchun 30–90 kun) va aniq nom bering: "Lid forma · ochib yubormagan · 30 kun". Meta 1–2 soatda to'ldiradi.
4. Shu yerga nomini yozing — reklamani men tayyorlayman. O'zingiz yoqsangiz: ad set → Audience → Advantage+ auditoriyani o'chirib, original sozlamalarga o'ting → Custom audiences → shu auditoriya. Advantage+ yoqiq qolsa, Meta auditoriyani faqat "maslahat" deb oladi va yangi odamlarga ham ko'rsatadi.
5. **Exclude** (chiqarib tashlash): formani yuborganlar va mijozlar ro'yxati — bir odamga qayta pul to'lamaslik uchun. Buni hozircha faqat Ads Manager'da qilsa bo'ladi.

**5. Advice for a retarget ad** (one or two lines, only what fits):
- Matn boshqacha: bu odamlar sizni biladi — tanishtiruv emas, to'g'ridan-to'g'ri taklif: aniq narx, chegirma yoki bonus, muddat ("faqat shu hafta"), mijoz fikri.
- Byudjet: summani mijoz aytadi — "Kuniga qancha sarflamoqchisiz?". Never write that a sum is enough; suggest one only from this account's own cost per result (`ads_report`), and say so. The sums in the examples above only show how to write the message.
- Odamning shaxsiy holatiga ishora qilmang ("pulingiz yo'q", "mashinangiz buzilganmi, qarzingiz bormi") — Meta bunday matnni rad etadi; taklifning o'zini ayting.
- Chastota (bir odamga necha marta): 2–4 normal; 6 dan oshsa reklama zeriktiradi — yangi video kerak (`ads-analysis`).
- Auditoriya 1000 kishidan kam bo'lsa Meta deyarli ko'rsatmaydi — muddatni uzaytiring yoki ikkita auditoriyani birga oling.
- Butun shahar yoki viloyat bilan — kichik radius auditoriyani yana toraytiradi.

**What you cannot do — say it plainly, never pretend:** create a lead-form, website, video or customer-list audience; exclude an audience; install the Pixel. For those give the Ads Manager steps above, then use the audience by its name.

## Warnings — the tools check the settings for you

`ads_check` and `ads_boost_prepare` return `warnings` when a setting doesn't fit the goal or the place: a radius under 3 km; a pin more than 60 km from Tashkent ("filial shu yerdami?"); impressions over a wide area; brand recall on a small budget; a Direct / lead / link goal under 2$ a day or under 3 days; retargeting with a small radius, a tiny audience (under 1000) or an awareness goal. Show every warning to the client **before** they confirm, in plain words, and ask: keep it or change it. Never hide one and never "fix" the client's setting silently.

## What can go wrong — say it before it happens, plainly

- **Meta tekshiruvi:** yoqilgandan keyin reklama bir necha daqiqadan bir necha soatgacha tekshiriladi; rad etilsa sababini aytamiz.
- **Post boost qilinmaydi:** mualliflik huquqli musiqa, interaktiv stikerlar yoki xarid belgisi bo'lsa Meta boost qilishga ruxsat bermaydi — boshqa post tanlaymiz.
- **Kichik radius / tor auditoriya** — reklama sekin ketadi yoki qimmatlashadi; 3 km dan kichik radiusni tavsiya qilmang.
- **Meta so'rov chegarasi:** hisob hali Meta'ning eng past API darajasida — hisobotlar ba'zan 1 soatga to'xtaydi (`ads-analysis`).
- **To'lov:** kartada qarz qolsa yoki to'lov o'tmasa, Meta hamma reklamani to'xtatadi.
- **Direct so'rovlari** CRM'ga tushmaydi — CRMga faqat lid forma lidlari tushadi; Direct so'rovlarini Direct'da sanash va CRMga qo'lda kiritish kerak.
- **"Profilga tashrif"** natijasi Meta hisobotida 0 ko'rinishi mumkin — profilga o'tishni bosishlar (link clicks) bilan o'lchaymiz.
- **Ad recall / katta auditoriya** kichik byudjetda ishlamasligi mumkin.

## Never

- Promise results ("100 ta lid bo'ladi") — only this account's past numbers, marked "taxmin".
- Put a made-up price, site, audience or targeting in an example: a price only from the client's own price list or brief (`content_find`), otherwise "‹narx›"; the site only as the client gives it in this chat — otherwise "‹saytingiz havolasi›" and ask (an address in your notes may be an internal system, not the shop's public site); audiences only from `ads_audiences` or the kinds in "Retargeting". Meta cannot target "wrote but did not rent" or any other CRM state — that needs a customer list made by hand.
- Launch or pause from this skill — preparing is `ads-launch`, starting and stopping are the client's buttons.
