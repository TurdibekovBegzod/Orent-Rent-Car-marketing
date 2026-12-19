#!/bin/sh
# Bir martalik: Docker + nginx sayt + SSL. Ishga tushirish: sudo sh ~/marketolog/server-setup.sh
# Boshqa saytlarga tegmaydi; nginx -t xato bersa, o'zgarishni qaytaradi.
set -e
D=marketolog.46-8-114-78.sslip.io
cd "$(dirname "$0")"
[ "$(id -u)" = 0 ] || { echo "sudo bilan ishga tushiring"; exit 1; }

echo "== Docker"
command -v docker >/dev/null || curl -fsSL https://get.docker.com | sh
docker --version && docker compose version

echo "== nginx: $D"
cp "nginx/$D.conf" "/etc/nginx/sites-available/$D"
ln -sf "/etc/nginx/sites-available/$D" "/etc/nginx/sites-enabled/$D"
if ! nginx -t; then
    rm -f "/etc/nginx/sites-enabled/$D" "/etc/nginx/sites-available/$D"
    echo "nginx konfigida xato - qaytarildi, boshqa saytlar o'zgarmadi"; exit 1
fi
systemctl reload nginx

echo "== SSL (certbot email va shartlarni so'raydi)"
certbot --nginx -d "$D"

echo "== Tayyor: https://$D"
