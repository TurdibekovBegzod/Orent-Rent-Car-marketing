"""Live status in Telegram while Kanban workers run, so the user sees the team is working.

A background thread in the gateway process (started once by the marketolog plugin) checks the Kanban board every
few seconds. For every Telegram chat that subscribed to tasks (Marketolog creates them from that chat):
  - while a task of the chat is queued or running, "typing…" stays on (sendChatAction every ~4.5 s);
  - one status card is sent ~20 s after the job starts (under Marketolog's own "Vazifa berildi" reply) and then
    edited as the work moves — one line per task, the running one with its latest step under it:
        ⏳ Jamoa ishlayapti · 6 daqiqa

        ✅ Analitik — Bizning Instagram holatini tahlil qilish
        ▶️ Content-maker — 30 kunlik kontent reja
              ↳ Excel jadval tayyorlayapti
  - the card stays the chat's last message while the job runs: when Marketolog writes in that chat (an answer, a
    question, a file — any send through its Telegram adapter) the card is sent again under it and the old one is
    deleted, MOVE_QUIET seconds after the last such message; a message of the user's that gets no reply in
    MOVE_IN_WAIT seconds moves it too. The user, 2026-12-21: "savol-javobdan keyin pastda, oxirgi xabar bo'lib
    tursin — bo'lmasa esdan chiqib qoladi";
  - when no task of the chat is left, the card shrinks to one line: "✅ Jamoa ishni tugatdi · 12 daqiqa · 2 agent".
Agents by name, never "@content-maker" (Telegram linked only "@content"); the user, 2026-12-21: the old card was a
16-line log with repeated steps. In the team group (TELEGRAM_TEAM_GROUP) only "typing…" is kept: there team_room.py,
ticked by this same thread, lets every agent post its own steps with its own bot, for orders from any chat.
Plain text, no Markdown. Talks to the Telegram Bot API directly with Marketolog's TELEGRAM_BOT_TOKEN. Never raises."""

import fcntl
import functools
import inspect
import json
import logging
import os
import re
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
RECENT = 6 * 3600                         # only tasks created in the last 6 hours
FIRST_DELAY = 20.0                        # the card comes under Marketolog's own "Vazifa berildi" reply
MOVE_QUIET = 3.0                          # a reply in several parts moves the card once, after the last part
MOVE_IN_WAIT = 90.0                       # the user's message: wait for Marketolog's reply, then move under both
TITLE_MAX = 48
STEP_MAX = 60
HEADER_DONE = "✅ Jamoa ishni tugatdi"
NAMES = {"analitik": "Analitik", "content-maker": "Content-maker", "copywriter": "Copywriter",
         "designer": "Dizayner", "targetolog": "Targetolog", "marketolog": "Marketolog", "default": "Marketolog"}
ICONS = {"done": "✅", "running": "▶️", "blocked": "❓", "queued": "🕓", "stopped": "⏹"}
STATES = {"triage": "queued", "todo": "queued", "ready": "queued", "running": "running", "review": "running",
          "blocked": "blocked", "done": "done"}

_started = False
_lock_fh = None
_activity: dict = {}                      # chat_id -> {"out": time of Marketolog's last message, "in": the user's}
_sends_watched = False
_NOT_MESSAGES = {"send_typing", "send_draft", "send_or_update_status"}   # no new message in the chat


async def note_incoming(event=None, **kwargs):
    """pre_gateway_dispatch hook: the user wrote in a Telegram chat. Observer only — always lets the message on."""
    try:
        source = getattr(event, "source", None)
        if source is not None and "telegram" in str(getattr(source, "platform", "")).lower():
            _activity.setdefault(str(source.chat_id), {})["in"] = time.time()
    except Exception:
        pass
    return None


def _watched(fn):
    @functools.wraps(fn)
    async def send(self, *args, **kwargs):
        result = await fn(self, *args, **kwargs)
        try:
            chat_id = kwargs.get("chat_id", args[0] if args else None)
            if chat_id is not None and getattr(result, "success", True) is not False:
                _activity.setdefault(str(chat_id), {})["out"] = time.time()
        except Exception:
            pass
        return result

    send.live_status = True
    return send


