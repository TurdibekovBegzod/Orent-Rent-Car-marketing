# Marketolog — notes for Claude

Marketolog is a marketing team of six Hermes Agent profiles (image `nousresearch/hermes-agent:v0.21.6`, container
`marketolog-hermes`): **marketolog** (Hermes id `default`, the team lead, the team's Telegram bot, delegates through
Kanban), **analitik** (analysis in sections, one skill each — the own Instagram account, competitors' content and ads,
the target history, trends, the weekly report; only the needed part, for the one who needs it; saves notes the others
read), **content-maker** (plans, video scripts, AI video prompts, video lessons), **copywriter** (content and sales copy,
customer psychology) and **designer** (static visuals built in code — colours, gradients, the client's photos, exact
text, logo and checks from its own Pillow tools; no image generator) and **targetolog** (the client's own Meta ad account: results
and stop / keep / scale decisions, ads from own posts as a plan — the campaign is made only after the user's button). Talk to the user in Uzbek (Latin script) unless they
write in another language.

Owner's decisions (2026-10-20): **every profile runs on the Claude subscription** (`anthropic`, `claude-sonnet-5-5`,
`CLAUDE_CODE_OAUTH_TOKEN` in `data/.env`; `apply-env.sh` gives each worker only the keys it needs — `NEEDS`); **no image
generator** (the designer works with colours, type, the logo and the client's photos and says so when an AI picture is
asked, giving a prompt); **no Gemini anywhere** (no key, no code — `book_ingest` and the Gemini audio/video analysis were
removed; `video_study` is Gemini-free); **YouTube videos are never watched** (`video_watch` / `video_study` refuse YouTube;
Instagram, TikTok and files are watched; YouTube search/numbers stay); voice (STT and TTS) is ElevenLabs.
Owner's decision (2026-12-24): **speech to text goes through OpenRouter** when `OPENROUTER_API_KEY` is in `data/.env`
(`elevenlabs/scribe-v3` on OpenRouter's `/audio/transcriptions`: voice messages to the bots and the speech in
`video_watch`; `apply-env.sh` sets `stt.provider openai` with OpenRouter's URL on every profile). A voice message to a bot is
transcribed with the client's language named (`common/voice.py`, `STT_LANGUAGE`, default `uz`): unhinted, a 2-second
Uzbek note came back as Korean; video speech stays auto-detected. TTS stays ElevenLabs;
the agents' model stays the Claude subscription — OpenRouter is not a model provider here.

## Fresh install on a new server
Follow README "Yangi serverga o'rnatish": `.env` and `data/.env` from the examples (ask the user for the keys —
never invent or echo them), optional `cp -r client.example data/client`, `docker compose up -d`, `sh install.sh`.
`install.sh` rebuilds everything except data: profiles, per-platform toolsets, bundled-skill keep lists, skill
folders, plugins, STT/TTS, Kanban, SOULs, yt-dlp, the pinned document libraries and the pinned
Google Fonts (`data/fonts/`). Afterwards check
`data/logs/agent.log` for `telegram connected` and `marketolog live status started`. One Telegram bot cannot run on
two servers at once — the old server must be stopped first. Moving a running system *with* its data is
`hermes backup` → `hermes import <zip>` instead (the zip holds keys — never commit it); the libraries in `knowledge/`
come with git (not in the zip). The repo is private: a new server clones it over
SSH with its own deploy key (GitHub → Settings → Deploy keys).

## Layout
- `skills/<profile>/` and `skills/shared/` — mounted read-only at `/opt/marketolog/skills`; each profile lists only
  its own folder (+ shared) in `skills.external_dirs`. Edits are live, no restart.
- `plugins/<profile>/<plugin>/` + `plugins/shared/` — assembled by `sh plugins/deploy.sh [profile]` into the
  profiles' `plugins/` folders; then `docker restart marketolog-hermes`.
- `profiles/<profile>/SOUL.md` are **templates** (`{{CLIENT_*}}`); the live SOULs are built by
  `python3 profiles/render_souls.py` from them + `data/client/` (the default client, git-ignored). Edit the template,
  then render — never edit `data/.../SOUL.md` directly. The client's name and Instagram account come from `data/.env`
  (`COMPANY_NAME`, `INSTAGRAM_USERNAME`; `client.json` is the fallback).
- `data/.env` is the single place for keys and client settings. After any change run `sh apply-env.sh`: it copies the
  keys into the worker profiles' `.env` (Hermes reads model/search/voice keys per profile; Telegram, `API_SERVER_KEY`,
  `INSTAGRAM_*`, `META_*`, `COMPANY_NAME`, `CLIENT_CITY`, `TIMEZONE` stay only in `data/.env`), wires each agent's own bot, renders
  the SOULs, restarts and waits for `telegram connected` (one retry if the Telegram plugin failed to load on a busy
  server; `plugins.load_timeout_seconds` is 60 for that reason), then for every agent bot.
