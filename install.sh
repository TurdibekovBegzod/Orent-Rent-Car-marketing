#!/bin/sh
# Marketolog — toza o'rnatish (shablon). Oltita profilni hozirgi tuzilmada quradi: Marketolog (jamoa rahbari, Telegram),
# analitik, content-maker, copywriter, designer, targetolog — model, har platformadagi toollar, standart skill'lardan qoldiriladiganlari,
# repodagi skill papkalari, pluginlar, ovoz (STT/TTS — ElevenLabs), shriftlar, Kanban, SOUL. Mijoz ma'lumotlari, baza,
# kutubxona, xotira, suhbatlar va kalitlar KIRMAYDI. Hamma agent — Claude obunasi (claude-sonnet-5-5); AI rasm generatori
# va Gemini ulanmagan; YouTube videolari ko'rilmaydi.
#
# Oldin:  cp .env.example .env            (dashboard login/parol, domen)
#         mkdir -p data && cp data.env.example data/.env   (API kalitlar, Telegram bot)
#         [ixtiyoriy] cp -r client.example data/client     (standart mijoz — to'ldiring)
#         docker compose up -d
# Keyin:  sh install.sh                    (repo ildizidan; qayta ishga tushirsa ham bo'ladi)
set -e
cd "$(dirname "$0")"

C="${CONTAINER:-marketolog-hermes}"
# Hamma profil — Claude obunasi: data/.env dagi CLAUDE_CODE_OAUTH_TOKEN (`claude setup-token`; apply-env.sh har agentga
# yozadi) yoki `hermes auth add anthropic --type oauth`
MODEL="${MODEL:-claude-sonnet-5-5}"
PROVIDER="${PROVIDER:-anthropic}"
TZ_NAME="${TZ_NAME:-Asia/Tashkent}"
PROXY="${TRUSTED_PROXY:-172.31.99.1}"
H="docker exec -u hermes -e HOME=/opt/data $C hermes"
# Konteynerdagi hermes foydalanuvchisi: .env dagi HERMES_UID (masalan 1000 — sudo'siz serverda host foydalanuvchisi
# bilan bir xil), bo'lmasa 10000. Skript o'sha foydalanuvchi nomidan ishlasa — chown kerak emas.
HUID=$(sed -n 's/^HERMES_UID=\([0-9][0-9]*\).*/\1/p' .env 2>/dev/null | tail -1); HUID=${HUID:-10000}
own() { [ "$(id -u)" = "$HUID" ] || chown -R "$HUID:$HUID" "$@"; }

say() { printf '\n== %s\n' "$*"; }
docker ps --format '{{.Names}}' | grep -qx "$C" || { echo "Konteyner '$C' ishlamayapti — avval: docker compose up -d"; exit 1; }
[ -f data/.env ] || { echo "data/.env yo'q — data.env.example dan nusxa oling"; exit 1; }
grep -q '^\(CLAUDE_CODE_OAUTH_TOKEN\|ANTHROPIC_API_KEY\)=.' data/.env \
    || echo "!! data/.env da CLAUDE_CODE_OAUTH_TOKEN yo'q — agentlar model'ga ulanmaydi (oxiridagi ko'rsatmaga qarang)"

# --- 0. Tashqi vositalar: yt-dlp (video yuklash) va hujjat kutubxonalari (Word/PDF/Excel/PowerPoint) --------------
# Ular data/ ichida turadi (image yangilansa yo'qolmaydi) — git'da yo'q, shuning uchun shu yerda o'rnatiladi.
say "yt-dlp va kutubxonalar"
mkdir -p data/bin data/pylib
if [ ! -x data/bin/yt-dlp ]; then
    curl -fsSL https://github.com/yt-dlp/yt-dlp/releases/latest/download/yt-dlp -o data/bin/yt-dlp && chmod +x data/bin/yt-dlp
