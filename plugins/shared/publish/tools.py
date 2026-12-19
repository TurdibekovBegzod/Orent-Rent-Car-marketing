"""Publishing to the team's own Instagram — Marketolog only: instagram_post_prepare and instagram_publish.

prepare: checks the files (the team's own, under /opt/data), the caption and the time, stores a draft — nothing goes
to Instagram. Marketolog shows the user the files and the caption first.
publish: the same two locks as ads_activate (ads/boost.py), so the model alone can never post:
  1. pre_tool_call returns {"action": "approve"} → Hermes asks the user in Telegram with buttons (no answer, cron and
     one-shot sessions fail closed);
  2. post_approval_response records the user's tap for exactly this post; the handler refuses without it (15 min).
Approved with a time in the future → "scheduled": a gateway thread publishes it when due and tells the chat.
discard: drops a draft or a scheduled post — nothing was posted."""

import json
import logging
import os
import re
import sys
import threading
import time
import urllib.parse
import urllib.request
from datetime import datetime, timedelta
from pathlib import Path

from ..ads import api
from ..common.apify import clip, fail
from ..common.env import team_env
from ..common.team_chat import api_url
from . import instagram, store

logger = logging.getLogger(__name__)

ROOT = Path(os.environ.get("PUBLISH_FILES_ROOT", "/opt/data"))
KINDS = {"reel": "Reels", "photo": "rasmli post", "carousel": "karusel", "story": "story"}
MAX_IMAGE, MAX_VIDEO = 8 * 1024 * 1024, 300 * 1024 * 1024
MAX_AHEAD = 30                                 # days
APPROVAL_WINDOW = 900
RULE_PREFIX = "instagram_publish:"
_approvals: dict = {}          # post_id → when the user tapped an approve button (gateway process memory)
_scheduler = False


def _tz():
    name = team_env("TIMEZONE") or "Asia/Tashkent"
    try:
        from zoneinfo import ZoneInfo
        return ZoneInfo(name)
    except Exception:
        from datetime import timezone
        return timezone(timedelta(hours=5), "Asia/Tashkent")


def _session(name: str) -> str:
    try:
        from gateway.session_context import get_session_env
        return get_session_env(name, "")
    except Exception:
        return os.environ.get(name, "")


def _file(path, allowed: dict) -> dict:
    text = str(path or "").strip()
    if text.startswith("MEDIA:"):
        text = text[6:].strip()
    p = Path(text).expanduser()
    try:
        p = p.resolve(strict=True)
    except (OSError, RuntimeError):
        raise ValueError(f"File not found: {clip(text, 120)}")
    if ROOT not in p.parents or any(part.startswith(".") for part in p.relative_to(ROOT).parts):
        raise ValueError(f"Only the team's own files under {ROOT} can be posted: {clip(text, 120)}")
    ext = p.suffix.lower()
    if ext not in allowed:
        raise ValueError(f"{p.name}: not a supported file (pictures: jpg, png, webp; videos: mp4, mov)")
    size = p.stat().st_size
    video = ext in instagram.VIDEO
    if size > (MAX_VIDEO if video else MAX_IMAGE):
        raise ValueError(f"{p.name}: too big ({size // 1048576} MB; Instagram takes pictures up to 8 MB, "
                         "videos up to 300 MB)")
    return {"path": str(p), "name": p.name, "type": "video" if video else "image", "mb": round(size / 1048576, 1)}


def _when(text) -> tuple:
    """'' / 'now' → (None, 'hozir'); 'YYYY-MM-DD HH:MM' in the client's time zone → (timestamp, label)."""
    value = str(text or "").strip().lower()
    if value in ("", "now", "hozir"):
        return None, "hozir"
    tz = _tz()
    try:
        at = datetime.strptime(value.replace("t", " ")[:16], "%Y-%m-%d %H:%M").replace(tzinfo=tz)
    except ValueError:
        raise ValueError("publish_at must be 'YYYY-MM-DD HH:MM' in the client's time zone, or empty for now")
    now = datetime.now(tz)
    if at <= now + timedelta(minutes=2):
        raise ValueError(f"publish_at {value} has passed (now {now:%Y-%m-%d %H:%M}) — leave it empty to post now")
    if at > now + timedelta(days=MAX_AHEAD):
        raise ValueError(f"publish_at can be at most {MAX_AHEAD} days ahead")
    return at.timestamp(), f"{at:%Y-%m-%d %H:%M} ({getattr(tz, 'key', 'Asia/Tashkent')})"


