#!/bin/sh
# data/.env — kalitlar va mijoz sozlamalarining YAGONA joyi. Uni o'zgartirgach (repo ildizidan):  sh apply-env.sh
#   1. data/.env dagi kalitlarni ishchi agentlarning .env iga ko'chiradi (analitik, content-maker, copywriter, designer, targetolog —
#      Hermes model, qidiruv, ovoz kalitlarini har profilning o'z .env idan o'qiydi) — har agentga FAQAT KERAKLISI (NEEDS):
#      hammaga Claude obunasi tokeni (CLAUDE_CODE_OAUTH_TOKEN), ElevenLabs, OpenRouter (ovozni matnga), CHAT_CONTEXT_LIMIT; Apify — analitik, content-maker,
#      designer; Tavily (web qidiruv) — analitik, content-maker, copywriter, designer. OPENAI_API_KEY va Gemini kaliti hech
#      kimga berilmaydi (ishchida qolgan bo'lsa — o'chiriladi). Ko'chirilmaydi: API_SERVER_KEY (faqat Marketolog'ga),
#      INSTAGRAM_*, META_* (reklama kabineti), PANEL_* (mijoz paneli), COMPANY_NAME, CLIENT_CITY, TIMEZONE (toollar data/.env
#      dan o'zi o'qiydi). Ro'yxatda
#      yo'q yangi kalit — hammaga; faqat agentning o'zida bor kalit (masalan NOTION_API_KEY) tegilmaydi.
#      Har agentning o'z boti: TELEGRAM_<AGENT>_BOT_TOKEN (MARKETOLOG, ANALITIK, CONTENT_MAKER yoki CONTENT_MANAGER,
#      COPYWRITER, DESIGNER, TARGETOLOG) → o'sha profilning TELEGRAM_BOT_TOKEN i (Hermes faqat shu nomni o'qiydi) va
#      TELEGRAM_ALLOWED_USERS; Marketolog'niki data/.env ning o'zida. Guruhda agent boti faqat @mention qilinganda
#      javob beradi (TELEGRAM_REQUIRE_MENTION), oddiy xabarga — Marketolog. Token o'chirilsa — agent boti ham o'chadi;
#      bitta token ikki agentda bo'lsa — to'xtaydi. Jamoa guruhi: TELEGRAM_TEAM_GROUP (plugins/.../team_room.py); u
#      hamma botning home channel'i ham bo'ladi (TELEGRAM_HOME_CHANNEL — data/.env da bo'lmasa), aks holda Hermes har
#      yangi suhbatda "/sethome" ni so'raydi.
#   2. SOUL'larni qayta yig'adi (COMPANY_NAME, INSTAGRAM_USERNAME → agentlarning ko'rsatmasi) va o'zbekcha tizim
#      xabarlarini (locales/uz.yaml) har profilga nusxalaydi.
#   3. Konteynerni restart qiladi va Telegram ulanganini tekshiradi.
# Kalit qiymatlari ekranga chiqmaydi. Kanban'da ish ketayotgan bo'lsa to'xtaydi (baribir: sh apply-env.sh --force).
set -e
cd "$(dirname "$0")"
[ -f data/.env ] || { echo "data/.env yo'q — data.env.example dan nusxa oling"; exit 1; }
# Konteynerdagi hermes foydalanuvchisi: .env dagi HERMES_UID (masalan 1000 — sudo'siz serverda host foydalanuvchisi
# bilan bir xil), bo'lmasa 10000. Skript o'sha foydalanuvchi nomidan ishlasa — chown kerak emas.
HUID=$(sed -n 's/^HERMES_UID=\([0-9][0-9]*\).*/\1/p' .env 2>/dev/null | tail -1); HUID=${HUID:-10000}
own() { [ "$(id -u)" = "$HUID" ] || chown -R "$HUID:$HUID" "$@"; }
export HUID