fi
echo "  yt-dlp $(docker exec "$C" /opt/data/bin/yt-dlp --version 2>/dev/null || echo '— ishlamadi')"
PYLIBS="python-docx==1.2.0 openpyxl==3.1.5 reportlab==5.0.1 matplotlib==3.11.2 numpy==2.5.4 lxml==6.1.3 pypdf==6.20.0 python-pptx==1.0.2 XlsxWriter==3.2.9"
if [ ! -d data/pylib/docx ] || [ ! -d data/pylib/openpyxl ]; then
    PYVER=$(docker exec "$C" /opt/hermes/.venv/bin/python -c 'import sys; print(f"{sys.version_info[0]}.{sys.version_info[1]}")')
    docker run --rm --user "$(id -u):$(id -g)" -e HOME=/tmp -v "$PWD/data/pylib:/out" "python:$PYVER-slim" \
        pip install --quiet --no-cache-dir --root-user-action=ignore --target /out $PYLIBS
fi
own data/bin data/pylib
echo "  kutubxonalar: $(ls data/pylib | grep -c dist-info) ta"

# Shriftlar (designer matn qatlami): Google Fonts, OFL/Apache, aniq commit — data/fonts/ da (git'da yo'q)
FONTS_REV=01d5d9f05246fb7090a8403b81257535cb1a088b     # google/fonts, 2026-09
mkdir -p data/fonts
for f in "ofl/inter/Inter[opsz,wght].ttf" "ofl/manrope/Manrope[wght].ttf" "ofl/rubik/Rubik[wght].ttf" \
         "ofl/nunito/Nunito[wght].ttf" "ofl/oswald/Oswald[wght].ttf" "ofl/bebasneue/BebasNeue-Regular.ttf" \
         "ofl/playfairdisplay/PlayfairDisplay[wght].ttf" "apache/robotoslab/RobotoSlab[wght].ttf" \
         "ofl/ebgaramond/EBGaramond[wght].ttf" "ofl/lobster/Lobster-Regular.ttf"; do
    n=$(basename "$f")
    [ -s "data/fonts/$n" ] && continue
    curl -fsSL "https://raw.githubusercontent.com/google/fonts/$FONTS_REV/$(printf '%s' "$f" | sed 's/\[/%5B/; s/\]/%5D/')" \
        -o "data/fonts/$n" || echo "  shrift yuklanmadi: $n"
done
own data/fonts
echo "  shriftlar: $(ls data/fonts | grep -c ttf) ta"

# --- 1. Marketolog (Hermes id: default) — jamoa rahbari, Telegram bot shunga ulanadi -------------------------------
say "Marketolog"
$H profile rename default marketolog >/dev/null 2>&1 || true
$H config set model.provider "$PROVIDER"
$H config set model.default "$MODEL"
$H config set timezone "$TZ_NAME"
$H config set dashboard.trusted_proxies "[\"$PROXY\"]"
$H config set skills.external_dirs '["/opt/marketolog/skills/marketolog"]'
$H config set plugins.enabled '["marketolog"]'
$H config set plugins.load_timeout_seconds 60     # band serverda Telegram plugini 10 s ga sig'may qoladi
$H config set stt.provider elevenlabs --force
$H config set stt.elevenlabs.diarize false
$H config set stt.language ""
$H config set platform_toolsets.cli '["a2a","ads","clarify","cronjob","file","kanban","memory","publish","session_search","skills","vision"]'
$H config set platform_toolsets.telegram '["a2a","ads","clarify","cronjob","file","kanban","memory","publish","session_search","skills","stt","vision"]'
$H kanban init >/dev/null 2>&1 || true

# Toollar ro'yxati — jonli tizimdagi holat (2026-12-24): targetolog'da ads_read (ads_report, ads_check) va business,
# Marketolog'da publish; ro'yxatdan tushib qolsa, agent o'sha asbobni ko'rmaydi.
# Har ishchining o'z Telegram boti bor (TELEGRAM_<AGENT>_BOT_TOKEN → sh apply-env.sh): u yerda platform_toolsets.telegram —
# faqat o'z ishining toollari (Kanban'dagi cli bilan bir xil, delegation va kanban'siz, ovoz uchun stt bilan).

