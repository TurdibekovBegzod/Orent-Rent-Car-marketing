"""A ChatGPT-like conversation limit for every Telegram bot of the team: the conversation's context is counted (the
prompt tokens of its latest model request — system prompt, tools and the whole history), and when it reaches
CHAT_CONTEXT_LIMIT (data/.env, default 128000 tokens) the bot stops answering in that chat and asks for a new
conversation (/new) instead — the model is not called. At 80% it warns once.

Hermes never rotates a Telegram conversation by itself and keeps its system prompt frozen from the first message,
so without this a chat grows (and costs more every message) forever and never sees a changed SOUL. So also: a chat
whose session started before the agent's SOUL.md last changed is renewed on its next message, exactly like /new
(Hermes' own reset), silently (the user's choice, 2026-11-05) — unless a Kanban job of that chat is still running.
A job blocked for over a day no longer counts (2026-12-21: one blocked for 68 h kept a chat on its old SOUL).

  post_api_request     → remembers prompt_tokens per session (chat platforms only; Kanban workers are skipped)
  pre_gateway_dispatch → for the chat's current session: over the limit → the notice + skip; 80% → one warning.
Commands ("/new", "/start"...) always pass, and Hermes' internal events (Kanban results) never reach this hook, so a
running job still delivers its answer. Any error lets the message through. Each profile's plugin handles its own bot."""

import dataclasses
import json
import logging
import os
import sqlite3
import threading
import time
from datetime import datetime
from pathlib import Path

from .env import team_env

logger = logging.getLogger(__name__)

# one file per profile plugin (…/plugins/<plugin>/common/context_limit.py): the five plugins run in one gateway process
STATE_FILE = Path(os.environ.get("CONTEXT_LIMIT_STATE_DIR", "/opt/data/cache")) / \
    f"context_usage_{Path(__file__).resolve().parents[1].name}.json"
DEFAULT_LIMIT = 128000
WARN_AT = 0.8
CHAT_PLATFORMS = {"telegram", "whatsapp", "discord", "slack", "signal"}
KEEP = 30 * 86400
NOTICE_EVERY = 30                 # seconds between two limit notices in one chat
KANBAN_DB = Path(os.environ.get("HERMES_KANBAN_DB") or "/opt/data/kanban.db")
ACTIVE = ("triage", "todo", "ready", "running", "review")
BLOCKED_FRESH = 86400             # a job blocked longer than this has stopped waiting: the chat may be renewed

_lock = threading.Lock()
_usage: dict = {}                 # session_id → {"tokens", "t", "warned"}
_loaded = False
_noticed: dict = {}               # session_id → when the limit notice was last sent


def limit() -> int:
    try:
        return max(8000, int(team_env("CHAT_CONTEXT_LIMIT") or DEFAULT_LIMIT))
    except ValueError:
        return DEFAULT_LIMIT


def _load() -> None:
    global _loaded
    if _loaded:
        return
    _loaded = True
    try:
        _usage.update(json.loads(STATE_FILE.read_text(encoding="utf-8")))
    except (OSError, ValueError):
        pass


def _save() -> None:
    now = time.time()
    for sid in [s for s, v in _usage.items() if now - v.get("t", 0) > KEEP]:
        _usage.pop(sid, None)
    try:
        STATE_FILE.parent.mkdir(parents=True, exist_ok=True)
        tmp = STATE_FILE.with_name(f"{STATE_FILE.name}.{os.getpid()}.tmp")
        tmp.write_text(json.dumps(_usage), encoding="utf-8")
        os.replace(tmp, STATE_FILE)
    except OSError:
        pass


def post_api_request(session_id: str = "", platform: str = "", usage=None, **kwargs):
    if not session_id or str(platform).lower() not in CHAT_PLATFORMS or os.environ.get("HERMES_KANBAN_TASK"):
        return None
    tokens = (usage or {}).get("prompt_tokens") or (usage or {}).get("input_tokens")
    if not tokens:
        return None
    with _lock:
        _load()
        entry = _usage.setdefault(session_id, {})
        entry.update(tokens=int(tokens), t=time.time())
        _save()
    return None