- Every agent has its own Telegram bot: `TELEGRAM_<AGENT>_BOT_TOKEN` in `data/.env` → that profile's
  `TELEGRAM_BOT_TOKEN`, the only name Hermes reads (Marketolog's line in `data/.env` is written by the script — edit
  `TELEGRAM_MARKETOLOG_BOT_TOKEN`). In its own bot an agent does only its own work (SOUL "Your own Telegram bot", narrow
  `platform_toolsets.telegram`); multi-agent jobs go through the Marketolog bot and Kanban. The team group
  (`TELEGRAM_TEAM_GROUP`) shows every Kanban job as a conversation: the workers talk there with `team_post`
  (`common/team_chat.py`, Kanban only), and `team_room.py` (code, no LLM) adds who got what, questions, results, files.
- Hermes freezes a Telegram chat's system prompt at its first message and never rotates chats by itself: a SOUL change
  reaches a live chat only after `/new` — `context_limit.py` renews a chat older than its SOUL.md on the next message
  (not while a Kanban job of that chat runs). Test SOUL changes with fresh one-shot sessions. `CHAT_CONTEXT_LIMIT`
  makes every bot stop at the limit and ask for `/new`.
- **The panel** (`backend/` Django + `frontend/` React, ported one to one from Advokatura on 2026-12-25; `deploy/deploy.sh`
  installs it on the host as `/srv/rentcar`, gunicorn 127.0.0.1:8001, its own PostgreSQL cluster on port 5433, systemd
  `rentcar.service`). It lives under **`/marketing/`** of orientrentcar.ceo-ai.uz (`PANEL_PREFIX=marketing`: pages, API,
  static and admin all start with it; nginx strips the prefix) because the site's home page is the company's operations
  centre (orient-agent, node 127.0.0.1:8300 — another project, not in this repo; only nginx passes `/` to it). Owner
  login, Marketing → Connections (the Meta app, the Telegram bot, OpenRouter, the brands — kept sealed in its database,
  not in `.env`), Messages (Instagram Direct and comments from Meta's webhook, nginx `/webhook/instagram` →
  `/api/instagram/webhook/`), the guide (yo'riqnoma) and the seller's switches, test mode and answer delay. Bitrix24 is
  not used here (the owner, 2026-12-25): its card and timer are left out, its code stays unconnected, leads go to Telegram.
  Advokatura's own data (its database, guide, conversations) is never copied here.
- **support** (a seventh profile, `profiles/support`, `plugins/support`, `skills/support`): answers the company's
  customers in Instagram Direct (and on its own Telegram account, if `support/login.py` was run) by the guide kept in
  the panel. `support/` is its bridge (compose profile `support`: redis, Celery `worker` — several customers at once —,
  `instagram`, `support`). The lead card (`backend/instagram/tga_lead.py`: avtomobil, ijara_sanasi, ijara_muddati,
  byudjet, olish_joyi, hujjatlar; marks ehtiyoj, tolov, hujjat, tezlik, qaror) is read by the panel's model
  (OpenRouter card). The rows are customers' personal messages: never print them.
  Its `mashina_qidirish` tool (the owner, 2026-12-25) searches the cars in work — by class, by a name (mistyped,
  Cyrillic and nicknames too) and by a daily price range — in the operations centre's real fleet
  (`backend/instagram/orient.py`). **That system is a working one and is never changed from here:** its database is
  only read (`deploy/fleet-snapshot.py`, `rentcar-fleet.timer`, every minute, `mode=ro` → `/var/lib/rentcar-fleet/
  catalog.json`: the cars with `archived = 0 AND status = 'active'`, no plate, id or owner), and a lead with a name and
  a phone is written to its «Murojaatlar» only through its own API, as an account of its own with the seller's role
  (`ORIENT_LOGIN` / `ORIENT_PASSWORD` in `/srv/rentcar/.env`; without them no lead is written there). The seller does
  not introduce itself as a virtual assistant, talks short, asks for a first name and a phone once the customer has
  shown interest, and its facts are `data/client/support.md` (only what a customer may be told), not `profile.md`.
- `locales/uz.yaml` — Uzbek wording of Hermes' chat-facing system messages (`display.language: uz` on every profile;
  `apply-env.sh` copies it into each profile home). Never translate agent-facing keys (`gateway.kanban.wake.*`).