# --- 2. content-maker — content plan, video ssenariy, AI prompt, video darslar (tahlil — analitik'da) ----------------
say "content-maker"
$H profile create content-maker --clone --description "Kontent yaratuvchi: content plan, Reels va YouTube ssenariylari (caption bilan), AI video/rasm prompti, video darslarni o'rganish." >/dev/null 2>&1 \
    || echo "  (profil bor — sozlamalar yangilanadi)"
CM="$H -p content-maker config set"
$CM model.provider "$PROVIDER"
$CM model.default "$MODEL"
$CM timezone "$TZ_NAME"
$CM skills.external_dirs '["/opt/marketolog/skills/content-maker", "/opt/marketolog/skills/shared"]'
$CM plugins.enabled '["content_maker"]'
$CM stt.provider elevenlabs --force
$CM stt.elevenlabs.diarize true
$CM stt.language ""
$CM platform_toolsets.cli '["a2a","business","content","documents","file","library","memory","session_search","skills","team","todo","video_watch","vision","web"]'
$CM platform_toolsets.telegram '["a2a","business","clarify","content","cronjob","documents","file","library","memory","session_search","skills","stt","todo","video_watch","vision","web"]'

# --- 3. copywriter — kontent va sotuv matni, mijoz psixologiyasi (tadqiqot toollari yo'q — analitik'da) -------------
say "copywriter"
$H profile create copywriter --clone-from content-maker --description "Copywriter: kontent matni (caption, karusel, foydali post, bio) va sotuv matni (Meta reklama, landing, VSL, taklif, Direct), mijoz psixologiyasi." >/dev/null 2>&1 \
    || echo "  (profil bor — sozlamalar yangilanadi)"
CW="$H -p copywriter config set"
$CW model.provider "$PROVIDER"
$CW model.default "$MODEL"
$CW timezone "$TZ_NAME"
$CW skills.external_dirs '["/opt/marketolog/skills/copywriter", "/opt/marketolog/skills/shared"]'
$CW plugins.enabled '["copywriter"]'
$CW stt.provider elevenlabs --force
$CW stt.elevenlabs.diarize true
$CW stt.language ""
$CW platform_toolsets.cli '["a2a","business","content","documents","file","library","memory","session_search","skills","team","todo","vision","web"]'
$CW platform_toolsets.telegram '["a2a","business","clarify","content","cronjob","documents","file","library","memory","session_search","skills","stt","todo","vision","web"]'

# --- 4. designer — statik vizual: post, karusel, story, reklama kreativi; rang / mijoz rasmi + matn qatlami ----------
# AI rasm generatori ulanmagan (image_gen yo'q): dizayner rang, gradient, mijoz fotosi, matn va logo bilan ishlaydi, AI rasm
# kerak bo'lsa shuni aytadi va prompt beradi
say "designer"
$H profile create designer --clone-from copywriter --description "Dizayner: Instagram post, karusel slaydlari, story va Reels muqovasi, reklama kreativlari, banner — vizual g'oya, ranglar, rang / mijoz rasmi ustiga aniq matn va logo, format tekshiruvi, brend kit (AI rasm generatori yo'q — prompt beradi)." >/dev/null 2>&1 \
    || echo "  (profil bor — sozlamalar yangilanadi)"
DS="$H -p designer config set"
$DS model.provider "$PROVIDER"
$DS model.default "$MODEL"
$DS timezone "$TZ_NAME"
$DS skills.external_dirs '["/opt/marketolog/skills/designer"]'
$DS plugins.enabled '["designer"]'
$DS platform_toolsets.cli '["a2a","content","design","documents","file","instagram","library","memory","session_search","skills","team","todo","vision"]'
$DS platform_toolsets.telegram '["a2a","clarify","content","cronjob","design","documents","file","instagram","library","memory","session_search","skills","stt","todo","vision"]'

