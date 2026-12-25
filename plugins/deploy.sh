#!/bin/sh
# Ishchi profilga pluginini o'rnatadi: plugins/<profil>/<plugin>/ + plugins/shared/* → data/profiles/<profil>/plugins/<plugin>/
# shared/ — bitta manba (bitta baza, bitta kutubxona formati); har profil o'z toollarini o'z __init__.py ida ro'yxatdan o'tkazadi.
# Ishga tushirish (repo ildizidan): sh plugins/deploy.sh            — hamma profillar (marketolog = default profil, data/)
#                                  sh plugins/deploy.sh copywriter — faqat bittasi
# Keyin: docker restart marketolog-hermes, va data/logs/agent.log da "telegram connected" ni tekshiring.
set -e
cd "$(dirname "$0")/.."

[ $# -eq 0 ] && set -- analitik content-maker copywriter designer targetolog support marketolog
TS=$(date +%Y%m%d-%H%M%S)
# Konteynerdagi hermes foydalanuvchisi: .env dagi HERMES_UID, bo'lmasa 10000 (install.sh va apply-env.sh dagidek)
HUID=$(sed -n 's/^HERMES_UID=\([0-9][0-9]*\).*/\1/p' .env 2>/dev/null | tail -1); HUID=${HUID:-10000}
own() { [ "$(id -u)" = "$HUID" ] || chown -R "$HUID:$HUID" "$@"; }

for prof in "$@"; do
    home="data/profiles/$prof"; [ "$prof" = marketolog ] && home=data     # default profil — data/ ning o'zi
    [ -d "$home" ] || { echo "Profil yo'q: $prof"; exit 1; }
    manifest=$(find "plugins/$prof" -mindepth 2 -maxdepth 2 -name plugin.yaml | head -1)
    [ -n "$manifest" ] || { echo "plugins/$prof/<plugin>/plugin.yaml topilmadi"; exit 1; }
    name=$(basename "$(dirname "$manifest")")
    dst="$home/plugins"
    build="data/.plugin-build-$prof-$TS"

    # 1. Yig'ish: profil papkasi + shared modullar (nom to'qnashsa — to'xtaydi)
    rm -rf "$build"; mkdir -p "$build"
    cp -r "plugins/$prof/$name" "$build/$name"
    shared=plugins/shared/*/
    [ "$prof" = support ] && shared=       # mijozga javob beradigan agent: faqat o'z uchta funksiyasi, umumiy modullar yo'q
    for m in $shared; do
        m=$(basename "$m")
        [ -e "$build/$name/$m" ] && { echo "$prof: '$m' ham plugins/shared da, ham plugins/$prof da"; rm -rf "$build"; exit 1; }
        cp -r "plugins/shared/$m" "$build/$name/$m"
    done
    find "$build" -name __pycache__ -prune -exec rm -rf {} +

    # 2. Eski nusxa zaxiraga (bitta umumiy plugin davridagi content_maker ham), yangisi joyiga
    mkdir -p "$dst"
    for old in "$dst/$name" "$dst/content_maker"; do
        [ -d "$old" ] || continue
        mkdir -p "data/backups/plugins-$prof-$TS"
        mv "$old" "data/backups/plugins-$prof-$TS/"
    done
    mv "$build/$name" "$dst/$name"
    rmdir "$build"
    own "$dst"
    if [ -d "data/backups/plugins-$prof-$TS" ]; then own "data/backups/plugins-$prof-$TS"; fi
    echo "$prof: $name → $dst/$name ($(find "$dst/$name" -name '*.py' | wc -l) ta .py). config: plugins.enabled: [$name]"
done
