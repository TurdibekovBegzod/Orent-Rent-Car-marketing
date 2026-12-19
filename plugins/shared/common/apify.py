"""Minimal Apify client shared by the Instagram and YouTube tools.

Every paid call is cached for a few hours (the same account or query asked again the same day costs nothing)
and logged, so the tools can tell the agent when something is checked over and over — the agent then
suggests a cron job to the client once, in a normal tone."""

import hashlib
import json
import os
import threading
import time
import urllib.error
import urllib.request
from pathlib import Path

CACHE_DIR = Path(os.environ.get("APIFY_CACHE_DIR", "/opt/data/cache/apify"))
CACHE_TTL = 6 * 3600
NO_CACHE = {"streamers~youtube-video-downloader"}     # returns download links; videos are cached elsewhere
REPEAT_WINDOW = 7 * 86400
REPEAT_HINT_AT = 3
_last = threading.local()


def token() -> str:
    from .env import env
    return env("APIFY_TOKEN")


def _subject(actor_input: dict) -> str:
    """What was asked about (account, URL or query) — for the repeat counter."""
    for key in ("username", "usernames", "searchQueries"):
        if actor_input.get(key):
            v = actor_input[key]
            return ",".join(map(str, v)) if isinstance(v, list) else str(v)
    urls = actor_input.get("startUrls") or actor_input.get("videos") or []
    return ",".join(str(u.get("url") if isinstance(u, dict) else u) for u in urls)


def _usage(actor: str, subject: str) -> int:
    """Log a paid call; return how many paid calls this subject had in the last REPEAT_WINDOW."""
    log = CACHE_DIR / "usage.jsonl"
    now = time.time()
    try:
        CACHE_DIR.mkdir(parents=True, exist_ok=True)
        with open(log, "a", encoding="utf-8") as fh:
            fh.write(json.dumps({"t": now, "actor": actor, "subject": subject}, ensure_ascii=False) + "\n")
        count = 0
        for line in log.read_text(encoding="utf-8").splitlines()[-2000:]:
            e = json.loads(line)
            if e.get("subject") == subject and now - e.get("t", 0) <= REPEAT_WINDOW:
                count += 1
        return count
    except Exception:
        return 0


def last_call() -> dict:
    """Cache / repeat info of this thread's last run_actor — tools add it to their result."""
    return dict(getattr(_last, "meta", {}) or {})


def run_actor(actor: str, actor_input: dict, timeout: int = 240, fresh: bool = False) -> list:
    """Run an actor (e.g. 'apify~instagram-scraper') synchronously; return its dataset items.
    Results are reused for CACHE_TTL unless fresh=True."""
    _last.meta = {}
    cacheable = actor not in NO_CACHE
    key = hashlib.sha1((actor + json.dumps(actor_input, sort_keys=True, ensure_ascii=False)).encode()).hexdigest()
    cached = CACHE_DIR / f"{key}.json"
    if cacheable and not fresh and cached.is_file() and time.time() - cached.stat().st_mtime < CACHE_TTL:
        try:
            items = json.loads(cached.read_text(encoding="utf-8"))
            age = int((time.time() - cached.stat().st_mtime) // 60)
            _last.meta = {"cached": True, "age_minutes": age,
                          "note": f"Result from the cache ({age} minutes old) — Apify was not paid again. "
                                  "If the latest data is needed, call with fresh=true."}
            return items
        except Exception:
            pass
    items = _call(actor, actor_input, timeout)
    if cacheable:
        try:
            CACHE_DIR.mkdir(parents=True, exist_ok=True)
            cached.write_text(json.dumps(items, ensure_ascii=False), encoding="utf-8")
        except Exception:
            pass
    subject = _subject(actor_input)
    count = _usage(actor, subject) if subject else 0
    if count >= REPEAT_HINT_AT:
        _last.meta = {"repeat": count, "hint": (
            f"'{subject[:60]}' was checked through Apify {count} times in the last 7 days (each one paid). If this "
            "is needed regularly, suggest to the client once, plainly, automating it with cron "
            "(for example, checking once a week and sending the result automatically). Do the requested job anyway.")}
    return items


def _call(actor: str, actor_input: dict, timeout: int) -> list:
    tok = token()
    if not tok:
        raise RuntimeError("APIFY_TOKEN not found — add it to the profile's .env file.")
    req = urllib.request.Request(
        f"https://api.apify.com/v2/acts/{actor}/run-sync-get-dataset-items?timeout={timeout - 20}",
        data=json.dumps(actor_input).encode(),
        headers={"Authorization": f"Bearer {tok}", "Content-Type": "application/json"},
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            items = json.loads(resp.read().decode("utf-8") or "[]")
    except urllib.error.HTTPError as exc:
        body = exc.read().decode("utf-8", "replace")[:300]
        if exc.code in (401, 403):
            raise RuntimeError(f"Apify token is invalid or has no permission ({exc.code}).") from exc
        if exc.code == 402:
            raise RuntimeError("Apify credits are exhausted — check the balance at console.apify.com.") from exc
        raise RuntimeError(f"Apify error {exc.code}: {body}") from exc
    if isinstance(items, dict):
        items = [items]
    errors = [i for i in items if i.get("error") and not (i.get("url") or i.get("username") or i.get("id"))]
    if errors and len(errors) == len(items):
        raise RuntimeError(f"Apify: {errors[0].get('errorDescription') or errors[0]['error']}")
    return [i for i in items if i not in errors]


def clip(text, limit: int) -> str:
    text = (text or "").strip()
    return text[:limit] + ("…" if len(text) > limit else "")


def fail(exc) -> str:
    return json.dumps({"success": False, "error": str(exc)}, ensure_ascii=False)


def limit_arg(args: dict, default: int = 12, maximum: int = 50) -> int:
    try:
        return max(1, min(int(args.get("limit") or default), maximum))
    except (TypeError, ValueError):
        return default
