# Marketolog — Hermes Agent

[Hermes Agent](https://github.com/NousResearch/hermes-agent) (Nous Research) asosidagi marketolog agent.
Docker'da ishlaydi, web dashboard: **https://marketolog.turkishbaby.uz**

**Hozirgi sozlama (2026-10-20):** oltita profil — marketolog, analitik, content-maker, copywriter, designer, targetolog.
Hamma agent — Claude obunasi (`anthropic`, `claude-sonnet-5-5`, `CLAUDE_CODE_OAUTH_TOKEN`; `apply-env.sh` har agentga faqat
o'ziga kerakli kalitlarni yozadi). AI rasm generatori ulanmagan: designer rang, gradient, matn, logo va mijoz fotolari bilan
ishlaydi, AI rasm kerak bo'lsa shuni aytadi va prompt beradi. Gemini butunlay olib tashlangan; YouTube videolari ko'rilmaydi
(Instagram, TikTok va fayllar ko'riladi; YouTube'dan faqat qidiruv va raqamlar). Ovoz — ElevenLabs (TTS); ovozni matnga (STT) — `OPENROUTER_API_KEY` bo'lsa OpenRouter orqali ElevenLabs Scribe v3, bo'lmasa to'g'ridan-to'g'ri ElevenLabs. Yangi kitob
chatdan kutubxonaga qo'shilmaydi (`book_ingest` Gemini edi) — mavjud kitoblar o'qiladi.

## Tuzilma

| Fayl | Vazifasi |
|---|---|
| `docker-compose.yml` | `marketolog-hermes` konteyneri (gateway + dashboard), port `127.0.0.1:9119` |
| `.env` | Dashboard login/parol, public URL (git'ga tushmaydi, namuna: `.env.example`) |
| `data/` | Hermes ma'lumotlari: `config.yaml`, sessiyalar, xotira, skill'lar (git'ga tushmaydi) |
| `data/.env` | Kalitlar va mijoz sozlamalarining yagona joyi (o'zgartirgach `sh apply-env.sh`) — API kalitlar va Telegram botlari: `CLAUDE_CODE_OAUTH_TOKEN`, `TAVILY_API_KEY`, `APIFY_TOKEN`, `ELEVENLABS_API_KEY`, `TELEGRAM_<AGENT>_BOT_TOKEN` (har agentga alohida bot), `TELEGRAM_ALLOWED_USERS`; o'z Instagram akkaunti — `INSTAGRAM_ACCESS_TOKEN`, `INSTAGRAM_APP_SECRET`, `INSTAGRAM_USERNAME`, `COMPANY_NAME`; o'z reklama kabineti — `META_ADS_ACCESS_TOKEN`, `META_AD_ACCOUNT_ID`, `META_PAGE_ID` (namuna: `data.env.example`) |
| `data/client/` | Standart mijoz: nomi va akkaunti `data/.env` da (`COMPANY_NAME`, `INSTAGRAM_USERNAME`; `client.json` — zaxira) + har agent uchun profil (brend, auditoriya, xizmatlar, nima ishlaydi; dizaynerga brend kit) + `brand/` (logo, brend shrifti) — git'ga tushmaydi, namuna: `client.example/` |
| `data/fonts/` | Dizayner matn qatlami shriftlari (Google Fonts: Inter, Manrope, Rubik, Nunito, Oswald, Bebas Neue, Playfair Display, Roboto Slab, EB Garamond, Lobster) — `install.sh` yuklaydi |
| `knowledge/<profil>/`, `knowledge/shared/` | Kitob va video darslik kutubxonalari — `data/` dan tashqarida, git'da (`inbox/` dan tashqari); konteynerga `/opt/marketolog/knowledge` sifatida ulanadi (pastda batafsil) |
| `apply-env.sh` | `data/.env` o'zgargach: kalitlarni ishchi agentlarning `.env` iga tarqatadi (Telegram, `INSTAGRAM_*`, `META_*`, `COMPANY_NAME`, `CLIENT_CITY`, `TIMEZONE` dan tashqari — ularni toollar `data/.env` dan o'zi o'qiydi), SOUL'larni yangilaydi, restart qilib `telegram connected` ni kutadi; Kanban'da ish ketayotgan bo'lsa to'xtaydi |
| `install.sh` | Toza o'rnatish (shablon): oltita profilni hozirgi tuzilmada quradi (shriftlar ham; rasm generatori yo'q) |
| `nginx/marketolog.turkishbaby.uz.conf` | Serverdagi nginx konfig nusxasi (HTTPS, WebSocket, login rate-limit) |
| `profiles/<profil>/SOUL.md` | Profillarning xarakteri — **shablon** (mijoz ma'lumotisiz, `{{CLIENT_*}}` joylari bilan). Marketolog: Hermes id `default`, ko'rinadigan nomi `marketolog` |
| `profiles/render_souls.py` | SOUL shablonlari + `data/client/` → ishlaydigan `data/SOUL.md`, `data/profiles/<profil>/SOUL.md` |
| `plugins/` | Ishchi agentlarning toollari, har profilga alohida papka: `analitik/analitik/`, `content-maker/content_maker/` (video), `copywriter/copywriter/`, `designer/designer/` (rang / mijoz rasmi ustiga matn, format tekshiruvi), `targetolog/targetolog/`, `marketolog/marketolog/` (`ads_activate`), umumiy `shared/` (baza, hujjatlar, kutubxona, Instagram/YouTube, Meta reklama kabineti, Apify); `deploy.sh` yig'ib o'rnatadi (pastda batafsil) |
| `locales/uz.yaml` | Hermes tizim xabarlarining o'zbekcha tarjimasi (to'xtash/yonish, yangi suhbat, tasdiq tugmalari, xatolar, band holat, Kanban xabarlari — 185 qator; qolgani inglizcha). `apply-env.sh` har profilga nusxalaydi, til — `display.language: uz`. Agentga boradigan matnlar (`gateway.kanban.wake.*`) ataylab inglizcha. Kanban xabarlarida doska nomi ("[default]") va vazifa raqami yo'q — faqat agent: "✔ @copywriter tayyor — …". Ovozli xabar matni chatga qaytarib yozilmaydi (`stt.echo_transcripts: false`), "💾 Self-improvement review" xabarlari ham chiqmaydi (`display.memory_notifications: off` — xotira jimgina yangilanadi), ikkalasi `install.sh` da |
| `skills/` | Skill'lar, har profilga alohida papka: `analitik/` (bo'limlar), `content-maker/`, `copywriter/`, `designer/`, `targetolog/`, `marketolog/`, umumiy `shared/` — konteynerga `/opt/marketolog/skills` sifatida (faqat o'qish) ulanadi, har profil faqat o'z papkasini ko'radi |

## Yangi serverga o'rnatish (shablon)

Repo (yopiq, private): profillar, skill'lar, pluginlar, har platformadagi yoqilgan/o'chirilgan toollar, ishchilardan
olib tashlangan standart skill'lar, model, ovoz (STT), Kanban, kutubxona (`knowledge/` — kitoblar faqat konspekt sifatida, asl fayllarsiz).
Kirmaydi: mijoz ma'lumotlari, baza, xotira, suhbatlar, agent o'zi yaratgan skill'lar, kalitlar.

Repo yopiq, shuning uchun yangi serverga avval kalit: `ssh-keygen -t ed25519 -N "" -f ~/.ssh/id_ed25519`, chiqqan
`~/.ssh/id_ed25519.pub` ni GitHub'da repo → Settings → Deploy keys ga qo'shing (faqat o'qish yetadi).

```bash
git clone git@github.com:TurdibekovBegzod/marketolog.git && cd marketolog
cp .env.example .env                              # dashboard login/parol, secret, domen
mkdir -p data && cp data.env.example data/.env    # API kalitlar, Telegram bot tokeni va ruxsat berilgan ID'lar
cp -r client.example data/client                  # ixtiyoriy: standart mijozni to'ldiring (yoki keyin)
docker compose up -d
sh install.sh                                     # oltita profilni quradi, pluginlar, SOUL, qayta ishga tushirish
```

`install.sh` qayta ishga tushirsa ham bo'ladi (sozlamalarni joyiga qo'yadi). O'zgaruvchilar: `MODEL` (standart
`claude-sonnet-5-5`), `PROVIDER` (`anthropic`), `TZ_NAME` (`Asia/Tashkent`), `TRUSTED_PROXY` (`172.31.99.1`), `CONTAINER`.
Bitta Telegram bot ikki serverda bir vaqtda ishlay olmaydi — eski serverni avval to'xtating.

**Claude obunasi.** Kompyuteringizda `claude setup-token` → chiqqan tokenni `data/.env` ga `CLAUDE_CODE_OAUTH_TOKEN=`
qatoriga → `sh apply-env.sh` (har agentga yoziladi). Yoki serverda:
`docker exec -it -u hermes -e HOME=/opt/data marketolog-hermes hermes auth add anthropic --type oauth`. Hermes hujjatiga
ko'ra obuna yo'li faqat Claude Max + qo'shimcha (extra usage) kreditlar bilan ishlaydi; bo'lmasa `ANTHROPIC_API_KEY` kerak.

**Mijozni almashtirish yoki qo'shish:** nomi, Instagram akkaunti va tokeni — `data/.env` da (`COMPANY_NAME`,
`INSTAGRAM_USERNAME`, `INSTAGRAM_ACCESS_TOKEN`), brend tavsifi — `data/client/` fayllarida; keyin `sh apply-env.sh`
(faqat SOUL'lar: `python3 profiles/render_souls.py`, `--check` — faqat solishtiradi). SOUL'ni o'zgartirish ham shu yo'l bilan: `profiles/<profil>/SOUL.md` shablonini
tahrirlab, `render_souls.py` ni ishga tushiring (to'g'ridan-to'g'ri `data/.../SOUL.md` ni tahrirlamang).

**Ma'lumotlari bilan ko'chirish** (shablon emas, hozirgi tizimning to'liq nusxasi): eski serverda `hermes backup`
(zip, ichida kalitlar ham bor — git'ga qo'ymang), yangi serverda `docker compose up -d` dan keyin `hermes import <zip>`. Kutubxonalar va kitoblar zip'ga kirmaydi — ular
git'da keladi (`chown -R 10000:10000 knowledge` — `install.sh` qiladi).

Nginx: `nginx/marketolog.turkishbaby.uz.conf` ni namuna qilib oling, `/etc/nginx/sites-available/` ga qo'ying,
`sites-enabled` ga link qiling va `certbot --nginx -d <domen>` bilan SSL oling.

## Kanban jamoasi

Agentlar Kanban doskasi orqali ishlaydi: har bir rol — alohida Hermes profili
(o'z `SOUL.md`, toollari, skill'lari va `.env` kalitlari bilan). Doska: dashboard → **Kanban** tabi.

| Profil | Roli | Toollar |
|---|---|---|
| **marketolog** (Hermes id: `default`) | Jamoa rahbari va Telegram bot: foydalanuvchi faqat unga yozadi. Vazifani bo'ladi, `kanban_create` bilan agentlarga beradi, natijani tekshiradi, tuzatish so'raydi (`kanban_request_changes`), tayyor matnni foydalanuvchiga yuboradi; targetolog tayyorlagan boost'ni foydalanuvchi tugma bilan tasdiqlagach yoqadi (`ads_activate`). Kontentni o'zi yozmaydi, bazani o'qimaydi | Telegram'da: kanban, web, file, vision, stt, cronjob, memory, ads (faqat `ads_activate`); terminal, code_execution, computer_use, delegation, browser, image_gen o'chirilgan. Repodagi skill'lar yo'q |
| `analitik` | Tahlil, bo'limlar bo'yicha: shaxsiy akkaunt (statistika, audit, chiqqan postlar natijasi), raqobatchilar (akkaunt, Reels, Meta Ad Library reklamalari), target tarixi (o'z reklamalarimiz oylar bo'yicha, faqat o'qish), trendlar va video tadqiqot, haftalik umumiy hisobot. Faqat kerakli bo'limni, kerakli qismini, kerakli odamga | `analitik` plugini (instagram, youtube, `meta_ads`, `ads_report` — faqat o'qish, video_watch, content, documents), skill'lar: `skills/analitik/` + `skills/shared/` |
| `content-maker` | Content plan, video ssenariy (caption bilan), AI prompt, video darsliklar; raqamlar va tadqiqotni analitikning eslatmalaridan oladi | `content_maker` plugini (video, library, content, documents), skill'lar: `skills/content-maker/` + `skills/shared/` |
| `copywriter` | Yakuniy matn, ikki rejim: kontent (caption, karusel, foydali post, keys, bio) va sotuv (Meta reklama, landing, VSL, taklif, Direct ketma-ketligi); boshqalar matnini tahrirlash; raqobatchilar va izohlar — analitikdan | `copywriter` plugini (content, documents, library; tadqiqot toollari yo'q), skill'lar: `skills/copywriter/` + `skills/shared/` |
| `designer` | Statik vizual: Instagram post, karusel slaydlari, story va Reels muqovasi, reklama kreativi, banner — vizual g'oya, ranglar, rang / gradient / mijoz fotosi ustiga aniq matn va logo, format tekshiruvi, brend kit; AI rasm generatori yo'q — AI rasm kerak bo'lsa aytadi va prompt beradi | `designer` plugini (design, content, documents, library, instagram), skill'lar: `skills/designer/` |
| `targetolog` | O'z Meta reklama kabineti: ishlayotgan reklamalar natijasi va nima to'xtatiladi / davom etadi / kengaytiriladi, o'z postini boost qilish (to'xtatilgan holatda tayyorlaydi — yoqish faqat foydalanuvchi tugmasi bilan), auditoriya, byudjet, kampaniya rejasi | `targetolog` plugini (ads, `instagram_insights`, `content_find`, `content_note_save`, `document_read`, `document_create`, `spreadsheet_create`), skill'lar: `skills/targetolog/` |
| story-maker | Keyin qo'shilishi mumkin; hozircha uning ishi `content-maker` ga beriladi | — |

Agentlar o'zaro vazifa zanjiri (`parents`: keyingi vazifa oldingisining natijasini oladi), izohlar
(`kanban_comment`) va biriktirilgan fayllar (`kanban_attach`) orqali gaplashadi.

### Telegram

Har agentning o'z boti bor (`data/.env`: `TELEGRAM_MARKETOLOG_BOT_TOKEN`, `TELEGRAM_ANALITIK_BOT_TOKEN`, `TELEGRAM_CONTENT_MAKER_BOT_TOKEN` (yoki
`TELEGRAM_CONTENT_MANAGER_BOT_TOKEN`), `TELEGRAM_COPYWRITER_BOT_TOKEN`, `TELEGRAM_DESIGNER_BOT_TOKEN`,
`TELEGRAM_TARGETOLOG_BOT_TOKEN`; `TELEGRAM_ALLOWED_USERS` — faqat ro'yxatdagi foydalanuvchilar, hamma botga bir xil).
Hermes tokenni faqat `TELEGRAM_BOT_TOKEN` nomidan o'qiydi: `sh apply-env.sh` har tokenni o'z profilining `.env` iga shu
nom bilan yozadi (Marketolog'niki — `data/.env` ning o'zida, qatorni skript yozadi), bitta token ikki agentda bo'lsa
to'xtaydi (Telegram polling to'qnashadi). Bitta gateway hammasini ko'taradi (`gateway.multiplex_profiles`); logda
`✓ telegram connected` (Marketolog) va `✓ telegram connected (profile: <agent>)`.

- **Marketolog boti — jamoa.** Bir nechta agent kerak bo'lgan ish shu yerda: Marketolog vazifa yaratadi → dispatcher
  ishchini ishga tushiradi → ishchi `kanban_complete` da tayyor ishning to'liq matnini (`metadata.text`) va fayllarini
  (`artifacts`) qaytaradi → fayllar chatga o'zi yuboriladi, Marketolog uyg'onib matnni foydalanuvchiga yuboradi.
- **Agentning o'z boti — faqat o'z ishi.** U yerda Kanban yo'q; agent faqat jamoa jadvalidagi o'z qatorlarini to'liq
  bajaradi va fayllarni chatga yuboradi (designer — tayyor PNG, content-maker — hujjat), boshqa agent ishini so'rashsa
  bir qatorda kimniki ekanini aytib Marketolog botiga yo'naltiradi (SOUL'larda "Your own Telegram bot"). Botdagi toollar
  (`platform_toolsets.telegram`) — Kanban'dagi o'z toollari bilan bir xil, `delegation` va `kanban` siz, ovoz uchun `stt`
  bilan; targetolog botida yana `ads_activate` (boost'ni tasdiq tugmasi bilan yoqish) — u Kanban'da o'chiq.
- **Jamoa guruhi** (`TELEGRAM_TEAM_GROUP` — hamma botlar admin bo'lgan guruh; botlarga admin berilganda Telegram uni
  supergroup'ga aylantiradi va ID `-100…` ga o'zgaradi — `team_room.py` buni logga yozib, yangisiga o'tadi). Har buyruq,
  qaysi chatdan kelmasin, shu guruhda odamlar suhbati kabi ko'rinadi. Agentlar ish davomida o'zi gapiradi —
  `team_post` tooli (`shared/common/team_chat.py`, faqat Kanban'da): "Topshiriqni oldim…", "@content-maker rejasida sana
  xato ekan, to'g'riladim", "Tayyor, A variantni tavsiya qilaman". Kod (`plugins/marketolog/marketolog/team_room.py`,
  `live_status` oqimida, LLM'siz) faktlarni qo'shadi: Marketolog boti — "Yangi topshiriq: …", kim nima oldi, "qayta
  ko'ring" izohlari, "Hammasi tayyor"; agent boti — savoli, natija matni va fayllari (agent ish davomida hech narsa
  yozmagan bo'lsa — xulosasi ham). Shaxsiy chatda Marketolog qisqa: kimga nima berildi. Guruhda oddiy xabarga Marketolog javob
  beradi, @mention qilingan agent boti — o'zi (ishchilarda `TELEGRAM_REQUIRE_MENTION=true`, `apply-env.sh` yozadi;
  boshqa bot mention qilinsa Marketolog jim — Hermes'ning `exclusive_bot_mentions`). Guruh hamma botning home
  channel'i ham (`TELEGRAM_HOME_CHANNEL`, `apply-env.sh` yozadi — cron natijalari shu yerga; aks holda Hermes har yangi
  suhbatda "/sethome" ni so'raydi).
- **Suhbat limiti** (ChatGPT kabi, `CHAT_CONTEXT_LIMIT`, standart 128 000 token): har chat sessiyasining konteksti
  (oxirgi so'rovning prompt tokenlari) hisoblanadi; 80% da bir marta ogohlantiradi, limitda bot javob bermaydi va faqat
  "/new yuboring" deydi, `/new` dan keyin suhbat noldan boshlanadi (`shared/common/context_limit.py`, hamma botda;
  Kanban natijalari bloklanmaydi). Hermes Telegram suhbatini o'zi yangilamaydi va system prompt'ni suhbatning birinchi
  xabaridagi holatida muzlatadi. Shuning uchun SOUL o'zgargandan keyin har ochiq suhbat keyingi xabarda o'zi
  yangilanadi (Hermes'ning `/new` i bilan, "🔄 Jamoa ko'rsatmalari yangilandi" deb) — shu chatda Kanban ishi ketayotgan
  bo'lsa, u tugagach.

**Reklama pulini faqat foydalanuvchi yoqadi.** targetolog reklamani faqat **reja** qilib tayyorlaydi (`ads_boost_prepare`:
sozlamalar Meta'ning o'z tekshiruvidan o'tadi, jami limit kuniga × kun — `lifetime_budget`) va `boost_id` + preview
qaytaradi — **kabinetda hech narsa yaratilmaydi**. Marketolog rejani yuboradi va so'raydi: "Kampaniyani yarataymi?
Yoqilgan holda yoki pauzada?". Foydalanuvchi "ha" deb holatini o'zi aytgach, `ads_activate` (`start`: `active` yoki
`paused`) chaqiriladi va Hermes Telegram'da sozlamalar va tanlov yozilgan tasdiq tugmalarini chiqaradi; tugmadan keyingina
kampaniya yaratiladi. Pauzada yaratilgan kampaniya foydalanuvchi "yoq" demaguncha yonmaydi — yoqish yana alohida tugma bilan.
Tugma faqat o'zi ko'rsatgan tanlov uchun hisoblanadi (pauzaga bosilgan tugma bilan yoqib bo'lmaydi). Ikki qulf (`plugins/shared/ads/boost.py`): `pre_tool_call` → Hermes'ning tasdiq tugmalari (plugin qoidasida
"smart" LLM tasdig'i ishlamaydi, javob bo'lmasa, cron va one-shot'da bloklanadi); `post_approval_response` shu boost
uchun bosilgan tugmani yozadi — tool tugmasiz ishlamaydi (yolo/approve rejimlari ham yozuv qoldirmaydi).

**Jonli holat.** Kanban ishi ketayotganda chatda "yozmoqda…" turadi. Marketolog'ning "Vazifa berildi" javobidan ~20 soniya keyin bitta "⏳ Jamoa ishlayapti · N daqiqa" kartasi chiqadi va joyida yangilanadi: har vazifa bitta qator (✅ tayyor, ▶️ ishlayapti va uning oxirgi qadami, ❓ savol, 🕓 navbatda), agent nomi "@"siz. Karta ish davomida doim chatning oxirgi xabari bo'lib turadi: Marketolog shu chatga nimadir yozsa (javob, savol, fayl), 3 soniyadan keyin karta uning ostiga qayta yuboriladi, eskisi o'chiriladi; foydalanuvchining xabariga 90 soniyada javob kelmasa ham ko'chadi. Ish tugagach karta bitta qatorga qisqaradi: "✅ Jamoa ishni tugatdi · 12 daqiqa · 2 agent". Shaxsiy chatda Hermes'ning "✔ @analitik tayyor — …" xabari yuborilmaydi, qadam fayllari Marketolog'ning yakuniy javobidan keyin keladi (`quiet_done.py`; javob 5 daqiqada kelmasa, fayl o'zi ketadi). Ishchilar qadamlarini `plugins/shared/common/progress.py` (`pre_tool_call` hook) `data/kanban/progress/` ga yozadi, Marketolog plugini (`live_status.py`) gateway ichida Telegram'ga chiqaradi. **Dublikat fayl yo'q:** ishchi `artifacts` bilan yuborgan faylni Marketolog `MEDIA:` qatori bilan qayta jo'natmaydi (`media_dedup.py`). Ovozli xabar — ElevenLabs Scribe, til avtomatik aniqlanadi.

### analitik

Tahlil — bo'limlarga bo'lingan, har bo'lim o'z skill'i (`skills/analitik/<bo'lim>/`). Hamma narsani "har ehtimolga"
tahlil qilmaydi: vazifada kim uchun va qaysi savol yozilgan bo'ladi ("For: copywriter — …"), analitik faqat o'sha
bo'limni va faqat o'sha qismni qiladi va natijani o'sha odamga moslab beradi (content-maker'ga — ishlagan mavzu va
hook'lar, copywriter'ga — takliflar va mijoz so'zlari, designer'ga — vizual namunalar, foydalanuvchiga — xulosa va
3 qadam). Topganini umumiy bazaga eslatma qilib saqlaydi — boshqa agentlar uni o'zi o'qiydi; yangi tahlil kerak
bo'lsa, `metadata.needs` (owner `analitik`) orqali Marketolog'dan so'raydi.

| Bo'lim | Skill | Toollar | Eslatma |
|---|---|---|---|
| Shaxsiy akkaunt | `instagram-analytics` | `instagram_insights` (bepul) | `account_audit`, reja postlarining `result` i |
| Raqobatchilar | `competitor-analysis` | `instagram_profile/posts/reels`, `meta_ads` (Apify, pulli) | `competitor` |
| Target tarixi | `ads-history` | `ads_report` — faqat o'qish (toolset `ads_read`); to'xtatish va boost — targetolog'da | `ads_history` |
| Trendlar va video | `social-media-research` | `youtube_*` (faqat qidiruv va raqamlar), `video_watch`, `video_study` (YouTube'siz), `web_search` | `trend` |
| Haftalik hisobot | `weekly-report` | yuqoridagilar | har bo'lim o'z eslatmasiga |

**Yangi bo'lim qo'shish:** `skills/analitik/<bo'lim>/SKILL.md` (qachon, qaysi toollar, natija formati, qaysi
eslatmaga saqlanadi), `profiles/analitik/SOUL.md` dagi "Your sections" jadvaliga qator, Marketolog SOUL'ida
"the analitik's sections" ro'yxatiga qator; yangi tool kerak bo'lsa — `plugins/analitik/analitik/__init__.py` va
`install.sh` dagi toolset'lar. Agent tayyor bo'lim yo'q ishni eng yaqin bo'lim qoidasi bilan qiladi va yangi bo'lim
kerakligini aytadi. Mijoz: `data/client/analitik.md` (raqobatchilar, raqamlarda nima muhim).

### content-maker

Standart mijoz (`data/client/`) va boshqa mijozlar uchun Instagram/YouTube kontent: content plan, Reels va YouTube ssenariylari (caption bilan), AI prompt, video darslar. Akkaunt raqamlari, raqobatchilar va trendlar — analitikning eslatmalaridan.

| Sozlama | Qiymati |
|---|---|
| Xarakter va brend brifi | `profiles/content-maker/SOUL.md` |
| Model | `claude-sonnet-5-5` (Claude obunasi, hamma profil bir xil) |
| O'chirilgan toollar | `computer_use`, `terminal`, `cronjob` |
| Qo'shimcha yoqilgan toollar | `video`, `stt`; `content_maker` plugini: `video_watch` (namuna video, darslar), `library`, `content`, `documents` |
| Ovoz → matn | `OPENROUTER_API_KEY` bo'lsa — OpenRouter orqali ElevenLabs Scribe v3 (`sh apply-env.sh` yoqadi); bo'lmasa ElevenLabs Scribe v2, spikerlarni ajratish yoqilgan |
| Skill'lar | repodan (`skills/content-maker/`, `skills/shared/`): `content-plan`, `video-script`, `ai-video-prompt`, `knowledge-library`, `video-deep-analysis`; lokal (7): humanizer, blocked-page-recovery, baoyu-infographic, pdf, docx, notion, xlsx |

Kerakli kalitlar (`data/.env` ga yoziladi, `sh apply-env.sh` `data/profiles/content-maker/.env` ga tarqatadi): `CLAUDE_CODE_OAUTH_TOKEN`, `TAVILY_API_KEY`, `APIFY_TOKEN`,
`ELEVENLABS_API_KEY` (kalit IP bilan cheklangan bo'lsa — server IP'sini ElevenLabs'da ruxsat bering), Notion uchun `NOTION_API_KEY`.
Instagram kalitlari (`INSTAGRAM_*`) faqat `data/.env` da turadi — analitikning `instagram_insights` i profil `.env` ida topmasa, o'sha yerdan oladi.

Noldan yaratish: `sh install.sh`. SOUL — `profiles/content-maker/SOUL.md` shablonidan `profiles/render_souls.py` yig'adi.

### targetolog

Mijozning o'z Meta reklama kabineti (Facebook / Instagram reklama). Faqat keraklilari: web, kutubxona, Apify, terminal,
standart skill'lar yo'q.

| Sozlama | Qiymati |
|---|---|
| Xarakter | `profiles/targetolog/SOUL.md` (pul qoidalari, natija formati), mijoz: `data/client/targetolog.md` (lidlar qayerga boradi, sotuv iqtisodi) |
| Yoqilgan toollar | ads (`ads_report`, `ads_pause`, `ads_boost_prepare`), instagram (`instagram_insights`), content (`content_find`, `content_note_save`), documents (`document_read`; `document_create` — tahlil Word/PDF; `spreadsheet_create` — Excel), file, vision, skills, memory, todo |
| Skill'lar | `ads-analysis`, `ads-launch` (`skills/targetolog/`) |
| Baza | boost'lar va amallar jurnali — `data/ads/ads.db`; xulosalar — kontent bazasidagi `ads_log` eslatmasi |

#### Meta reklama kabineti

Instagram tokeni (Instagram login) reklamaga yaramaydi — alohida token kerak:
1. business.facebook.com → Business Settings → Users → **System users** → Add (Admin).
2. **Assign assets**: reklama kabineti (Manage campaigns), Instagram'ga bog'langan Facebook sahifa, Instagram akkaunt.
3. **Generate token** (muddatsiz), ruxsatlar: `ads_read`, `ads_management`, `pages_show_list`, `pages_read_engagement`,
   `instagram_basic`, `business_management`.
4. `data/.env`: `META_ADS_ACCESS_TOKEN`, `META_AD_ACCOUNT_ID` (Ads Manager'dagi raqam), `META_PAGE_ID`; ixtiyoriy
   `META_IG_ACCOUNT_ID`, `META_APP_SECRET`, `META_ADS_MAX_TOTAL` (bitta boost'ning jami chegarasi) → `sh apply-env.sh`.

Tekshirish: Telegram'da "oxirgi 7 kun reklama natijalari" — targetolog `ads_report` bilan javob beradi. Boost
maqsadlari: `profile_visits` (profilga tashrif), `messages` (Direct'ga xabar), `engagement` (post faolligi); auditoriya
sukut bo'yicha Advantage+ (Meta o'zi topadi), joy — davlat yoki shahar (+ radius). Meta Marketing API `v25.0`
(`META_GRAPH_VERSION` bilan almashtiriladi).

### copywriter

Yakuniy matnlar mijoz tilida, brend ovozida: kontent va sotuv matni, mijoz psixologiyasi. Tadqiqot toollari yo'q: raqobatchilar reklamasi (`competitor` eslatmasi) va mijozlar izohlari (`audience_insights`) — analitikdan; reja va ssenariyni bazadan o'qiydi.

| Sozlama | Qiymati |
|---|---|
| Xarakter | `profiles/copywriter/SOUL.md` (content-maker bilan chegara jadvali, brend ovozi, natija formati) |
| Model | `claude-sonnet-5-5` (Claude obunasi, hamma profil bir xil) |
| Yoqilgan toollar | content, documents, library, web, file, vision, skills, memory |
| O'chirilgan toollar | instagram, meta_ads, video_watch, youtube, video, tts, image_gen, computer_use, terminal, cronjob, code_execution, browser |
| Skill'lar | repodan: `content-copywriting`, `sales-copywriting`, `chat-humanizer` (`skills/copywriter/`), `knowledge-library` (`skills/shared/`); lokal: humanizer |
| Kutubxona | o'zi: `knowledge/copywriter/` (Halbert "The Boron Letters" — 25 bob); umumiy: `knowledge/shared/` (Hopkins "Scientific Advertising" — 21 bob, Schwartz "Breakthrough Advertising" — 14 bob + kirish) |

Noldan yaratish: `sh install.sh`.

### designer

Statik vizual mijoz brendida: g'oya → AI rasm (matnsiz) → rasm ustiga kod bilan aniq matn, plashka va logo
("ikki qatlam" usuli — AI o'zbekcha oʻ gʻ, narx va telefonni buzadi) → format tekshiruvi → topshirish.
Matnni copywriter yozadi (yoki vazifada beriladi), dizayner joylaydi va qisqartiradi.

| Sozlama | Qiymati |
|---|---|
| Xarakter | `profiles/designer/SOUL.md` (ish tartibi 8 qadam, natija formati, xarajat chegarasi) |
| Model | `claude-sonnet-5-5` (Claude obunasi); AI rasm generatori ulanmagan — fon: rang, gradient yoki mijoz fotosi; AI rasm so'ralsa, birinchi qatorda "ulanmagan" deydi va tayyor inglizcha prompt beradi |
| Yoqilgan toollar | design, vision, content, documents, library, instagram, web, file, skills, memory |
| O'chirilgan toollar | video, video_watch, youtube, meta_ads, stt, tts, terminal, code_execution, browser, computer_use, cronjob, delegation |
| Skill'lar | repodan (`skills/designer/`): `design-idea`, `static-ad-formats`, `composition`, `typography`, `color`, `instagram-formats`, `image-prompt`, `text-layer`, `design-review`; standart skill'lar yo'q |
| Brend kit | standart mijoz: `data/client/designer.md` + `data/client/brand/` (logo, mahsulot va do'kon fotolari); boshqa mijozlar: bazadagi `brand_kit` eslatmasi. Ishlagan promptlar va saboqlar — `design_log` eslatmasi |
| Natija | `data/exports/<sana>/*.png` (1080×1350 / 1080×1080 / 1080×1920); Kanban `artifacts` orqali Telegram'ga |

## Pluginlar

Har profilning o'z plugini bor:

| Papka | Plugin | Profil | Nima ro'yxatdan o'tadi |
|---|---|---|---|
| `plugins/analitik/analitik/` | `analitik` | analitik | shared'dan: `instagram_insights`, `instagram_profile/posts/reels`, `youtube_channel/search`, `meta_ads`, `ads_report` (toolset `ads_read` — faqat o'qish), `video_watch`, `video_study`, `content_find`, `content_note_save`, `content_plan_save` (faqat natijalar), `document_read/create`, `spreadsheet_create` — 17 tool |
| `plugins/content-maker/content_maker/` | `content_maker` | content-maker | shared'dan: video, library, content, documents — 15 tool |
| `plugins/copywriter/copywriter/` | `copywriter` | copywriter | shared'dan: content, documents, library — 13 tool |
| `plugins/designer/designer/` | `designer` | designer | o'zining `design/` (`design_text_layer`, `design_check`, `design_carousel_slice`) + shared'dan: content, `document_read`, `document_create` (brif, brend kit, hisobot — Word/PDF, dizaynlar rasm bo'lib ichida), `spreadsheet_create`, library (`book_ingest`, `lesson_find`, `book_delete`), `instagram_profile`, `instagram_posts` — 13 tool |
| `plugins/targetolog/targetolog/` | `targetolog` | targetolog | shared'dan faqat keraklilari: `ads/` (`ads_report`, `ads_pause`, `ads_boost_prepare`), `instagram_insights`, `content_find`, `content_note_save`, `document_read`, `document_create`, `spreadsheet_create` — 9 tool |
| `plugins/marketolog/marketolog/` | `marketolog` | Marketolog (default) | `ads_activate` (boost'ni foydalanuvchi tugmasi bilan yoqish yoki o'chirish) + uning ikki tasdiq hook'i, `textfix`, `live_status`, Instagram tokenini uzaytirish |
| `plugins/shared/` | — | hammasi | `ads/`, `common/`, `content/`, `documents/`, `library/`, `social_media/`, `video/` — bitta manba: hamma agent bitta bazaga va bitta kutubxona formatiga yozadi, shuning uchun nusxa qilinmaydi |

Har toollar guruhi alohida toolsetda, ularni profil bo'yicha yoqib/o'chirish mumkin.

**Til himoyasi (`shared/common/textfix.py`).** Model uzun javobda lotin so'z ichiga kirill harfi ("gapирuvchi"), yolg'iz kirill so'z ("ёки") yoki mo'g'ulcha/ruscha iborani tiqib qo'yadi. Hamma profillarda `transform_llm_output` hook'i yakuniy javobni foydalanuvchiga ketishidan oldin tuzatadi: aralash so'z — harflari lotinga o'giriladi; o'zbek kirilida yozilgan gap — rasmiy qoida bo'yicha lotinga (AI'siz); ruscha/mo'g'ulcha ibora qolgan gaplarning kirill so'zlari ham lotinga o'giriladi (AI'siz). Bazaga saqlanadigan matnlar ham shundan o'tadi. Ruscha javob, kod bloklari va 3+ so'zli kirill iqtiboslar o'zgarmaydi. Telegram'da stream qilingan xabar oxirida tuzatilgan matn bilan almashtiriladi; terminal (`hermes chat -q`) esa tuzatishdan oldingi stream'ni ko'rsatadi. Instagram va YouTube server IP'sini
login'siz bloklaydi, shuning uchun ular [Apify](https://apify.com) orqali ishlaydi (`APIFY_TOKEN`); jamoaning o'z
akkaunti esa rasmiy Instagram API orqali, bepul (`INSTAGRAM_ACCESS_TOKEN`, pastda). Gemini ishlatilmaydi.

| Papka | Toolset | Toollar |
|---|---|---|
| `shared/social_media/` | `instagram`, `youtube`, `meta_ads` | `instagram_insights` (`instagram_api.py`, analitik va targetolog) — o'z akkaunt rasmiy Instagram API orqali, bepul: davrlar bo'yicha qamrov, ko'rish, faol akkauntlar, saqlash, ulashish, profilga kirish va linklar (obunachi / obunachi emas, Reels / post / story kesimida), har post statistikasi (Reels o'rtacha tomosha vaqti, skip rate), jonli storylar, izohlar, 100 obunachidan auditoriya va onlayn soatlar; akkaunt token qaysi akkauntniki bo'lsa — o'sha (kodda nom yo'q); token har hafta gateway'da uzaytiriladi (`data/cache/instagram/token.json`); analitikda o'z akkaunt uchun Apify toollari chaqirilsa, `instagram_insights` ga yo'naltiradi. `instagram_profile`, `instagram_posts`, `instagram_reels` — boshqa akkauntlar (Apify): profil, postlar, Reels statistikasi; `youtube_channel`, `youtube_search` — kanal videolari, qidiruv (faqat ma'lumot — YouTube videolari ko'rilmaydi) |
| `shared/video/` | `video_watch` | `video_watch` — asosiy: video serverga yuklanadi (avval yt-dlp, Instagram uchun keyin Apify, `sources.py`) va agentning o'z modeli ko'radi — kadrlar to'ri + vaqt belgili transkript (ElevenLabs), 2 soatgacha, `start/end` bilan yaqindan, karusel slaydlari. 5 daqiqagacha bo'lgan qism uchun chuqur tahlil (`deep.py`): har kesish va sahna kadri, montaj tezligi, kesishlarning musiqa zarbiga tushishi, drop'lar, jimlik, har sahna ranglari va palitra rasmi (hammasi o'lchanadi; musiqa janri va ovoz ohangi tahlil qilinmaydi); uzunroq videoga yengil xarita. `video_study` — uzun video (darslik, vebinar): avval `map` (butun video, transkript), keyin `zoom` (qismlar yaqindan). YouTube havolalari ikkala toolda rad etiladi |
| `shared/documents/` | `documents` | `document_read` (yuborilgan Excel/CSV → jadvallar va `as_data`, Word → Markdown, PDF → sahifalar, PowerPoint → slaydlar), `document_create` (Word/PDF hisobot: Markdown + KPI kartochkalari, alohida qatordagi `![tavsif](/opt/data/…png)` — rasm o'z nisbatida (faqat `/opt/data` ichidagi fayllar), jadvallar, grafiklar), `spreadsheet_create` (Excel: ma'lumot varaqlari + formulali Dashboard, grafiklar), `content_export` (bazadagi reja/ssenariylar → Word/PDF/Excel). Hisob-kitobni tool qiladi (`analysis.py`); fayllar `data/exports/`; kutubxonalar (python-docx, openpyxl, reportlab, matplotlib) `data/pylib` da — image venv'ida pip yo'q |
| `shared/library/` | `library` | `lesson_save` — o'rganilgan video darslik / format shablonini kutubxonaga (`lessons/<darslik>/LESSON.md`, versiyalar `history/`); `lesson_find` — o'rganilgan usullarni qism bo'yicha (hook, montaj, kadr, musiqa, CTA...) barcha darsliklardan topish; `book_delete` — kitob yoki darslikni o'chirish va INDEX.md'ni yangilash |
| `shared/content/` | `content` | Content plan bazasi (`data/content/content.db`, SQLite): `content_plan_save` (reja va uning postlari: sana, soat, format, hook, url, natija; davrni almashtirish `replace_range`, surish `shift`, to'liq `replace_items`, eski versiya `restore_version`, `summary` — formatlar/haftalar bo'yicha son), `content_script_save` (Reels ssenariysi, karusel, poster brifi), `content_note_save` (akkaunt tahlili, raqobatchi, trend, mijoz javoblari), `content_find` (qidirish — qayta yaratmaslik uchun). Har o'zgarishda oldingi versiya tarixda qoladi |
| `shared/ads/` | `ads` | O'z Meta reklama kabineti (Marketing API, `graph.facebook.com`, bepul): `ads_report` — kabinet, davr jami va har kampaniya / ad set / reklama qatori (sozlamalari, sarf, qamrov, frequency, link CTR, CPM, maqsad natijasi va narxi — kod hisoblaydi) oldingi davr bilan solishtirib, faktlar (`flags`: charchoq, CTR tushishi, CPM o'sishi, natijasiz sarf, learning, tekshiruv muammosi), segmentlar (yosh/jins, joylashuv, hudud); `ads_pause`; `ads_boost_prepare` — o'z postidan kampaniya → ad set → kreativ → reklama, hammasi PAUSED, jami limit bilan; `ads_activate` (faqat Marketolog) — tasdiq tugmasidan keyin yoqadi yoki o'chiradi. Boost'lar `data/ads/ads.db` da |
| `shared/common/` | — | `env.py` (profil `.env`, `team_env` — faqat `data/.env` dagi kalitlar), `apify.py`, `context_limit.py` (suhbat limiti — hamma botda), `team_chat.py` (jamoa guruhiga har agent o'z boti nomidan yozadi; `team_post` tooli) |
| `designer/designer/design/` | `design` | `design_text_layer` — rang, gradient yoki mijoz fotosi ustiga aniq matn: bitta o'lcham shkalasi (`level`), Google Fonts, kerning, tracking, oʻ gʻ ’ “ ” va tire avtomatik, shriftda ʻ yo'q bo'lsa ‘, plashka, gradient, logo, bitta burilgan stiker; hisobot — har blok o'lchami, kontrast, xavfsiz zona, ogohlantirishlar. `design_check` — bitta varaq: 300 px, profil grid kesimi, story UI zonalari, referens yonma-yon, logo 32 px da 3 fonda; palitra (HEX, ulush, HSB) va rang soni. `design_carousel_slice` — keng fonni choklari aniq mos slaydlarga kesadi. Fayllar `data/exports/<sana>/` |

Har papkada `schemas.py` — LLM ko'radigan tool tavsiflari. `shared/` alohida plugin qilinmagan: Hermes
har pluginni alohida nomlar maydonida yuklaydi va pluginlar orasidagi import ishonchli emas — shuning uchun
`deploy.sh` har profil plugini ichiga `shared/` modullarini qo'shib yig'adi (bitta paket, ichki importlar `..content` kabi).

O'rnatish / yangilash (eski nusxa `data/backups/plugins-<profil>-<vaqt>/` ga):

```bash
sh plugins/deploy.sh                # hamma profillar; yoki: sh plugins/deploy.sh copywriter
# profil config.yaml → plugins.enabled: [analitik] / [content_maker] / [copywriter] / [designer] / [targetolog] / [marketolog]
docker restart marketolog-hermes    # keyin agent.log da "telegram connected" ni tekshiring
```

`yt-dlp` `data/bin/yt-dlp` da turadi: Instagram'ni bepul yuklaydi. YouTube videolari ko'rilmaydi (o'chirilgan).
Agentlarning fayl toollari faqat `/opt/data` ichiga yozadi (Hermes'ning `HERMES_WRITE_SAFE_ROOT`). Kutubxonalar
(`/opt/marketolog/knowledge`) ga faqat kutubxona toollari (`lesson_save`, `book_delete`) yozadi — agent
kitob fayllarini qo'lda buzib qo'ya olmaydi.

## Skill'lar

Har profilning o'z papkasi bor (`skills/README.md`): `skills/<profil>/<skill>/SKILL.md`; ikkala ishchiga kerakli
skill — `skills/shared/` da (nusxa qilinmaydi). Ular repoda saqlanadi va konteynerga ulanadi, shuning uchun
o'zgartirish uchun faylni tahrirlash kifoya (qayta ishga tushirish shart emas). Profil `config.yaml` ida faqat o'z papkasi:

```yaml
skills:
  external_dirs:          # content-maker; analitik, copywriter — o'z papkasi + skills/shared; designer, targetolog — o'z papkasi; marketolog — skills/marketolog
    - /opt/marketolog/skills/content-maker
    - /opt/marketolog/skills/shared
```

| Skill | Papka | Vazifasi |
|---|---|---|
| `instagram-analytics` | analitik | Shaxsiy akkaunt (`instagram_insights`): audit, hisobot va dashboard, ko'rsatkichlarni o'qish (obunachi emaslar ulushi, saqlash+ulashish, skip rate, konversiya), natijani `account_audit` ga, chiqqan reja postlarining natijasini `result` ga saqlash, ulanmagan bo'lsa aytish |
| `competitor-analysis` | analitik | Raqobatchilar: kimligi (avval mijozdan so'raydi, keyin bitta qidiruv), akkaunt va Reels'da nima ishlayapti, Meta Ad Library reklamalari (`meta_ads`: g'olib signallari — necha kun, qayta ishga tushirish, variantlar, joylar, chat CTA; tahlil so'ralsa top 1-3 video chuqur), mijoz uchun 3 usul; `competitor` eslatmasi |
| `ads-history` | analitik | Target tarixi: o'z reklama kabineti oylar bo'yicha (`ads_report`, faqat o'qish) — sarf, natija va uning narxi, qaysi maqsad / kreativ / auditoriya ishlagan, saboqlar; `ads_history` eslatmasi. Ishlab turgan reklama qarorlari — targetolog |
| `social-media-research` | analitik | Trendlar va video: yuborilgan video/Reels/karusel tahlili, boshqa akkaunt, Instagram, YouTube (qidiruv) va web trendlari (`references/deep-analysis.md`, `references/video-study.md`); `trend` eslatmasi |
| `weekly-report` | analitik | Haftalik / oylik umumiy hisobot: Instagram (bu hafta va o'tgan hafta), raqobatchilarda nima o'zgardi, reklama natijalari, egasi bilan 3 ta ish; ko'pincha cron |
| `knowledge-library` | shared | Kitoblar kutubxonasi: hook/ssenariy yozishda mavjud kitob boblaridan va darsliklardan foydalanish |
| `ai-video-prompt` | content-maker | AI video/ovoz/rasm uchun prompt (`references/realism-stack.md` — 8 realizm qatlami va AI belgilari; `references/case-shahlo-alikhanova.md` — AI kontent namunasi) (Higgsfield, Veo, Kling, Runway, HeyGen, ElevenLabs): qahramon va joy kartasi, har kadrga inglizcha prompt, har gap uchun ovoz ohangi, realizm va salbiy prompt, montajda qo'shiladiganlar |
| `video-script` | content-maker | Video ssenariy: 3 ta hook varianti (A/B), namuna video uslubini chuqur tahlil orqali ko'chirish, kadr turlari va montaj, musiqa, b-roll ro'yxati, teleprompter matni |
| `content-plan` | content-maker | Content plan: mijoz akkauntini o'rganish, eng kuchli g'oyalarni dalil bilan taklif qilish, Reels/karusel/poster/story'ga alohida yondashuv, ssenariylar, bazaga saqlash, natijaga qarab yangilash |
| `video-deep-analysis` | shared | Videoni chuqur tahlil: har kesish, ritm, musiqa bilan moslik, ranglar, nutq, ekran matni — maydonlar va o'qish; raqobatchi reklama videosi nega sotadi |
| `content-copywriting` | copywriter | Kontent matni (qiziqish va ishonch): caption (1-qator ≤125), karusel, foydali/ekspert post, keys hikoyasi, maqola, story, bio ≤150; yumshoq CTA; o'lchov — qamrov, saqlash, engagement |
| `sales-copywriting` | copywriter | Raqobatchilar reklamasidan usullar (analitikning `competitor` eslatmasi), mijoz psixologiyasi xaritasi (og'riq, istak, qo'rquv, xaridga to'siq, undovchi, mijozlar so'zlari — dalil yoki "taxmin"; `audience_insights` eslatmasi, manbalar: brif, mijoz, analitik yig'gan izohlar) va sotuv matni (bitta harakat — ariza, lid, xarid): Meta reklama (sarlavha ≤40, tavsif ≤30, tugma inglizcha), landing, VSL, taklif, Direct/follow-up, sotuv email, lid magnit; A/B test rejasi; o'lchov — konversiya, lid narxi |
| `chat-humanizer` | copywriter | Mijozga yoziladigan qisqa chat matnini (Direct, izoh, avto-javob) odam yozgandek qiladi: o'zbekcha va ruscha. `blader/humanizer` (MIT) asosida |
| `design-idea` | designer | Buyurtmadan 10 maydonli brif, referens kartasi (aynan 1 element), 15 g'oya texnikasi, SUCCESs xabar tekshiruvi, 9 mezonli baho, 3 g'oya (xavfsiz / o'rtacha / jasur) |
| `static-ad-formats` | designer | 14 statik reklama formati (SKU ustunlari, maskot, sharh-ramka, FAQ, headliner, kollaj, IG-organic, xat, us vs them, before-after, native UI, money math, offer), sarlavha qoidalari, format tanlash |
| `composition` | designer | Bitta fokus, ko'z yo'li, bo'sh joy, 24 px modul va 12 ustunli grid, chekkalar 72/72/96/72, CRAP, og'irlik, gridni bitta buzish |
| `typography` | designer | 3 daraja va bitta o'lcham shkalasi, hook ≠ xabar, aksent 2 joyda, shrift juftligi (o'rnatilgan Google Fonts), satr uzunligi, leading, tracking, oʻ gʻ va raqamlar |
| `color` | designer | 4 javob, 60-30-10, brend rangi aksent, 1 hue + oq/qora, S/B auditoriyaga, ton moslash, palitra algoritmi, aniq HEX matn qatlamida |
| `instagram-formats` | designer | O'lchamlar va xavfsiz zonalar, profil grid kesimi, karuselning 12 qoidasi va ishlab chiqarish tartibi (keng fon → kesish → matn) |
| `image-prompt` | designer | Rasm prompti: 7 qismli skelet, brend DNK modifikatori, referensdan remix, edit (o'zgar + saqla), realizm formulasi, seriya zanjiri, negativ ro'yxat, `design_log` (`references/templates.md` — 15 texnika + 12 reklama shabloni, `references/glossary.md` — 53 kinematik atama, `references/examples.md` — so'zma-so'z promptlar) |
| `text-layer` | designer | Qachon AI yozadi, qachon kod (7 mezon); `design_text_layer` ishlatish, hisobot va ogohlantirishlarni tuzatish, plashka, gradient, logo |
| `ads-analysis` | targetolog | O'z reklama kabineti natijalari: maqsadli natija narxi (TCPR), qaror tartibi (ma'lumot chegarasi 3 × TCPR, 7-kun yetkazish, to'xtatish / davom / kreativ almashtirish / +20% kengaytirish), charchoq, learning, halollik qoidalari, `ads_log` |
| `ads-launch` | targetolog | Boost: post tanlash (`instagram_insights`), maqsad, auditoriya va joy, byudjet va kunlar, preview va `boost_id`; Ads Manager'da yangi kampaniya rejasi |
| `design-review` | designer | 15 bandli tekshiruv (0/1), baho chegaralari, `design_check` format testlari, havaskor belgilari, pre-mortem, bitta tuzatish, 3 qatorli hisobot |

## Kitoblar kutubxonasi

Kutubxonadagi kitoblar (har biri boblar konspekti bilan) agentlar tomonidan o'qiladi. Yangi kitob chatdan qo'shilmaydi:
avvalgi `book_ingest` Gemini bilan ishlardi va olib tashlangan. Yangi kitobni administrator qo'lda qo'shadi
(`books._write_book` formatida, konteyner ichida); bir martalik ish uchun agent faylni `document_read` bilan o'qiydi.

Kutubxonalar repo ildizidagi `knowledge/` papkasida — `data/` dan tashqarida, git'da (konspektlar, darsliklar,
indekslar; asl kitob fayllari saqlanmaydi), konteynerga `/opt/marketolog/knowledge`
sifatida ulanadi:

```
knowledge/
├── marketolog/                   Marketolog (default profil) kutubxonasi
├── content-maker/                content-maker kutubxonasi
│   ├── INDEX.md                  har kitobga 1 qator + mavzu → kitoblar (~400 token)
│   ├── inbox/
│   ├── lessons/<darslik>/        video darslik: LESSON.md (konspekt, qadamlar, format shabloni), meta.json, history/
│   └── books/<muallif>/<kitob>/  har kitob alohida, boshqa kitoblar bilan birlashtirilmaydi
│       ├── BOOK.md               qisqa indeks (~2 ming token)
│       ├── references/chNN_*.md  bitta bobning to'liq konspekti, [kitob, ch. N, p. N] manbalari bilan
│       └── meta.json
├── copywriter/, designer/        o'sha agentlarning kutubxonasi
├── <keyingi agent>/              story-maker ...
└── shared/                       bir nechta agentga kerakli kitoblar
```

Har agent faqat o'z kutubxonasini va `knowledge/shared/` ni o'qiydi — boshqa rollarning kitoblari uning indeksiga
tushmaydi.

Agent hook yoki ssenariy yozganda `INDEX.md` → kerakli kitoblarning `BOOK.md` → faqat kerakli boblarni
o'qiydi va javobda qaysi g'oya qaysi kitobdan ekanini ko'rsatadi. Kitoblar skill emas (har xabarda
promptga tushmaydi) — ular bilan ishlashni bitta `knowledge-library` skilli o'rgatadi. Semantic qidiruv
yo'q: kitob indekslar orqali topiladi.

Zaxira: kutubxonalar git'da (`hermes backup` da yo'q) — yangi kitob qo'shilgach commit qiling.

## Foydali buyruqlar

```bash
docker compose logs -f                     # loglar
docker compose restart                     # qayta ishga tushirish
docker exec -it -u hermes -e HOME=/opt/data marketolog-hermes hermes   # terminalda chat
```

Yangilash: `docker-compose.yml` dagi image teg'ini o'zgartiring → `docker compose pull && docker compose up -d`.
