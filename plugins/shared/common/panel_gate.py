"""Who may talk to the team's Telegram bots is decided in the client's panel (its "Bot users" page), not in data/.env:
nothing is restarted when someone is given access there or loses it.

With PANEL_URL and PANEL_KEY in data/.env, every Telegram message is first shown to the panel
(POST {PANEL_URL}/api/hermes/message, `Authorization: Bearer PANEL_KEY`): it keeps the message with its sender (a new
sender waits on Bot users) and says whether that person has access right now.

  allowed      → the sender is put into Hermes' own approved list (the pairing store), so Hermes' authorization passes;
  not allowed  → the sender is taken out of it and the message is dropped: no answer, no pairing code;
  panel silent → someone approved earlier still passes, anyone else is dropped (never open to everyone).

Hermes' own authorization still runs after this hook, so with the plugin off only the people approved earlier pass.
What the agent answers in a private chat is handed to the panel too (POST …/api/hermes/answer: the words, the model,
its tokens and how long the turn took), where the conversation is shown.

Without PANEL_URL or PANEL_KEY nothing here is on, and TELEGRAM_ALLOWED_USERS decides as before.

  pre_gateway_dispatch → the verdict, once per message (`behind` lets the other hooks of this kind skip a refused one)
  pre_llm_call / post_api_request / post_llm_call → one turn's sender, tokens and time, then the answer to the panel
Each profile's plugin handles its own bot."""

import asyncio
import json
import logging
import os
import threading
import time
import urllib.error
import urllib.request
from pathlib import Path

from .env import team_env

logger = logging.getLogger(__name__)

TIMEOUT = 6
KEEP_VERDICT = 30                 # seconds one message's verdict is remembered (several hooks ask about it)
MAX_TEXT = 20000
KINDS = {"command": "text"}       # Hermes' message type → the panel's kind (the rest are the same word)

_verdicts: dict = {}              # (chat_id, message_id) → (when, True / False / None)
_ask_lock = None                  # asyncio.Lock, made on the gateway's loop
_turns: dict = {}                 # session_id → {"t", "sender", "prompt", "completion", "cost"}
_turns_lock = threading.Lock()


def _panel():
    url, key = team_env("PANEL_URL").strip().rstrip("/"), team_env("PANEL_KEY").strip()
    return (url, key) if url.startswith("http") and key else None


def _profile() -> str:
    """This plugin's profile (…/profiles/<profile>/plugins/… → that profile; else Marketolog, the default)."""
    parts = Path(__file__).resolve().parts
    return parts[parts.index("profiles") + 1] if "profiles" in parts else "marketolog"


def _mine(source) -> bool:
    """Whether the message came to this profile's bot (the gateway runs every profile's bot in one process)."""
    theirs = str(getattr(source, "profile", None) or "default")
    return ("marketolog" if theirs == "default" else theirs) == _profile()


def _post(path: str, body: dict):
    """One call to the panel; its JSON answer, or None when it did not answer as expected."""
    panel = _panel()
    if panel is None:
        return None
    req = urllib.request.Request(f"{panel[0]}/api/hermes/{path}", data=json.dumps(body).encode(), method="POST",
                                 headers={"Content-Type": "application/json", "Authorization": f"Bearer {panel[1]}"})
    try:
        with urllib.request.urlopen(req, timeout=TIMEOUT) as r:
            got = json.loads(r.read() or b"{}")
    except (urllib.error.URLError, TimeoutError, OSError, ValueError) as exc:
        logger.warning("panel_gate: the panel did not answer %s (%s)", path, type(exc).__name__)
        return None
    return got if isinstance(got, dict) and got.get("ok") else None


def _said(event, source) -> dict:
    """What the panel is told of a message: who wrote, where, and its words."""
    raw = getattr(event, "raw_message", None)
    sender = getattr(raw, "from_user", None)
    when = getattr(raw, "date", None)
    kind = str(getattr(getattr(event, "message_type", None), "value", "") or "text")

    def mid(value):
        try:
            return int(str(value))
        except (TypeError, ValueError):
            return None

    return {"telegram_id": mid(source.user_id), "chat_type": str(getattr(source, "chat_type", "") or "dm"),
            "message_id": mid(getattr(event, "message_id", None)),
            "date": int(when.timestamp()) if hasattr(when, "timestamp") else None,
            "kind": KINDS.get(kind, kind), "text": str(getattr(event, "text", "") or "")[:MAX_TEXT],
            "username": str(getattr(sender, "username", "") or ""),
            "first_name": str(getattr(sender, "first_name", "") or ""),
            "last_name": str(getattr(sender, "last_name", "") or ""),
            "language": str(getattr(sender, "language_code", "") or ""), "bot": _profile()}


def _apply(gateway, source, allowed):
    """Hermes' approved list made to follow the panel's word. The verdict: True, False, or — the panel silent —
    None for someone approved earlier (Hermes lets them through) and False for anyone else."""
    store = gateway._pairing_store_for(source)
    uid = str(source.user_id)
    approved = bool(store is not None and store.is_approved("telegram", uid))
    if allowed is None:
        return None if approved else False
    if store is not None:
        if allowed and not approved:
            with store._lock:
                store._approve_user("telegram", uid, str(getattr(source, "user_name", "") or ""))
            logger.info("panel_gate: %s has access in the panel — approved", uid)
        elif not allowed and approved:
            store.revoke("telegram", uid)
            logger.info("panel_gate: %s has no access in the panel any more — revoked", uid)
    return bool(allowed)