def summary(p: dict) -> str:
    """The confirmation text the user sees next to the Telegram buttons."""
    files = ", ".join(f["name"] for f in p["files"])
    cap = clip(p.get("caption"), 160) or "matnsiz"
    lines = [f"Instagram'ga joylash (@{p.get('instagram') or 'akkaunt'})", "",
             f"📌 Turi: {KINDS[p['kind']]}", f"🗂 Fayllar: {files}"]
    if p.get("cover"):
        lines.append(f"🖼 Muqova: {p['cover']['name']}")
    lines += [f"🕒 Vaqti: {p['when_text']}", f"✏️ Matn: «{cap}»", "", "Tasdiqlasangiz, post hammaga ko'rinadi."]
    return "\n".join(lines)


def instagram_post_prepare(args: dict, **kwargs) -> str:
    a = args or {}
    kind = str(a.get("kind") or "").strip().lower()
    if kind not in KINDS:
        return fail("kind must be one of: reel, photo, carousel, story")
    raw = a.get("files") or []
    raw = raw if isinstance(raw, list) else [raw]
    caption = str(a.get("caption") or "").strip()
    try:
        if kind == "reel":
            files = [_file(f, instagram.VIDEO) for f in raw]
            if len(files) != 1:
                raise ValueError("A Reels takes exactly one video file")
        elif kind == "photo":
            files = [_file(f, instagram.IMAGE) for f in raw]
            if len(files) != 1:
                raise ValueError("A photo post takes exactly one picture")
        elif kind == "story":
            files = [_file(f, {**instagram.IMAGE, **instagram.VIDEO}) for f in raw]
            if len(files) != 1:
                raise ValueError("A story takes exactly one picture or video")
        else:
            files = [_file(f, {**instagram.IMAGE, **instagram.VIDEO}) for f in raw]
            if not 2 <= len(files) <= 10:
                raise ValueError("A carousel takes 2-10 pictures or videos")
        cover = _file(a["cover"], instagram.IMAGE) if a.get("cover") and kind == "reel" else None
        if len(caption) > 2200:
            raise ValueError(f"The caption is {len(caption)} characters; Instagram allows 2200")
        if len(re.findall(r"#\w", caption)) > 30 or len(re.findall(r"@\w", caption)) > 20:
            raise ValueError("Instagram allows at most 30 hashtags and 20 @mentions in a caption")
        due, when_text = _when(a.get("publish_at"))
        pub = instagram.Publisher()
        quota = pub.quota()
        if quota["used"] >= quota["total"]:
            raise ValueError(f"Instagram's limit of {quota['total']} API posts per 24 hours is used up")
        username = api.get(pub.ig, fields="username").get("username")
    except api.NotConnected as exc:
        return json.dumps({"success": False, "connected": False, "error": str(exc)}, ensure_ascii=False)
    except ValueError as exc:
        return fail(str(exc))
    except api.ApiError as exc:
        return fail(api.explain(exc))
    if kind == "story" and caption:
        caption = ""                                   # stories have no caption through the API
    payload = {"kind": kind, "files": files, "cover": cover, "caption": caption,
               "share_to_feed": a.get("share_to_feed") is not False, "due": due, "when_text": when_text,
               "instagram": username, "chat_id": _session("HERMES_SESSION_CHAT_ID"),
               "platform": _session("HERMES_SESSION_PLATFORM"), "task": os.environ.get("HERMES_KANBAN_TASK")}
    post_id = store.create(payload, due)
    return json.dumps({
        "success": True, "post_id": post_id, "status": "draft — nothing is on Instagram yet",
        "kind": kind, "files": files, "cover": cover, "caption": caption, "when": when_text,
        "instagram": username, "quota_left_24h": quota["total"] - quota["used"],
        "expires_in_hours": store.TTL // 3600, "confirmation_text": summary(payload),
        "next": ("Show the user exactly what will be posted: every file as a MEDIA:<path> line and the caption as "
                 "it is, with the time. Only when the user says to post it, call instagram_publish with this "
                 "post_id — Telegram then asks the user to confirm with a button. Changes → prepare again.")},
        ensure_ascii=False)


def _run(post_id: str, p: dict) -> dict:
    try:
        res = instagram.run(p)
    except Exception as exc:                  # never leave a post stuck in "publishing"
        msg = api.explain(exc) if isinstance(exc, api.ApiError) else str(exc)
        store.finish(post_id, "failed", {"error": msg})
        return {"success": False, "post_id": post_id, "status": "failed",
                "error": f"Instagram did not take the post: {msg}. Nothing is retried automatically — check the "
                         "account before preparing it again."}
    res["published"] = datetime.now(_tz()).strftime("%Y-%m-%d %H:%M")
    store.finish(post_id, "published", res)
    return {"success": True, "post_id": post_id, "status": "published", **res}