def _session_id(event, gateway, session_store):
    source = getattr(event, "source", None)
    key = gateway._session_key_for_source(source)
    return session_store.peek_session_id(key)


async def _reply(gateway, event, text: str) -> None:
    source = getattr(event, "source", None)
    adapter = gateway._delivery_adapter_for(source)
    if adapter is not None:
        await adapter.send(source.chat_id, text)


def _soul_mtime() -> float:
    """This profile's live SOUL.md (…/profiles/<profile>/plugins/… → that profile; else the main data/SOUL.md)."""
    parts = Path(__file__).resolve().parts
    soul = (Path("/opt/data/profiles") / parts[parts.index("profiles") + 1] / "SOUL.md") if "profiles" in parts \
        else Path("/opt/data/SOUL.md")
    return soul.stat().st_mtime


def _job_running(chat_id) -> bool:
    if not KANBAN_DB.is_file():
        return False
    con = sqlite3.connect(f"file:{KANBAN_DB}?mode=ro", uri=True, timeout=3)
    try:
        marks = ",".join("?" * len(ACTIVE))
        return bool(con.execute(
            f"SELECT 1 FROM kanban_notify_subs s JOIN tasks t ON t.id = s.task_id WHERE s.chat_id = ? "
            f"AND (t.status IN ({marks}) OR (t.status = 'blocked' AND COALESCE((SELECT MAX(e.created_at) "
            f"FROM task_events e WHERE e.task_id = t.id AND e.kind = 'blocked'), t.created_at) > ?)) LIMIT 1",
            (str(chat_id), *ACTIVE, time.time() - BLOCKED_FRESH)).fetchone())
    finally:
        con.close()


async def _renew_if_stale(event, gateway, session_store) -> bool:
    """/new for a session older than the SOUL it should follow; True when it was renewed."""
    source = getattr(event, "source", None)
    entry = session_store.lookup_by_session_key(gateway._session_key_for_source(source))
    created = getattr(entry, "created_at", None)
    if not entry or not isinstance(created, datetime):
        return False
    if created >= datetime.fromtimestamp(_soul_mtime(), tz=created.tzinfo) or _job_running(source.chat_id):
        return False
    await gateway._handle_reset_command(dataclasses.replace(event, text="/new"))
    return True                      # silently: the user asked not to see a notice on every SOUL change


async def pre_gateway_dispatch(event=None, gateway=None, session_store=None, **kwargs):
    try:
        text = (getattr(event, "text", None) or "").strip()
        if text.startswith("/") or gateway is None or session_store is None:
            return None
        try:
            if await _renew_if_stale(event, gateway, session_store):
                return None                  # the message goes on into the fresh session
        except Exception as exc:             # renewal is best-effort; the limit below still applies
            logger.debug("context_limit renew: %s", exc)
        sid = _session_id(event, gateway, session_store)
        if not sid:
            return None
        with _lock:
            _load()
            entry = dict(_usage.get(sid) or {})
        used, cap = entry.get("tokens") or 0, limit()
        if used >= cap:
            if time.time() - _noticed.get(sid, 0) >= NOTICE_EVERY:
                _noticed[sid] = time.time()
                await _reply(gateway, event,
                             f"🔄 Suhbat xotirasi to'ldi: {used // 1000} ming token (limit {cap // 1000} ming). "
                             "Davom etish uchun yangi suhbat boshlang — /new yuboring. Brif, rejalar va tayyor "
                             "matnlar bazada saqlangan, yangi suhbatda ham jamoa ularni biladi.")
            return {"action": "skip", "reason": f"context limit {used}/{cap}"}
        if used >= cap * WARN_AT and not entry.get("warned"):
            with _lock:
                _usage.setdefault(sid, {})["warned"] = True
                _save()
            await _reply(gateway, event,
                         f"⚠️ Suhbat xotirasi {used * 100 // cap}% to'ldi ({used // 1000}/{cap // 1000} ming token). "
                         "Tez orada yangi suhbat (/new) kerak bo'ladi.")
    except Exception as exc:                 # never block a message because of this guard
        logger.debug("context_limit: %s", exc)
    return None