def watch_sends() -> bool:
    """Note every message Marketolog's Telegram adapter sends (its text, files, buttons), so the card knows it is no
    longer the last message. The card itself goes through _api, not the adapter. True once the adapter is wrapped."""
    global _sends_watched
    if _sends_watched:
        return True
    for name, mod in list(sys.modules.items()):
        if mod is None or "telegram" not in name or not name.endswith("adapter"):
            continue
        for cls in list(vars(mod).values()):
            if not (isinstance(cls, type) and "send" in vars(cls) and getattr(cls, "MAX_MESSAGE_LENGTH", 0) == 4096):
                continue
            for attr, fn in list(vars(cls).items()):
                if (attr.startswith("send") and attr not in _NOT_MESSAGES and inspect.iscoroutinefunction(fn)
                        and not getattr(fn, "live_status", False)):
                    setattr(cls, attr, _watched(fn))
            _sends_watched = True
            logger.info("live status: %s.%s sends watched (the card stays the last message)", name, cls.__name__)
    return _sends_watched


def _buried(chat_id, st: dict, now: float) -> bool:
    """A message came after the card and the chat has gone quiet: time to send the card again under it."""
    act = _activity.get(str(chat_id)) or {}
    out_t, in_t, sent = act.get("out", 0), act.get("in", 0), st.get("sent", 0)
    if out_t > sent and now - out_t >= MOVE_QUIET:
        return True
    return in_t > sent and in_t > out_t and now - in_t >= MOVE_IN_WAIT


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


def _name(assignee) -> str:
    return NAMES.get(assignee or "", (assignee or "jamoa").capitalize())


def _short(text, limit: int) -> str:
    """One short line: no "(…)" asides, agents by name instead of "@name", cut at a word."""
    text = re.sub(r"\s*\([^)]*\)", "", str(text or "")).strip()
    text = re.sub(r"@([a-z][\w-]*)", lambda m: NAMES.get(m.group(1), m.group(1)), text)
    text = re.sub(r"\s+", " ", text)
    if len(text) <= limit:
        return text
    return text[:limit].rsplit(" ", 1)[0].rstrip(",.:;—- ") + "…"


def _snapshot() -> dict:
    """{chat_key: {"chat_id", "thread_id", "tasks": [{"id", "status", "created", "who", "title", "step"}]}}."""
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
            chat = chats.setdefault(key, {"chat_id": chat_id, "thread_id": thread, "tasks": []})
            if any(t["id"] == task_id for t in chat["tasks"]):
                continue                              # one task, several subscriptions
            steps = []                                # (time, text) of the current run
            for kind, ts in con.execute("SELECT kind, created_at FROM task_events WHERE task_id = ? ORDER BY id",
                                        (task_id,)):
                if kind in ("spawned", "unblocked"):
                    steps = [(ts, "")]
                elif kind == "rate_limited":
                    steps.append((ts, "limitga urildi — biroz kutib, davom etadi"))
            path = PROGRESS_DIR / f"{task_id}.jsonl"
            if path.is_file():
                for raw in path.read_text(encoding="utf-8").splitlines()[-40:]:
                    try:
                        item = json.loads(raw)
                        steps.append((float(item["t"]), str(item["text"])))
                    except Exception:
                        continue
            step = max(steps, key=lambda x: x[0])[1] if steps else ""
            chat["tasks"].append({"id": task_id, "status": status, "created": created, "assignee": assignee or "",
                                  "who": _name(assignee), "title": _short(title or task_id, TITLE_MAX),
                                  "step": _short(step, STEP_MAX)})
        return chats
    finally:
        con.close()