def instagram_publish(args: dict, **kwargs) -> str:
    a = args or {}
    action = str(a.get("action") or "publish").strip().lower()
    if action == "list":
        return json.dumps({"success": True, "posts": store.recent(10)}, ensure_ascii=False)
    post_id = str(a.get("post_id") or "").strip().lower()
    if action not in ("publish", "discard"):
        return fail("action must be publish, discard or list")
    post = store.get(post_id)
    if not post:
        return fail(f"There is no post {post_id!r}. Latest: {json.dumps(store.recent(5), ensure_ascii=False)}")
    if action == "discard":
        if post["status"] not in ("draft", "scheduled") or not store.claim(post_id, post["status"], "discarded"):
            return fail(f"This post is {post['status']} — it can't be discarded.")
        return json.dumps({"success": True, "post_id": post_id, "status": "discarded",
                           "note": "Nothing was posted."}, ensure_ascii=False)
    if post["expired"]:
        return fail("This draft was prepared more than 3 days ago — prepare it again.")
    if post["status"] != "draft":
        return fail(f"This post is already {post['status']}.")
    tapped = _approvals.get(post_id)
    if not tapped or time.time() - tapped > APPROVAL_WINDOW:
        return fail("BLOCKED: no confirmation from the user's Telegram button for this post. instagram_publish asks "
                    "for it by itself — call it only in the user's chat, right after the user says to post it. If "
                    "the user pressed Deny or did not answer in time, nothing is posted.")
    p = post["payload"]
    _approvals.pop(post_id, None)
    if p.get("due") and p["due"] > time.time() + 60:
        if not store.claim(post_id, "draft", "scheduled"):
            return fail("This post is being handled already.")
        return json.dumps({"success": True, "post_id": post_id, "status": "scheduled", "when": p["when_text"],
                           "note": "It will be posted at that time by itself; this chat gets the link. To cancel: "
                                   "instagram_publish action discard."}, ensure_ascii=False)
    if not store.claim(post_id, "draft", "publishing"):
        return fail("This post is being published or was already handled.")
    return json.dumps(_run(post_id, p), ensure_ascii=False)


# --- the two locks (Marketolog plugin hooks) ----------------------------------

def pre_tool_call(tool_name: str = "", args=None, **kwargs):
    """Escalate instagram_publish (action publish) to Hermes' human-approval gate with the post's summary."""
    if tool_name != "instagram_publish":
        return None
    a = args if isinstance(args, dict) else {}
    if str(a.get("action") or "publish").strip().lower() != "publish":
        return None
    post_id = str(a.get("post_id") or "").strip().lower()
    post = store.get(post_id)
    if not post or post["status"] != "draft" or post["expired"]:
        return None                       # the handler explains; there is nothing to approve
    return {"action": "approve", "message": summary(post["payload"]), "rule_key": RULE_PREFIX + post_id}


def post_approval_response(pattern_key: str = "", choice: str = "", decided_by: str = "", **kwargs):
    """Record a human approve tap for one post — the handler's second lock."""
    prefix = "plugin_rule:" + RULE_PREFIX
    if str(pattern_key).startswith(prefix) and choice in ("once", "session", "always") and decided_by != "aux_llm":
        _approvals[str(pattern_key)[len(prefix):]] = time.time()
    return None


# --- scheduled posts (gateway thread) -------------------------------------------

def _notify(p: dict, text: str) -> None:
    token, chat = team_env("TELEGRAM_BOT_TOKEN"), p.get("chat_id")
    if not token or not chat or p.get("platform") != "telegram":
        return
    try:
        data = urllib.parse.urlencode({"chat_id": chat, "text": text, "disable_web_page_preview": "false"}).encode()
        urllib.request.urlopen(api_url(token, "sendMessage"), data=data, timeout=20).read()
    except Exception as exc:
        logger.warning("publish: notify failed: %s", exc)


def tick() -> None:
    for post_id in store.due_now():
        if not store.claim(post_id, "scheduled", "publishing"):
            continue
        p = store.get(post_id)["payload"]
        res = _run(post_id, p)
        if res["success"]:
            _notify(p, f"✅ Instagram'ga joylandi ({KINDS[p['kind']]}): {res.get('permalink') or ''}")
        else:
            _notify(p, f"⚠️ Rejalashtirilgan post ({KINDS[p['kind']]}, {p['when_text']}) joylanmadi: {res['error']}")


def start_scheduler() -> None:
    """Gateway only: a thread that publishes approved posts when their time comes."""
    global _scheduler
    if _scheduler or "gateway" not in sys.argv[1:3] or os.environ.get("HERMES_KANBAN_TASK"):
        return
    _scheduler = True

    def loop():
        while True:
            try:
                tick()
            except Exception as exc:          # never let the thread die
                logger.warning("publish scheduler: %s", exc)
            time.sleep(30)

    threading.Thread(target=loop, name="instagram-publish", daemon=True).start()