# --- 5. targetolog — o'z Meta reklama kabineti: natijalar, to'xtatish, post boost'i (PAUSED; yoqish — Marketolog) ----
# Faqat keraklilari: o'z toollari (ads), instagram_insights, content_find/content_note_save, document_read; web, kutubxona,
# Apify, terminal yo'q. Designer'dan klonlanadi — unda lokal skill yo'q.
say "targetolog"
$H profile create targetolog --clone-from designer --description "Targetolog: mijozning o'z Meta reklama kabineti — ishlayotgan reklamalar natijasi va nima to'xtatiladi / davom etadi / kengaytiriladi, o'z postini boost qilish (to'xtatilgan holatda tayyorlaydi, foydalanuvchi tugma bilan yoqadi), auditoriya, byudjet va kampaniya rejasi." >/dev/null 2>&1 \
    || echo "  (profil bor — sozlamalar yangilanadi)"
TG="$H -p targetolog config set"
$TG model.provider "$PROVIDER"
$TG model.default "$MODEL"
$TG timezone "$TZ_NAME"
$TG skills.external_dirs '["/opt/marketolog/skills/targetolog"]'
$TG plugins.enabled '["targetolog"]'
$TG platform_toolsets.cli '["a2a","ads","ads_read","business","content","documents","file","instagram","memory","skills","team","todo","video_watch","vision"]'
$TG platform_toolsets.telegram '["a2a","ads","ads_activate","ads_read","business","clarify","content","cronjob","documents","file","instagram","memory","skills","stt","todo","video_watch","vision"]'

# --- 6. analitik — tahlil, bo'limlar bo'yicha: shaxsiy akkaunt, raqobatchilar (kontent + reklama), target tarixi, ----
# trendlar va video, haftalik hisobot (skills/analitik/<bo'lim>/). Yangi bo'lim — yangi skill papkasi. Reklama kabinetidan
# faqat ads_report (ads_read — o'qish); to'xtatish va boost — targetolog'da. content-maker'dan klonlanadi (tadqiqot skill'lari).
say "analitik"
$H profile create analitik --clone-from content-maker --description "Analitik: o'z Instagram akkauntimiz statistikasi va auditi, raqobatchilar (akkaunt, Reels, Meta Ad Library reklamalari), target tarixi (o'z reklamalarimiz oylar bo'yicha), trendlar va video tadqiqot, haftalik umumiy hisobot." >/dev/null 2>&1 \
    || echo "  (profil bor — sozlamalar yangilanadi)"
AN="$H -p analitik config set"
$AN model.provider "$PROVIDER"
$AN model.default "$MODEL"
$AN timezone "$TZ_NAME"
$AN skills.external_dirs '["/opt/marketolog/skills/analitik", "/opt/marketolog/skills/shared"]'
$AN plugins.enabled '["analitik"]'
$AN stt.provider elevenlabs --force
$AN stt.elevenlabs.diarize true
$AN stt.language ""
$AN platform_toolsets.cli '["a2a","ads_read","business","content","documents","file","instagram","instagram_discovery","memory","meta_ads","session_search","skills","team","todo","video_watch","vision","web","youtube"]'
$AN platform_toolsets.telegram '["a2a","ads_read","business","clarify","content","cronjob","documents","file","instagram","instagram_discovery","memory","meta_ads","session_search","skills","stt","todo","video_watch","vision","web","youtube"]'

# --- 6b. support — kompaniyaga Instagram Direct'dan (support/instagram.py) va Telegram akkauntdan (support/bridge.py)
# yozganlarga javob, Hermes API server orqali. Faqat yo'riqnoma funksiyalari (plugins/support) va humanizer --------------
say "support"
$H profile create support --no-skills --no-alias --description "Support: kompaniyaga Instagram Direct va Telegram akkaunt orqali yozgan mijozlarga javob beradi." >/dev/null 2>&1 \
    || echo "  (profil bor — sozlamalar yangilanadi)"