async def verdict(event, gateway):
    """True: the panel gives this sender access; False: it does not (drop the message); None: not for this gate
    (it is off, not a person's Telegram message, another profile's bot) — Hermes decides alone."""
    global _ask_lock
    source = getattr(event, "source", None)
    if _panel() is None or source is None or gateway is None or not _mine(source):
        return None
    if str(getattr(getattr(source, "platform", None), "value", "")) != "telegram" or not source.user_id \
            or getattr(source, "is_bot", False):
        return None
    key = (str(source.chat_id), str(getattr(event, "message_id", None) or id(event)))
    if _ask_lock is None:
        _ask_lock = asyncio.Lock()
    async with _ask_lock:
        now = time.time()
        for old in [k for k, (t, _) in _verdicts.items() if now - t > KEEP_VERDICT]:
            _verdicts.pop(old, None)
        if key in _verdicts:
            return _verdicts[key][1]
        got = await asyncio.to_thread(_post, "message", _said(event, source))
        out = _apply(gateway, source, None if got is None else bool(got.get("allowed")))
        _verdicts[key] = (now, out)
        return out


def seen(event) -> None:
    """The message waited for others (video_shelf) and its words were changed: keep the verdict already given, so
    that the panel is not told of it a second time."""
    key = (str(event.source.chat_id), str(getattr(event, "message_id", None) or id(event)))
    _verdicts[key] = (time.time(), _verdicts.get(key, (0, True))[1])


async def pre_gateway_dispatch(event=None, gateway=None, **kwargs):
    try:
        if await verdict(event, gateway) is False:
            return {"action": "skip", "reason": "no access in the panel"}
    except Exception as exc:          # Hermes' own authorization still stands behind this hook
        logger.warning("panel_gate: %s", exc)
    return None


def behind(hook):
    """Another pre_gateway_dispatch hook, run only for a message the panel did not refuse (so that nobody without
    access gets a greeting or a notice)."""
    async def guarded(event=None, gateway=None, **kwargs):
        try:
            if await verdict(event, gateway) is False:
                return None
        except Exception as exc:
            logger.warning("panel_gate: %s", exc)
        return await hook(event=event, gateway=gateway, **kwargs)
    return guarded


# ------------------------------------------------------------------------------------ the answer, to the panel


def _session(name: str) -> str:
    try:
        from gateway.session_context import get_session_env
        return str(get_session_env(name) or "")
    except Exception:
        return ""


def _chat_turn(platform) -> bool:
    return str(platform or "").lower() == "telegram" and not os.environ.get("HERMES_KANBAN_TASK") and _panel() is not None


def pre_llm_call(session_id: str = "", platform: str = "", sender_id: str = "", **kwargs):
    if session_id and _chat_turn(platform):
        with _turns_lock:
            for old in [s for s, v in _turns.items() if time.time() - v["t"] > 6 * 3600]:
                _turns.pop(old, None)
            _turns[session_id] = {"t": time.time(), "sender": str(sender_id or ""), "prompt": 0, "completion": 0,
                                  "cost": None}
    return None


def post_api_request(session_id: str = "", platform: str = "", usage=None, **kwargs):
    if not session_id or not isinstance(usage, dict):
        return None
    with _turns_lock:
        turn = _turns.get(session_id)
        if turn is None:
            return None
        for name, keys in (("prompt", ("prompt_tokens", "input_tokens")), ("completion", ("completion_tokens", "output_tokens"))):
            value = next((usage[k] for k in keys if isinstance(usage.get(k), (int, float))), 0)
            turn[name] += int(value)
        cost = usage.get("cost")
        if isinstance(cost, (int, float)) and not isinstance(cost, bool):
            turn["cost"] = (turn["cost"] or 0) + float(cost)
    return None


def post_llm_call(session_id: str = "", platform: str = "", assistant_response=None, model: str = "", **kwargs):
    try:
        if not session_id or not _chat_turn(platform):
            return None
        with _turns_lock:
            turn = _turns.pop(session_id, None) or {}
        chat_type = _session("HERMES_SESSION_CHAT_TYPE") or "dm"
        sender = turn.get("sender") or _session("HERMES_SESSION_USER_ID")
        text = assistant_response if isinstance(assistant_response, str) else ""
        if chat_type != "dm" or not str(sender).lstrip("-").isdigit() or not text.strip():
            return None
        body = {"telegram_id": int(sender), "text": text[:MAX_TEXT], "model": str(model or ""), "bot": _profile(),
                "prompt_tokens": turn.get("prompt") or None, "completion_tokens": turn.get("completion") or None,
                "cost": turn.get("cost"), "seconds": round(time.time() - turn["t"], 1) if turn.get("t") else None}
        threading.Thread(target=_post, args=("answer", body), name="panel-gate-answer", daemon=True).start()
    except Exception as exc:
        logger.warning("panel_gate answer: %s", exc)
    return None
