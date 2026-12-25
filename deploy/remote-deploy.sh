#!/usr/bin/env bash
# Serverda root sifatida ishlaydi (deploy/deploy.sh chaqiradi):
#   bash /srv/rentcar/releases/<vaqt>/deploy/remote-deploy.sh /srv/rentcar/releases/<vaqt>
# Har bir qadam qayta ishga tushirishga chidamli (idempotent).
set -euo pipefail

RELEASE="${1:?release papkasi berilmadi}"
ROOT=/srv/rentcar
APP_USER=rentcar
DOMAIN=orientrentcar.ceo-ai.uz
SITE_CONF=/etc/nginx/sites-available/$DOMAIN
SNIPPET=/etc/nginx/snippets/rentcar-django.conf
PG_CLUSTER=rentcar
PG_PORT=5433
PANEL_PREFIX=marketing

log() { printf '\n==> %s\n' "$*"; }
cd /

log "Tizim paketlari"
need=()
for p in python3-venv python3-pip postgresql curl; do
  dpkg -s "$p" >/dev/null 2>&1 || need+=("$p")
done
if [ ${#need[@]} -gt 0 ]; then
  apt-get update -qq
  DEBIAN_FRONTEND=noninteractive apt-get install -y -qq "${need[@]}"
fi

log "Foydalanuvchi va papkalar"
id "$APP_USER" >/dev/null 2>&1 || useradd --system --home-dir "$ROOT" --no-create-home --shell /usr/sbin/nologin "$APP_USER"
install -d -m 755 -o root -g root "$ROOT" "$ROOT/releases" "$ROOT/staticfiles"

# Panelning O'Z PostgreSQL klasteri (nomi rentcar, port 5433): shu serverdagi boshqa tizimlarning klasteriga
# (masalan 5432 dagi) tegilmaydi — ularning pg_hba.conf va bazalari o'zlariniki.
log "PostgreSQL (o'z klasteri: $PG_CLUSTER, port $PG_PORT; peer auth, parolsiz)"
PG_VER=$(ls /usr/lib/postgresql | sort -n | tail -1)
pg_lsclusters -h | awk '{print $2}' | grep -qx "$PG_CLUSTER" || pg_createcluster "$PG_VER" "$PG_CLUSTER" --port "$PG_PORT"
pg_lsclusters -h | awk -v c="$PG_CLUSTER" '$2 == c {print $4}' | grep -qx online || pg_ctlcluster "$PG_VER" "$PG_CLUSTER" start
pg() { runuser -u postgres -- psql -p "$PG_PORT" -tAc "$1"; }
[ "$(pg "SELECT 1 FROM pg_roles WHERE rolname='$APP_USER'")" = 1 ] \
  || runuser -u postgres -- createuser -p "$PG_PORT" "$APP_USER"
[ "$(pg "SELECT 1 FROM pg_database WHERE datname='$APP_USER'")" = 1 ] \
  || runuser -u postgres -- createdb -p "$PG_PORT" -O "$APP_USER" "$APP_USER"

log ".env (faqat yo'q bo'lsa yaratiladi)"
if [ ! -f "$ROOT/.env" ]; then
  gen() { python3 -c 'import secrets, sys; print(secrets.token_urlsafe(int(sys.argv[1])))' "$1"; }
  umask 027
  cat > "$ROOT/.env" <<EOF
DJANGO_DEBUG=0
DJANGO_SECRET_KEY=$(gen 50)
DJANGO_ALLOWED_HOSTS=$DOMAIN
DJANGO_CSRF_TRUSTED_ORIGINS=https://$DOMAIN
DJANGO_STATIC_ROOT=$ROOT/staticfiles
DJANGO_ADMIN_URL=admin/
POSTGRES_DB=$APP_USER
POSTGRES_USER=$APP_USER
POSTGRES_PORT=$PG_PORT
EOF
  umask 022
fi
grep -q '^POSTGRES_PORT=' "$ROOT/.env" || echo "POSTGRES_PORT=$PG_PORT" >> "$ROOT/.env"
# Panel saytning /marketing/ qismida turadi (bosh sahifa — operatsion markaz): Django o'z manzillarini shu bilan yozadi,
# webhook va maxfiylik manzillari ham shundan olinadi. Qiymat boshida / siz yoziladi.
grep -q '^PANEL_PREFIX=' "$ROOT/.env" || echo "PANEL_PREFIX=$PANEL_PREFIX" >> "$ROOT/.env"
if grep -q '^PUBLIC_URL=' "$ROOT/.env"; then
  sed -i "s|^PUBLIC_URL=.*|PUBLIC_URL=https://$DOMAIN/$PANEL_PREFIX|" "$ROOT/.env"
else
  echo "PUBLIC_URL=https://$DOMAIN/$PANEL_PREFIX" >> "$ROOT/.env"
fi
# maxfiylik sahifasi panel ostida emas, saytning o'zida (/privacy)
grep -q '^META_LEADFORM_PRIVACY_URL=' "$ROOT/.env" || echo "META_LEADFORM_PRIVACY_URL=https://$DOMAIN/privacy" >> "$ROOT/.env"
# Meta kalitlari, ID'lari va brendlar .env da emas: panelda kiritiladi va bazada shu kalit bilan shifrlanadi
# (marketing/vault.py). Bir marta yaratiladi, keyin o'zgartirilmaydi: yo'qolsa yoki almashsa, bazadagilar ochilmaydi.
if ! grep -q '^FIELD_ENCRYPTION_KEY=.' "$ROOT/.env"; then
  key=$(python3 -c 'import base64, os; print(base64.urlsafe_b64encode(os.urandom(32)).decode())')
  {
    echo ""
    echo "# Bazadagi Meta kalitlari va brendlarni shifrlash kaliti (Fernet). Almashtirmang va yo'qotmang."
    echo "FIELD_ENCRYPTION_KEY=$key"
  } >> "$ROOT/.env"
  echo "FIELD_ENCRYPTION_KEY yaratildi (.env)"
fi
chown root:"$APP_USER" "$ROOT/.env"
chmod 640 "$ROOT/.env"

cat > "$ROOT/manage" <<'EOF'
#!/bin/sh
# Django manage.py o'rami. Misol: runuser -u rentcar -- /srv/rentcar/manage migrate
export DJANGO_ENV_FILE=/srv/rentcar/.env
cd /srv/rentcar/app
exec /srv/rentcar/venv/bin/python manage.py "$@"
EOF
chmod 755 "$ROOT/manage"

log "Python muhiti"
[ -x "$ROOT/venv/bin/python" ] || python3 -m venv "$ROOT/venv"
"$ROOT/venv/bin/pip" install -q --root-user-action=ignore --upgrade pip
"$ROOT/venv/bin/pip" install -q --root-user-action=ignore -r "$RELEASE/backend/requirements.txt"

log "Kod: ruxsatlar va bytecode"
chown -R root:root "$RELEASE"
find "$RELEASE" -type d -exec chmod 755 {} +
find "$RELEASE" -type f -exec chmod 644 {} +
chmod 755 "$RELEASE/deploy/"*.sh
"$ROOT/venv/bin/python" -m compileall -q "$RELEASE/backend"

log "Yangi versiyaga o'tish"
ln -sfn "$RELEASE/backend" "$ROOT/app.tmp"
mv -Tf "$ROOT/app.tmp" "$ROOT/app"

log "Static fayllar va migratsiya"
"$ROOT/manage" collectstatic --noinput -v 0
runuser -u "$APP_USER" -- "$ROOT/manage" migrate --noinput
runuser -u "$APP_USER" -- "$ROOT/manage" check --deploy --fail-level ERROR

log "systemd"
install -m 644 "$RELEASE"/deploy/systemd/*.service "$RELEASE"/deploy/systemd/*.timer /etc/systemd/system/
systemctl daemon-reload
# Bitrix24 ishlatilmaydi (egasining qarori, 2026-12-25): uning taymeri o'rnatilmaydi, lidlar Telegramga boradi
systemctl enable --now rentcar-purge.timer rentcar-leads.timer
# Avtomobillar ro'yxati nusxasi (sotuvchi agentning qidiruvi): operatsion markaz shu serverda bo'lsagina. Uning bazasi
# faqat o'qiladi (deploy/fleet-snapshot.py), nusxa /var/lib/rentcar-fleet/catalog.json ga yoziladi.
if [ -f /home/orient-agent/data/orient-agent.db ] && id orient-agent >/dev/null 2>&1; then
  install -m 755 "$RELEASE/deploy/fleet-snapshot.py" "$ROOT/fleet-snapshot.py"
  install -m 755 "$RELEASE/deploy/sales-snapshot.py" "$ROOT/sales-snapshot.py"
  install -d -m 2750 -o orient-agent -g "$APP_USER" /var/lib/rentcar-fleet
  grep -q '^ORIENT_CATALOG_FILE=' "$ROOT/.env" || echo "ORIENT_CATALOG_FILE=/var/lib/rentcar-fleet/catalog.json" >> "$ROOT/.env"
  grep -q '^ORIENT_SALES_FILE=' "$ROOT/.env" || echo "ORIENT_SALES_FILE=/var/lib/rentcar-fleet/sales.json" >> "$ROOT/.env"
  grep -q '^ORIENT_URL=' "$ROOT/.env" || echo "ORIENT_URL=http://127.0.0.1:8300" >> "$ROOT/.env"
  systemctl enable --now rentcar-fleet.timer
fi
systemctl enable rentcar.service
systemctl restart rentcar.service

log "nginx"
install -m 644 "$RELEASE/deploy/nginx/rentcar-ratelimit.conf" /etc/nginx/conf.d/rentcar-ratelimit.conf
snippet_backup=""
if [ -f "$SNIPPET" ]; then snippet_backup="$SNIPPET.prev"; cp "$SNIPPET" "$snippet_backup"; fi
install -m 644 "$RELEASE/deploy/nginx/rentcar-django.conf" "$SNIPPET"
backup=""
if ! grep -q "snippets/rentcar-django.conf" "$SITE_CONF"; then
  backup="$SITE_CONF.bak-$(date +%Y%m%d%H%M%S)"
  cp "$SITE_CONF" "$backup"
  awk -v inc="    include $SNIPPET;" \
    '!done && /listen \[::\]:443 ssl/ { print inc; print ""; done=1 } { print }' \
    "$backup" > "$SITE_CONF"
fi
if ! nginx -t 2>/tmp/nginx-test.log; then
  cat /tmp/nginx-test.log
  if [ -n "$backup" ]; then cp "$backup" "$SITE_CONF"; echo "nginx konfiguratsiyasi qaytarildi"; fi
  if [ -n "$snippet_backup" ]; then cp "$snippet_backup" "$SNIPPET"; echo "nginx snippet qaytarildi"; fi
  exit 1
fi
systemctl reload nginx

log "Sog'liq tekshiruvi"
ok=0
for _ in $(seq 1 20); do
  if curl -fsS -H "Host: $DOMAIN" http://127.0.0.1:8001/api/health/ >/dev/null 2>&1; then ok=1; break; fi
  sleep 1
done
if [ "$ok" != 1 ]; then
  journalctl -u rentcar.service -n 40 --no-pager
  echo "XATO: backend javob bermadi"; exit 1
fi
echo "backend ishlayapti"

log "Eski versiyalarni tozalash (oxirgi 3 tasi qoladi)"
touch "$RELEASE"     # nusxalangan papkaning sanasi eski bo'lishi mumkin: ishlayotgan versiya o'chib ketmasin
ls -1dt "$ROOT"/releases/*/ | tail -n +4 | xargs -r rm -rf --

log "Tayyor: $RELEASE"