SP="$H -p support config set"
$SP model.provider "$PROVIDER"
$SP model.default "$MODEL"
$SP timezone "$TZ_NAME"
# memory va session_search yo'q: ular profilning hamma mijozlariga umumiy, bir mijozning gapi boshqasiga chiqmasin
# humanizer SOUL ichida (render_souls.py), skills toolset'i kerak emas
$SP platform_toolsets.api_server '["support"]'
$SP platform_toolsets.cli '["support"]'
$SP plugins.enabled '["support"]'
# Hermes bilan keladigan pluginlar (brauzer, web-qidiruv, rasm/video yasash, boshqa messenjerlar) bu profilda o'chiq
# (model provayderlari — modelga ulanish; dashboard_auth — panel kirishi: ularga tegilmaydi)
$SP plugins.disabled "$(docker exec "$C" sh -c 'cd /opt/hermes/plugins && for f in */plugin.yaml */*/plugin.yaml; do
    case "$f" in model-providers/*|dashboard_auth/*|\*) ;; *) dirname "$f" ;; esac; done' | sed 's/.*/"&"/' | paste -sd, - | sed 's/.*/[&]/')"
$SP skills.external_dirs '["/opt/marketolog/skills/support"]'
# o'z API kaliti: Hermes /p/support/ ga murojaatni shu bilan tekshiradi (ko'prik shu faylni o'qiydi)
grep -q '^API_SERVER_KEY=.' data/profiles/support/.env 2>/dev/null \
    || printf 'API_SERVER_KEY=%s\n' "$(openssl rand -hex 32)" >> data/profiles/support/.env
mkdir -p data/support && own data/support data/profiles/support/.env
# mijozlar navbati (Redis) paroli: shu serverdagi boshqa dasturlar o'qiy olmasin
grep -q '^REDIS_PASSWORD=.' .env.support 2>/dev/null \
    || (umask 077 && printf 'REDIS_PASSWORD=%s\n' "$(openssl rand -hex 24)" >> .env.support)

# --- 7. Standart (bundled) skill'lar: ishchilarda faqat keraklilari qoladi, qolgani zaxiraga, qayta qo'shilmaydi -----
say "Standart skill'lar"
prune() {   # $1 = profil, $2 = qoladigan skill'lar (bo'shliq bilan)
    P="data/profiles/$1"
    $H -p "$1" skills opt-out >/dev/null 2>&1 || true
    B="$P/backups/skills-removed-$(date +%F)"
    (cd "$P/skills" 2>/dev/null && find . -name SKILL.md | sed 's#^\./##; s#/SKILL.md$##') | while read -r d; do
        case " $2 " in *" $d "*) continue ;; esac
        mkdir -p "$B/$(dirname "$d")"
        mv "$P/skills/$d" "$B/$d"
    done
    [ -d "$B" ] && own "$P/backups"
    echo "  $1: $(cd "$P/skills" && find . -name SKILL.md | wc -l) ta qoldi"
}
# YouTube videolari ko'rilmaydi — media/youtube-content (YouTube transkriptlari) qoldirilmaydi
prune content-maker "creative/humanizer web/blocked-page-recovery creative/baoyu-infographic productivity/pdf productivity/docx productivity/notion productivity/xlsx"
prune analitik "research/competitor-news-monitor research/grounded-citations web/blocked-page-recovery"
prune copywriter "creative/humanizer"
prune designer ""
prune targetolog ""
prune support ""

# --- 8. Pluginlar va SOUL ------------------------------------------------------------------------------------------
say "Pluginlar va SOUL"
sh plugins/deploy.sh
# ads_activate (boost'ni yoqish) — faqat o'z Telegram botida; Hermes yangi plugin toolset'ini cli'da ham o'zi yoqadi
$H -p targetolog tools disable ads_activate --platform cli >/dev/null
# team_post (jamoa guruhida gaplashish) — faqat Kanban'da; o'z botida kerak emas
for p in analitik content-maker copywriter designer targetolog; do $H -p "$p" tools disable team --platform telegram >/dev/null; done
# Gemini ishlatilmaydi — --clone nusxalagan bo'lsa, kaliti ishchilardan olib tashlanadi (keyin kalitlarni apply-env.sh tarqatadi)
for p in analitik content-maker copywriter designer targetolog; do
    f="data/profiles/$p/.env"
    [ -f "$f" ] && sed -i '/^\(export \)\{0,1\}\(GEMINI_API_KEY\|GOOGLE_API_KEY\)=/d' "$f"
