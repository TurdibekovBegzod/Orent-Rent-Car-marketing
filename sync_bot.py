"""Marketolog's bot follows the one saved in the client's panel (Marketing → Connections → Telegram bot).

sync-bot.sh runs this every half a minute: the panel is asked which bot it has now (POST {PANEL_URL}/api/hermes/bot
with PANEL_KEY); when its token is not the one in data/.env, the new one is written there. Exit code 10 then tells the
script to apply it (apply-env.sh: the new bot is logged out of the cloud, Hermes restarted, the support bridge
reconnected); 0: nothing to do. A token is never printed, only a bot's id (the digits before the colon).
"""

import json
import os
import re
import sys
import urllib.error
import urllib.request

ENV = "data/.env"
KEYS = ("TELEGRAM_MARKETOLOG_BOT_TOKEN", "TELEGRAM_BOT_TOKEN")     # apply-env.sh makes the second follow the first
TOKEN = re.compile(r"\d{5,15}:[A-Za-z0-9_-]{30,64}")
CHANGED = 10


def values(lines):
    """{key: value} of a .env's lines, quotes taken off."""
    out = {}
    for line in lines:
        key, sep, value = line.partition("=")
        key = key.strip().removeprefix("export ").strip()
        if sep and re.fullmatch(r"[A-Za-z0-9_]+", key):
            out[key] = value.strip().strip("'\"")
    return out


def current(lines):
    """The bot token Marketolog runs now ('' when none)."""
    have = values(lines)
    return next((have[k] for k in KEYS if have.get(k)), "")


def rewritten(lines, token):
    """The lines with Marketolog's bot token replaced (the key that names it is kept; none yet: one is added)."""
    have = values(lines)
    key = next((k for k in KEYS if have.get(k)), next((k for k in KEYS if k in have), KEYS[0]))
    out, done = [], False
    for line in lines:
        name = line.partition("=")[0].strip().removeprefix("export ").strip()
        if name == key and "=" in line:
            out.append(f"{key}={token}")
            done = True
        else:
            out.append(line)
    return out if done else out + [f"{key}={token}"]


def asked(url, key, timeout=15):
    """The panel's bot now: its token, or '' when the panel did not answer, has none, or gave something else."""
    req = urllib.request.Request(f"{url.rstrip('/')}/api/hermes/bot", data=b"{}", method="POST",
                                 headers={"Content-Type": "application/json", "Authorization": f"Bearer {key}"})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:      # noqa: S310 — the client's own panel
            got = json.loads(r.read() or b"{}")
    except (urllib.error.URLError, TimeoutError, OSError, ValueError):
        return ""
    token = str(got.get("token") or "") if isinstance(got, dict) and got.get("ok") else ""
    return token if TOKEN.fullmatch(token) else ""


def write(path, lines):
    """As apply-env.sh writes a .env: whole, readable by its owner alone, owned by Hermes' user."""
    tmp = f"{path}.tmp"
    with open(tmp, "w", encoding="utf-8") as fh:
        fh.write("\n".join(lines) + "\n")
    os.chmod(tmp, 0o600)
    uid = int(os.environ.get("HUID") or 10000)
    if hasattr(os, "getuid") and os.getuid() != uid:
        os.chown(tmp, uid, uid)
    os.replace(tmp, path)


def main(path=ENV):
    try:
        lines = open(path, encoding="utf-8").read().splitlines()
    except OSError:
        return 0
    have = values(lines)
    url, key = have.get("PANEL_URL", ""), have.get("PANEL_KEY", "")
    if not (url.startswith("http") and key):
        return 0                                   # no panel: the bot is whatever data/.env says
    token, now = asked(url, key), current(lines)
    if not token or token == now:
        return 0
    write(path, rewritten(lines, token))
    print(f"panelda bot almashgan: {now.split(':')[0] or 'yo‘q'} → {token.split(':')[0]}")
    return CHANGED


if __name__ == "__main__":
    sys.exit(main())
