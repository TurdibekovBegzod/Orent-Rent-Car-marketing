#!/usr/bin/env bash
# Lokal kompyuterdan serverga deploy (Git Bash):  bash deploy/deploy.sh [ssh-host]
set -euo pipefail

HOST="${1:-rentcar}"
cd "$(dirname "$0")/.."
RELEASE="/srv/rentcar/releases/$(date +%Y%m%d%H%M%S)"

echo "==> Panel frontend build (frontend/ -> backend/panel/static/panel)"
( cd frontend && npm ci --no-audit --no-fund && PANEL_PREFIX=marketing npm run build )
test -f backend/panel/static/panel/monitor.html

echo "==> Kod yuklanmoqda: $HOST:$RELEASE"
tar -czf - \
  --exclude='.venv' --exclude='__pycache__' --exclude='*.pyc' \
  --exclude='.env' --exclude='db.sqlite3' --exclude='staticfiles' \
  backend deploy \
| ssh -o ConnectTimeout=20 "$HOST" "mkdir -p '$RELEASE' && tar --no-same-owner --no-same-permissions -xzf - -C '$RELEASE'"

echo "==> Serverda o'rnatish"
ssh -o ConnectTimeout=20 "$HOST" "bash '$RELEASE/deploy/remote-deploy.sh' '$RELEASE'"