done
python3 profiles/render_souls.py
# Tizim xabarlari o'zbekcha (to'xtash/yonish, yangi suhbat, tasdiq tugmalari, xatolar): locales/uz.yaml;
# ovozli xabar matni chatga qaytarib yozilmaydi (stt.echo_transcripts false); "💾 Self-improvement review: …"
# xabarlari chiqmaydi (display.memory_notifications off — xotira va skill'lar baribir jimgina yangilanadi)
for p in default analitik content-maker copywriter designer targetolog support; do
    home=data/profiles/$p; [ "$p" = default ] && home=data
    mkdir -p "$home/locales" && cp locales/uz.yaml "$home/locales/uz.yaml"
    HP="$H"; [ "$p" = default ] || HP="$H -p $p"
    $HP config set display.language uz >/dev/null
    $HP config set stt.echo_transcripts false >/dev/null
    $HP config set tts.provider elevenlabs >/dev/null     # ovoz: STT ham, TTS ham — ElevenLabs (ELEVENLABS_API_KEY)
    $HP config set display.memory_notifications off >/dev/null
done
mkdir -p data/client data/kanban/progress && own data/client data/kanban
# Kutubxonalar data/ dan tashqarida: knowledge/<profil>/ va knowledge/shared/ (konteynerda /opt/marketolog/knowledge)
for lib in shared marketolog content-maker copywriter designer; do mkdir -p "knowledge/$lib/books" "knowledge/$lib/inbox"; done
own knowledge

# --- 9. Qayta ishga tushirish va tekshiruv --------------------------------------------------------------------------
say "Qayta ishga tushirish"
docker restart "$C" >/dev/null
sleep 20
$H profile list 2>&1 | tail -6
grep -q '^\(CLAUDE_CODE_OAUTH_TOKEN\|ANTHROPIC_API_KEY\)=.' data/.env || echo "
!! Agentlar Claude obunasida ($MODEL) ishlaydi, lekin data/.env da CLAUDE_CODE_OAUTH_TOKEN yo'q.
   Kompyuteringizda: claude setup-token → tokenni data/.env ga CLAUDE_CODE_OAUTH_TOKEN= qatoriga → sh apply-env.sh
   yoki serverda: docker exec -it -u hermes -e HOME=/opt/data $C hermes auth add anthropic --type oauth"
cat <<'EOF'

Tayyor. Qolgani:
  - Telegram: data/.env ga TELEGRAM_MARKETOLOG_BOT_TOKEN (jamoa rahbari), xohlasangiz har agentning o'z boti —
    TELEGRAM_ANALITIK_BOT_TOKEN, TELEGRAM_CONTENT_MAKER_BOT_TOKEN, TELEGRAM_COPYWRITER_BOT_TOKEN, TELEGRAM_DESIGNER_BOT_TOKEN,
    TELEGRAM_TARGETOLOG_BOT_TOKEN — va TELEGRAM_ALLOWED_USERS (vergul bilan ID'lar) → sh apply-env.sh.
    Har agentga alohida bot; bitta bot ikki serverda bir vaqtda ishlay olmaydi.
  - Standart mijoz: client.example/ ni data/client/ ga nusxalab to'ldiring → python3 profiles/render_souls.py.
    Bo'lmasa agentlar mijoz profilini birinchi ishda so'raydi. Dizayner uchun logo va fotolar: data/client/brand/.
  - AI rasm generatori ulanmagan: dizayner rang, matn, logo va mijoz fotolari bilan ishlaydi, AI rasm uchun prompt beradi.
  - Meta reklama kabineti (targetolog): data/.env ga META_ADS_ACCESS_TOKEN, META_AD_ACCOUNT_ID, META_PAGE_ID
    (README "Meta reklama kabineti") → sh apply-env.sh.
  - Domen: nginx/ dagi konfig va certbot (README).
  - ElevenLabs kaliti IP bilan cheklangan bo'lsa — yangi server IP'sini ElevenLabs sozlamalariga qo'shing.
EOF
