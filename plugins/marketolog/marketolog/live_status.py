"""Live status in Telegram while Kanban workers run, so the user sees the team is working.

A background thread in the gateway process (started once by the marketolog plugin) checks the Kanban board every
few seconds. For every Telegram chat that subscribed to tasks (Marketolog creates them from that chat):
  - while a task of the chat is queued or running, "typing…" stays on (sendChatAction every ~4.5 s);
  - one status message is sent and then edited as the work moves: task given, worker started, each step the worker
    reported (common/progress.py writes them), blocked, done — e.g. "• @content-maker: YouTube'dan qidiryapti: …";
  - when no task of the chat is left, the message is closed with "✅".
In the team group (TELEGRAM_TEAM_GROUP) only "typing…" is kept: there team_room.py, ticked by this same thread, lets
every agent post its own steps with its own bot, for orders from any chat.
Plain text, no Markdown. Talks to the Telegram Bot API directly with Marketolog's TELEGRAM_BOT_TOKEN. Never raises."""

import fcntl
import json
import logging
import os
import sqlite3
import sys
import threading
import time
import urllib.parse
import urllib.request
from pathlib import Path

from . import team_room
from .common.team_chat import api_url

logger = logging.getLogger(__name__)

KANBAN_DB = Path(os.environ.get("HERMES_KANBAN_DB") or "/opt/data/kanban.db")
PROGRESS_DIR = Path(os.environ.get("KANBAN_PROGRESS_DIR", "/opt/data/kanban/progress"))
STATE_FILE = PROGRESS_DIR / "_live_status.json"
LOCK_FILE = PROGRESS_DIR / "_live_status.lock"
ACTIVE = {"triage", "todo", "ready", "running", "blocked", "review"}
WORKING = ACTIVE - {"blocked"}            # no "typing" while the task waits for the user's answer
POLL = 3.0
TYPING_EVERY = 4.5
EDIT_EVERY = 3.0
MAX_LINES = 14
RECENT = 6 * 3600                         # only tasks created in the last 6 hours
HEADER_RUN = "⏳ Jamoa ishlayapti"
HEADER_DONE = "✅ Jamoa ishni tugatdi"

_started = False
_lock_fh = None


def _token() -> str:
    tok = os.environ.get("TELEGRAM_BOT_TOKEN", "")
    if tok:
        return tok
    try:
        for line in open("/opt/data/.env", encoding="utf-8"):
            if line.startswith("TELEGRAM_BOT_TOKEN="):
                return line.split("=", 1)[1].strip().strip("'\"")
    except OSError:
        pass
    return ""


def _api(method: str, **params) -> dict:
    tok = _token()
    if not tok:
        return {}
    data = urllib.parse.urlencode({k: v for k, v in params.items() if v not in (None, "")}).encode()
    req = urllib.request.Request(api_url(tok, method), data=data, method="POST")
    try:
        with urllib.request.urlopen(req, timeout=10) as resp:
            return json.loads(resp.read().decode("utf-8") or "{}")
    except Exception as exc:
        logger.debug("live_status %s failed: %s", method, exc)
        return {}


def _event_line(kind: str, who: str, title: str):
    return {
        "created": f"📋 {who}'ga vazifa berildi: «{title}»",
        "spawned": f"▶️ {who} ishni boshladi",
        "rate_limited": f"⏸ {who}: limitga urildi — biroz kutib, davom etadi",
        "blocked": f"❓ {who}: savol bor — Marketolog sizga yozadi",
        "unblocked": f"▶️ {who} davom etyapti",
        "completed": f"✅ {who}: «{title}» tayyor",
    }.get(kind)


def _snapshot() -> dict:
    """{chat_key: {"chat_id", "thread_id", "tasks": [...], "lines": [(t, text)]}} for recent Telegram tasks."""
    if not KANBAN_DB.is_file():
        return {}
    con = sqlite3.connect(f"file:{KANBAN_DB}?mode=ro", uri=True, timeout=3)
    try:
        rows = con.execute(
            "SELECT s.task_id, s.chat_id, s.thread_id, s.chat_type, t.title, t.assignee, t.status, t.created_at "
            "FROM kanban_notify_subs s JOIN tasks t ON t.id = s.task_id "
            "WHERE s.platform = 'telegram' AND t.created_at > ?", (int(time.time() - RECENT),)).fetchall()
        chats = {}
        for task_id, chat_id, thread_id, chat_type, title, assignee, status, created in rows:
            thread = thread_id if (chat_type or "").lower() not in ("dm", "private", "direct") else ""
            key = f"{chat_id}:{thread or ''}"
            chat = chats.setdefault(key, {"chat_id": chat_id, "thread_id": thread, "tasks": [], "lines": []})
            who = f"@{assignee}" if assignee else "jamoa"
            chat["tasks"].append({"id": task_id, "status": status, "created": created})
            seen_spawn = False
            for kind, ts in con.execute("SELECT kind, created_at FROM task_events WHERE task_id = ? ORDER BY id",
                                        (task_id,)):
                if kind == "spawned":
                    if seen_spawn:
                        continue
                    seen_spawn = True
                line = _event_line(kind, who, (title or "")[:70])
                if line:
                    chat["lines"].append((ts, line))
            path = PROGRESS_DIR / f"{task_id}.jsonl"
            if path.is_file():
                for raw in path.read_text(encoding="utf-8").splitlines()[-40:]:
                    try:
                        item = json.loads(raw)
                        chat["lines"].append((item["t"], f"• {who}: {item['text']}"))
                    except Exception:
                        continue
        return chats
    finally:
        con.close()