def _render(tasks: list, since: float, now: float, running: bool) -> str:
    """The card: one line per task while the job runs; a single line once it is over."""
    minutes = max(0, int((now - since) // 60))   # whole minutes, like a stopwatch: 0 first (the user, 2026-12-21:
                                               # "birdaniga 1 daqiqa deyapti — 0 dan boshlagin")
    states = [STATES.get(t["status"], "stopped") for t in tasks]
    if not running:
        agents = len({t["assignee"] or t["who"] for t in tasks})
        head = "⏹ Jamoa ishni to'xtatdi" if "stopped" in states else HEADER_DONE
        took = f"{minutes} daqiqa" if minutes else "1 daqiqadan kam"
        return f"{head} · {took} · {agents} agent"
    waiting = all(st in ("blocked", "done", "stopped") for st in states)
    head = "❓ Jamoa savolingizni kutyapti" if waiting else f"⏳ Jamoa ishlayapti · {minutes} daqiqa"
    lines = []
    for t, state in sorted(zip(tasks, states), key=lambda x: x[0]["created"]):
        lines.append(f"{ICONS[state]} {t['who']} — {t['title']}")
        if state == "running" and t["step"]:
            lines.append(f"      ↳ {t['step']}")
        elif state == "blocked":
            lines.append("      ↳ savol bor — Marketolog sizga yozadi")
    return head + "\n\n" + "\n".join(lines)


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
        session = [t for t in chat["tasks"] if t["created"] >= st["since"] or t["status"] in ACTIVE]
        running = any(t["status"] in ACTIVE for t in session)
        # The stopwatch counts the team's work, not the time the job waited for the user: once the job resumes
        # after a question (a task unblocked, a new task while all waited) it starts again from 0 (the user,
        # 2026-12-22: "hali 1 daqiqa bo'lmaganda 15 daqiqa qilib qo'ydi — eskisini qo'shib").
        working = any(t["status"] in WORKING for t in session)
        if running and not working:
            st.setdefault("paused", now)
        elif running and st.get("paused"):
            st["clock"], st["paused"] = now - 2, None
        clock = st.get("clock", st["since"])
        if running and any(t["status"] in WORKING for t in session) and now - st["typing"] >= TYPING_EVERY:
            _api("sendChatAction", chat_id=chat["chat_id"], action="typing", message_thread_id=chat["thread_id"])
            st["typing"] = now
        if str(chat["chat_id"]) == team_room.group_id():
            continue                                  # the agents speak there themselves (team_room)
        if not st["message_id"] and (not running or now - st["since"] < FIRST_DELAY):
            if not running:
                state.pop(key, None)                  # over before the card was due — nothing to show
            continue
        end = now if running else (st.get("paused") or now)    # done straight from waiting: the work ended then
        text = _render(session, clock, end, running)
        if running and st["message_id"] and _buried(chat["chat_id"], st, now):
            sent = _api("sendMessage", chat_id=chat["chat_id"], text=text, disable_notification="true",
                        message_thread_id=chat["thread_id"])
            new_id = (sent.get("result") or {}).get("message_id")
            if new_id:
                _api("deleteMessage", chat_id=chat["chat_id"], message_id=st["message_id"])
                st.update(message_id=new_id, sent=now, text=text, edited=now)
            continue
        if text != st["text"] and (now - st["edited"] >= EDIT_EVERY or not running):
            if st["message_id"]:
                _api("editMessageText", chat_id=chat["chat_id"], message_id=st["message_id"], text=text)
            else:
                sent = _api("sendMessage", chat_id=chat["chat_id"], text=text, disable_notification="true",
                            message_thread_id=chat["thread_id"])
                st["message_id"] = (sent.get("result") or {}).get("message_id")
                st["sent"] = now
            st["text"], st["edited"] = text, now
        if not running and not st["text"].startswith(("⏳", "❓")):
            state.pop(key, None)                      # closed — the next job starts a new message
    for key in [k for k in state if k not in chats]:
        state.pop(key, None)


def _loop() -> None:
    state, room = _load_state(), team_room.load_state()
    while True:
        try:
            watch_sends()
        except Exception as exc:
            logger.debug("live status: adapter not wrapped yet: %s", exc)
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