if [ "$1" != "--force" ] && [ -f data/kanban.db ]; then
    running=$(python3 -c "
import sqlite3
c = sqlite3.connect('file:data/kanban.db?mode=ro', uri=True)
print(c.execute(\"select count(*) from tasks where status='running'\").fetchone()[0])" 2>/dev/null || echo 0)
    if [ "$running" -gt 0 ]; then
        echo "Kanban'da $running ta vazifa ishlayapti — restart ularni to'xtatadi. Tugashini kuting yoki: sh apply-env.sh --force"
        exit 3                                   # nothing was changed: sync-bot.sh waits and comes again
    fi
fi

python3 - <<'EOF'
import os, re, sys

MAIN_ONLY = re.compile(r"^(TELEGRAM_|API_SERVER_KEY$|INSTAGRAM_|META_|PANEL_|COMPANY_NAME$|CLIENT_CITY$|TIMEZONE$)")
WORKERS = ("analitik", "content-maker", "copywriter", "designer", "targetolog", "support")
# Only what each worker needs (every agent runs on the Claude subscription; voice is ElevenLabs). A key of this list
# that a worker doesn't need is not written and is removed from its .env; a key in no list goes to everyone.
COMMON = {"CLAUDE_CODE_OAUTH_TOKEN", "ANTHROPIC_TOKEN", "ANTHROPIC_API_KEY", "ELEVENLABS_API_KEY", "CHAT_CONTEXT_LIMIT",
          "OPENROUTER_API_KEY", "VOICE_TOOLS_OPENAI_KEY", "STT_OPENAI_BASE_URL", "STT_OPENAI_MODEL"}   # speech to text
NEEDS = {"analitik": COMMON | {"APIFY_TOKEN", "TAVILY_API_KEY"},          # other accounts, YouTube search, Ad Library; web
         "content-maker": COMMON | {"APIFY_TOKEN", "TAVILY_API_KEY"},     # Instagram download fallback; web
         "copywriter": COMMON | {"TAVILY_API_KEY"},                       # web
         "designer": COMMON | {"APIFY_TOKEN", "TAVILY_API_KEY"},          # reference posts (instagram_*); web
         "targetolog": set(COMMON),                                       # ads and instagram_insights read data/.env
         "support": set(COMMON)}                                          # answers the firm's customers (support bridge)
UNUSED = {"OPENAI_API_KEY", "GEMINI_API_KEY", "GOOGLE_API_KEY"}             # not used by anyone any more
KNOWN = set().union(*NEEDS.values()) | UNUSED
# Each agent's own bot: data/.env TELEGRAM_<AGENT>_BOT_TOKEN → that profile's TELEGRAM_BOT_TOKEN (the only name Hermes
# reads). Marketolog's profile .env is data/.env itself, so its TELEGRAM_BOT_TOKEN line is written here too.
BOT_KEYS = {"marketolog": ("TELEGRAM_MARKETOLOG_BOT_TOKEN",),
            "analitik": ("TELEGRAM_ANALITIK_BOT_TOKEN",),
            "content-maker": ("TELEGRAM_CONTENT_MAKER_BOT_TOKEN", "TELEGRAM_CONTENT_MANAGER_BOT_TOKEN"),
            "copywriter": ("TELEGRAM_COPYWRITER_BOT_TOKEN",),
            "designer": ("TELEGRAM_DESIGNER_BOT_TOKEN",),
            "targetolog": ("TELEGRAM_TARGETOLOG_BOT_TOKEN",),
            "support": ("TELEGRAM_SUPPORT_BOT_TOKEN",)}     # normally none: support answers the firm's account (support/)
BOT_MANAGED = ("TELEGRAM_BOT_TOKEN", "TELEGRAM_ALLOWED_USERS", "TELEGRAM_REQUIRE_MENTION", "TELEGRAM_HOME_CHANNEL")
GENERATED = "# apply-env.sh yozadi (= TELEGRAM_MARKETOLOG_BOT_TOKEN) — o'zgartirmang, shu nomdan Hermes o'qiydi"
GENERATED_HOME = "# apply-env.sh yozdi (= TELEGRAM_TEAM_GROUP): cron natijalari shu chatga; o'zgartirsangiz — o'zingizniki qoladi"
# Speech to text through OpenRouter (the owner, 2026-12-24): Hermes' "openai" STT client reads these two names; the
# key is OPENROUTER_API_KEY itself. Written under that line, and taken out again when the key is removed.
GENERATED_STT = "# apply-env.sh yozadi (= OPENROUTER_API_KEY): ovozni matnga OpenRouter o'giradi — o'zgartirmang"
STT_URL = "https://openrouter.ai/api/v1"


def entries(path):
    """[(key or None, line)] — the raw value is kept as written (quotes included)."""
    out = []
    for line in open(path, encoding="utf-8").read().splitlines():
        key, sep, _ = line.partition("=")
        key = key.strip().removeprefix("export ").strip()
        out.append((key if sep and re.fullmatch(r"[A-Za-z0-9_]+", key) else None, line))
    return out


def write(path, lines):
    tmp = f"{path}.tmp"
    with open(tmp, "w", encoding="utf-8") as fh:
        fh.write("\n".join(lines) + "\n")
    os.chmod(tmp, 0o600)
    uid = int(os.environ.get("HUID") or 10000)
    if os.getuid() != uid:
        os.chown(tmp, uid, uid)
    os.replace(tmp, path)


def bare(value):
    return value.strip().strip("'\"")


def speech_keys():
    """data/.env: VOICE_TOOLS_OPENAI_KEY and STT_OPENAI_BASE_URL follow OPENROUTER_API_KEY."""
    rows = entries("data/.env")
    router = next((line.split("=", 1)[1].strip() for key, line in rows if key == "OPENROUTER_API_KEY"), "")
    lines, skip = [], 0
    for key, line in rows:                               # drop what an earlier run wrote
        if line.strip() == GENERATED_STT:
            skip = 2
            continue
        if skip and key in ("VOICE_TOOLS_OPENAI_KEY", "STT_OPENAI_BASE_URL"):
            skip -= 1
            continue
        skip = 0
        lines.append(line)
    own_key = any(line.split("=", 1)[0].strip() in ("VOICE_TOOLS_OPENAI_KEY", "STT_OPENAI_BASE_URL") for line in lines)
    if bare(router) and not own_key:                     # the owner's own lines for another service are kept
        at = next(i for i, line in enumerate(lines) if line.split("=", 1)[0].strip() == "OPENROUTER_API_KEY") + 1
        lines[at:at] = [GENERATED_STT, f"VOICE_TOOLS_OPENAI_KEY={router}", f"STT_OPENAI_BASE_URL={STT_URL}"]
    if lines != [line for _, line in rows]:
        write("data/.env", lines)
        print("ovoz → matn: " + ("OpenRouter" if bare(router) and not own_key else "OpenRouter qatorlari olib tashlandi"))


speech_keys()
main = entries("data/.env")
values = {k: line.split("=", 1)[1].strip() for k, line in main if k}
shared = {k: v for k, v in values.items() if not MAIN_ONLY.match(k)}
bots = {prof: next((values[k] for k in keys if bare(values.get(k, ""))), "") for prof, keys in BOT_KEYS.items()}
seen_tokens = {}
for prof, token in bots.items():
    if bare(token) in seen_tokens:
        sys.exit(f"Bitta bot tokeni ikki agentda: {seen_tokens[bare(token)]} va {prof} — har agentga alohida bot kerak "
                 "(bir token ikki joyda Telegram polling'ini to'qnashtiradi). data/.env ni tuzating.")
    if bare(token):
        seen_tokens[bare(token)] = prof

# Marketolog: TELEGRAM_BOT_TOKEN in data/.env follows TELEGRAM_MARKETOLOG_BOT_TOKEN (an older data/.env that has only
# TELEGRAM_BOT_TOKEN is left as it is)
if bare(bots["marketolog"]):
    want = f"TELEGRAM_BOT_TOKEN={bots['marketolog']}"
    lines = [line for key, line in main if key != "TELEGRAM_BOT_TOKEN" and line.strip() != GENERATED
             and not line.startswith("# Hermes Marketolog'ning botini shu nomdan o'qiydi")]
    at = next(i for i, line in enumerate(lines) if line.split("=", 1)[0].strip() == "TELEGRAM_MARKETOLOG_BOT_TOKEN") + 1
    lines[at:at] = [GENERATED, want]
    if lines != [line for _, line in main]:
        write("data/.env", lines)
        print("marketolog: TELEGRAM_BOT_TOKEN yangilandi")


# Home channel (cron results; without it Hermes asks "/sethome" at every new chat): the team group, unless
# data/.env already names one (then it is kept as it is)
if bare(values.get("TELEGRAM_TEAM_GROUP", "")) and not bare(values.get("TELEGRAM_HOME_CHANNEL", "")):
    main = entries("data/.env")
    lines = [line for _, line in main]
    at = next(i for i, (key, _) in enumerate(main) if key == "TELEGRAM_TEAM_GROUP") + 1
    lines[at:at] = [GENERATED_HOME, f"TELEGRAM_HOME_CHANNEL={values['TELEGRAM_TEAM_GROUP']}"]
    write("data/.env", lines)
    values["TELEGRAM_HOME_CHANNEL"] = values["TELEGRAM_TEAM_GROUP"]
    print("marketolog: TELEGRAM_HOME_CHANNEL = jamoa guruhi")


def bot_id(token):
    return bare(token).split(":")[0] if bare(token) else ""


print(f"marketolog: bot {bot_id(bots['marketolog']) or bot_id(values.get('TELEGRAM_BOT_TOKEN', '')) or 'yo‘q'}")
for prof in WORKERS:
    path = f"data/profiles/{prof}/.env"
    if not os.path.isfile(path):
        print(f"{prof}: profil .env yo'q — o'tkazib yuborildi")
        continue
    want = {k: v for k, v in shared.items() if k in NEEDS[prof] or k not in KNOWN}
    if bare(bots[prof]):
        want["TELEGRAM_BOT_TOKEN"] = bots[prof]
        if values.get("TELEGRAM_ALLOWED_USERS"):
            want["TELEGRAM_ALLOWED_USERS"] = values["TELEGRAM_ALLOWED_USERS"]
        # in a group a worker's bot answers only when @mentioned; plain messages there are Marketolog's
        want["TELEGRAM_REQUIRE_MENTION"] = "true"
        if bare(values.get("TELEGRAM_HOME_CHANNEL", "")):
            want["TELEGRAM_HOME_CHANNEL"] = values["TELEGRAM_HOME_CHANNEL"]
    lines, seen, changed, removed = [], set(), [], []
    for key, line in entries(path):
        if key in want:
            seen.add(key)
            new = f"{key}={want[key]}"
            if line != new:
                changed.append(key)
            lines.append(new)
        elif key in BOT_MANAGED or key in KNOWN:   # bot removed from data/.env, or a key this agent doesn't need
            removed.append(key)
        else:
            lines.append(line)
    added = [k for k in want if k not in seen]
    lines += [f"{k}={want[k]}" for k in added]
    if changed or added or removed:
        write(path, lines)
    parts = ([f"yangilandi: {', '.join(changed)}"] if changed else []) + ([f"qo'shildi: {', '.join(added)}"] if added else []) \
        + ([f"olib tashlandi: {', '.join(removed)}"] if removed else [])
    bot = f"bot {bot_id(bots[prof])}" if bare(bots[prof]) else "boti yo'q"
    print(f"{prof}: {bot}; " + ("; ".join(parts) if parts else "kalitlar bir xil"))
EOF

# Ovozni matnga (STT — botga kelgan ovozli xabar va video_watch dagi video nutqi, ikkalasi Hermes'ning bitta
# yo'lidan o'tadi): OPENROUTER_API_KEY bo'lsa — OpenRouter orqali ElevenLabs Scribe v3 (o'zbekchada sinovda eng
# tozasi, 2026-12-24; boshqa model — data/.env da STT_OPENAI_MODEL), bo'lmasa to'g'ridan-to'g'ri ElevenLabs.
# Ovozli javob (TTS) o'zgarmaydi — ElevenLabs.
if docker ps --format '{{.Names}}' | grep -qx marketolog-hermes; then
    H="docker exec -u hermes -e HOME=/opt/data marketolog-hermes hermes"
    STT_MODEL=$(sed -n 's/^STT_OPENAI_MODEL=//p' data/.env | tail -1 | tr -d "\"' ")
    for p in default analitik content-maker copywriter designer targetolog support; do
        HP="$H"; [ "$p" = default ] || HP="$H -p $p"
        if grep -q '^VOICE_TOOLS_OPENAI_KEY=.' data/.env && grep -q '^STT_OPENAI_BASE_URL=.' data/.env; then
            $HP config set stt.provider openai --force >/dev/null 2>&1 || $HP config set stt.provider openai >/dev/null
            $HP config set stt.openai.model "${STT_MODEL:-elevenlabs/scribe-v3}" >/dev/null
        else
            $HP config set stt.provider elevenlabs --force >/dev/null 2>&1 || $HP config set stt.provider elevenlabs >/dev/null
        fi
    done
    echo "ovoz → matn: $(grep -q '^VOICE_TOOLS_OPENAI_KEY=.' data/.env && echo "OpenRouter (${STT_MODEL:-elevenlabs/scribe-v3})" || echo ElevenLabs)"
fi

python3 profiles/render_souls.py

# Tizim xabarlarining o'zbekcha tarjimasi (locales/uz.yaml) — har profil uyiga; tilni display.language: uz tanlaydi
for home in data data/profiles/analitik data/profiles/content-maker data/profiles/copywriter data/profiles/designer data/profiles/targetolog data/profiles/support; do
    [ -d "$home" ] || continue
    mkdir -p "$home/locales" && cp locales/uz.yaml "$home/locales/uz.yaml" && own "$home/locales"
done

# Restart va Marketolog botining "telegram connected" ini kutish (3 daqiqagacha). Band serverda Telegram plugini
# yuklanmay qolsa ("No adapter available for telegram") — bir marta qayta restart. Keyin agentlarning botlari:
# "telegram connected (profile: <agent>)".
restart() {
    since=$(date -u '+%Y-%m-%d %H:%M:%S')
    docker restart marketolog-hermes >/dev/null
    for i in $(seq 1 60); do
        sleep 3
        log=$(awk -v t="$since" '$1" "$2 >= t' data/logs/agent.log 2>/dev/null)
        echo "$log" | grep "telegram connected" | grep -vq "(profile:" && return 0
        echo "$log" | grep -q "No adapter available for telegram" && return 2
    done
    return 1
}
agents() {
    want=$(for p in analitik content-maker copywriter designer targetolog; do if grep -q '^TELEGRAM_BOT_TOKEN=.' "data/profiles/$p/.env" 2>/dev/null; then echo "$p"; fi; done)
    [ -n "$want" ] || return 0
    for i in $(seq 1 40); do          # the agents' bots connect one after another, ~15 s each
        log=$(awk -v t="$since" '$1" "$2 >= t' data/logs/agent.log 2>/dev/null)
        missing=""
        for p in $want; do echo "$log" | grep -q "telegram connected (profile: $p)" || missing="$missing $p"; done
        [ -z "$missing" ] && { echo "agentlarning botlari ulandi: $(echo $want | tr '\n' ' ')"; return 0; }
        sleep 3
    done
    echo "ulanmagan agent botlari:$missing — data/logs/agent.log ni tekshiring"
}
# the support bridge lives in Hermes' network namespace (network_mode: service:hermes): after a Hermes restart it
# is cut off ("Network is unreachable") until it is restarted too
support_follow() {
    for c in marketolog-worker marketolog-support marketolog-instagram; do
        docker ps --format '{{.Names}}' | grep -qx "$c" || continue
        docker restart "$c" >/dev/null && echo "$c qayta ulandi"
    done
}
printf "Restart... "
status=0; restart || status=$?
if [ "$status" = 2 ]; then
    printf "Telegram plugini yuklanmadi (server band), yana restart... "
    status=0; restart || status=$?
fi
if [ "$status" = 0 ]; then
    echo "tayyor: telegram connected"
    agents
    support_follow
    exit 0
fi
echo "'telegram connected' chiqmadi — data/logs/agent.log ni tekshiring"
exit 1