def _load_state() -> dict:
    try:
        return json.loads(STATE_FILE.read_text(encoding="utf-8"))
    except Exception:
        return {}


def _save_state(state: dict) -> None:
    try:
        PROGRESS_DIR.mkdir(parents=True, exist_ok=True)
        STATE_FILE.write_text(json.dumps(state, ensure_ascii=False), encoding="utf-8")
    except Exception:
        pass


def _render(header: str, lines: list) -> str:
    lines = [text for _, text in sorted(lines, key=lambda x: x[0])]
    if len(lines) > MAX_LINES:
        lines = ["…"] + lines[-MAX_LINES:]
    return header + "\n\n" + "\n".join(lines) if lines else header


def _tick(state: dict) -> None:
    now = time.time()
    chats = _snapshot()
    for key, chat in chats.items():
        st = state.get(key)
        active = [t for t in chat["tasks"] if t["status"] in ACTIVE]
        if not st:
            if not active:
                continue                              # nothing running here — no status message
            st = state[key] = {"since": min(t["created"] for t in active) - 2, "message_id": None,
                               "text": "", "edited": 0, "typing": 0}
        lines = [ln for ln in chat["lines"] if ln[0] >= st["since"]]
        session = [t for t in chat["tasks"] if t["created"] >= st["since"] or t["status"] in ACTIVE]
        running = any(t["status"] in ACTIVE for t in session)
        if running and any(t["status"] in WORKING for t in session) and now - st["typing"] >= TYPING_EVERY:
            _api("sendChatAction", chat_id=chat["chat_id"], action="typing", message_thread_id=chat["thread_id"])
            st["typing"] = now
        if str(chat["chat_id"]) == team_room.group_id():
            continue                                  # the agents speak there themselves (team_room)
        text = _render(HEADER_RUN if running else HEADER_DONE, lines)
        if text != st["text"] and (now - st["edited"] >= EDIT_EVERY or not running):
            if st["message_id"]:
                _api("editMessageText", chat_id=chat["chat_id"], message_id=st["message_id"], text=text)
            else:
                sent = _api("sendMessage", chat_id=chat["chat_id"], text=text, disable_notification="true",
                            message_thread_id=chat["thread_id"])
                st["message_id"] = (sent.get("result") or {}).get("message_id")
            st["text"], st["edited"] = text, now
        if not running and st["text"].startswith(HEADER_DONE):
            state.pop(key, None)                      # closed — the next job starts a new message
    for key in [k for k in state if k not in chats]:
        state.pop(key, None)


def _loop() -> None:
    state, room = _load_state(), team_room.load_state()
    while True:
        try:
            _tick(state)
            _save_state(state)
        except Exception as exc:
            logger.debug("live_status tick failed: %s", exc)
        try:
            team_room.tick(room)
            team_room.save_state(room)
        except Exception as exc:
            logger.warning("team_room tick failed: %s", exc)
        time.sleep(POLL)


def start() -> None:
    """Start the status thread once, only inside the gateway process (not in CLI runs or Kanban workers)."""
    global _started, _lock_fh
    if _started or "gateway" not in sys.argv[1:3] or os.environ.get("HERMES_KANBAN_TASK"):
        return
    try:
        PROGRESS_DIR.mkdir(parents=True, exist_ok=True)
        _lock_fh = open(LOCK_FILE, "w")
        fcntl.flock(_lock_fh, fcntl.LOCK_EX | fcntl.LOCK_NB)   # one status thread per container
    except OSError:
        return
    _started = True
    threading.Thread(target=_loop, name="marketolog-live-status", daemon=True).start()
    logger.info("marketolog live status started (Telegram typing + status message for Kanban work)")