- **Owner's decisions (2026-12-26).** Comments under posts are neither kept nor shown: the webhook drops them before
  anything is written and the app is not subscribed to them (`instagram/services.without_comments`). Marketing →
  Analytics has the days chosen at the top (`analytics.period`, `/api/marketing/analytics/period`: any span up to 366
  days, always against the same number of days before; a campaign is "on" only while an ad of it is really shown).
  **What the ads brought in money** (`marketing/sales.py`): the operations centre's rentals, read-only, through
  `deploy/sales-snapshot.py` (the same timer as the fleet's; a rental's day, sum, state, channel and its request's
  kind — never a name or a phone) → `ORIENT_SALES_FILE`. Only what is known to be the ads' is counted, found by
  #target: `#target #instagram` (a Direct conversation that began from an ad — the seller writes such a request to
  «Murojaatlar» with that source, `instagram/orient.AD_SOURCE`), `#target #lead` (a lead form; the centre writes those
  itself as «Target»), `#target` (the seller marked the rental's channel «Target»). «Instagram» alone is not counted.
  The count starts on `ROMI_SINCE` (2026-12-26; before it everything is zero by the owner's word) and lead forms'
  entries older than `LEADS_SINCE` are not taken from Meta (the 130 earlier leads were deleted on the owner's request).
  It is **not shown on the panel**: the analitik answers it (tool `sales_funnel` → `/api/hermes/funnel`, skill
  `sales-funnel`), and Marketolog asks the analitik.
  The same snapshot carries the working fleet for **the cars that stand idle** (`sales.idle`, `/api/hermes/idle`, the
  analitik's `idle_cars` and skill `idle-cars`: which model to advertise now; a model, class, colour, year, price and
  days since its last rental — never a plate or an owner). The seller (support) is shown the conversation's last 40
  messages, **sees a video** a customer sends — a Reels, a post, a story, a clip: four frames and its speech
  (`support/hermes.watch`, ffmpeg in the support image) — and keeps talking after the lead is written, its note in
  «Murojaatlar» following the card.
  The brand's competitors on the panel (up to 15; the owner's list: three of Uzbekistan first, then the world's ten)
  are what the analitik reads — `instagram_discovery()` with no usernames (`/api/hermes/competitors`); its
  competitor analysis names the videos that fly (3× the account's own median) and why, and advises from our own
  account's state. `ads_report` has `breakdown: "hour"` (when the ads bring people); the content plan carries the
  holidays and seasons of Uzbekistan, an offer proposed for each occasion (never promised before the owner's yes)
  and the hours an advertised item's ad runs.
  The seller's rules of that day: a video sent without a word is not opened (it asks what it is for; the customer's
  next words open it); cars are told by name and price, the rest when asked; the pledge is "zalog"; the firm's phone
  once; the lead and what it cannot promise are never spoken of. **Its memory of a long conversation**
  (`instagram/tga_lead.memory`, `ChatMemory`, sealed): every 20 messages the panel says the notes are due
  (`memory_due` in the lead's answer), the AI rewrites them from its transcript (`support/hermes.remember`), the
  panel keeps them and the Hermes transcript begins anew with the notes and the last 20 messages. `ads_report` marks
  a campaign whose days are over ENDED; `ads_activate` `discard` also deletes a campaign that was made, is paused
  and never spent.
  **The seller's order of a sale** (SOUL "The order of a sale"): the cars (name and price) while the customer only
  looks; when they clearly choose one — that car's age and experience rule and theirs, asked once; they fit → the
  dates; they do not → what they may drive and the same car with a driver; only then the name and the phone, and the
  lead. A car **stands idle** only when it has no rental and its GPS tracker shows it standing: one with no rental
  that drives (10 days moving or 500 km in the last 30) is "driven without a rental" — reported apart, never advised
  for an ad (`sales.idle`, `deploy/sales-snapshot.py` reads `gps_daily`).
- The analitik's sections are skills in `skills/analitik/<section>/`; a new section = a new skill + a row in its SOUL's
  "Your sections" table + a line in Marketolog's "the analitik's sections" list. It reads the ad account only through
  `ads_report` (toolset `ads_read`); pausing and boosts stay with the targetolog.
- `knowledge/<profile>/` and `knowledge/shared/` — the book and video-lesson libraries, outside `data/`, in git
  (`inbox/` is git-ignored), mounted read-write at `/opt/marketolog/knowledge`. Only the library tools write there (Hermes file tools are limited
  to `/opt/data`). A book's notes are in the book's own language with English labels (`books._write_book`); add a book
  by hand with those writers inside the container (there is no book_ingest any more).
- Hermes CLI: `docker exec -u hermes -e HOME=/opt/data marketolog-hermes hermes [-p <profile>] ...`. Files written
  from the host into `data/` need the container user's owner (`HERMES_UID` in `.env`, here 1000 = ubuntu — nothing to do).

## Rules
- Books are kept only as notes (`BOOK.md`, chapter files, `meta.json`) — the originals (PDF, `books/`, `source.*`) were
  deleted on the owner's request (2026-10-20); don't add originals back.
- The repo is private (since 2026-10-15; if it is ever made public again, check that no book originals are in it). Never commit `data/`, `.env`, keys, bot tokens or Telegram user IDs.
  Commit `knowledge/` after a book is added. Scan the
  staged diff for secrets before every commit. Commit and push only when the user asks.
- Don't touch other containers on the server.
- Before changing the content database (`data/content/content.db`) back it up with the sqlite backup API; delete the
  records your own tests created (find them via `state.db` sessions with source `oneshot`/`kanban`), keep the user's.
- Prompts (SOULs, skills, tool texts) are written in English; agents answer in the client's language. Uzbek is kept
  only for output labels, INDEX/lesson labels and labels inside client documents; book notes stay in the book's language.
- Skills that the Hermes agents create themselves in a profile's local `skills/` folder come from the client's
  requests — leave them alone unless the user asks.
- Results must not get worse: run the same prompts before and after a prompt change and compare. Test cheaply: let
  Marketolog create a Kanban task and stop, then watch the board with `hermes kanban show` (polling inside a chat
  session costs a lot of tokens). Never test on the user's Telegram chat without asking.
- Instagram API (official, free): only the team's own account, whose token is in `data/.env` (`INSTAGRAM_*`, read by
  every profile from there); the analitik's and targetolog's `instagram_insights`. Never print the token or the secret.
- Meta ad account (`META_*` in `data/.env`, Marketing API): spending is the client's money. `ads_boost_prepare` makes
  a plan only — nothing in the ad account; the campaign is made by `ads_activate` after the user's button, switched
  on or paused as the user says (`start`), and a paused one is switched on only by another button. Only Marketolog's
  `ads_activate` starts an ad, and only after the user's Telegram approval button (two locks in
  `plugins/shared/ads/boost.py` — keep both). Never run `ads_boost_prepare`, `ads_pause` or `ads_activate` against the
  live account in tests without asking; test the ads code offline with a fake `api.call`.
- Paid services: the Claude subscription (every agent's model), Apify (other Instagram accounts, YouTube search, Meta Ad
  Library), ElevenLabs (TTS), OpenRouter (speech to text).
