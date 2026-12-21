"""Kanban "done" notices in the user's private Telegram chat: no raw text, the step's files after Marketolog's answer.

Hermes sends a notice for every finished step — "✔ @analitik tayyor — <title>" plus the first lines of the worker's
raw result, cut mid-word — then uploads the step's files, and Marketolog's merged answer comes last. The user,
2026-12-21, looking at the chat: six messages for one request, the file before the answer. The live status card
(live_status.py) already shows every step as done, so in a private chat:
  - the text notice is not sent (the wake that brings Marketolog its turn is untouched);
  - the step's files wait until Marketolog's next message to that chat has gone out — its merged answer — and follow
    it AFTER_SEND seconds later; a file still waiting after HOLD_MAX seconds goes out on its own.
Groups (negative chat ids) and other platforms keep Hermes' own notice. Never raises into Hermes: anything unexpected
falls back to the original notice."""

import asyncio
import logging

logger = logging.getLogger(__name__)

HOLD_MAX = 300.0
AFTER_SEND = 2.0

_held: dict = {}          # (bot, chat_id) -> [(runner, adapter, chat_id, metadata, payload, task)]
_timers: dict = {}        # (bot, chat_id) -> asyncio TimerHandle
_patched = False


def _key(adapter, chat_id) -> tuple:
    bot = getattr(adapter, "_bot", None)
    return (getattr(bot, "token", None) or id(adapter), str(chat_id))


def _private(chat_id) -> bool:
    try:
        return int(str(chat_id)) > 0
    except ValueError:
        return False


async def _flush(key) -> None:
    _timers.pop(key, None)
    for runner, adapter, chat_id, metadata, payload, task in _held.pop(key, []):
        try:
            await runner._deliver_kanban_artifacts(adapter=adapter, chat_id=chat_id, metadata=metadata,
                                                   event_payload=payload, task=task)
        except Exception as exc:
            logger.warning("quiet_done: files of %s not sent: %s", getattr(task, "id", "?"), exc)


def _schedule(key, delay: float) -> None:
    old = _timers.pop(key, None)
    if old is not None:
        old.cancel()
    loop = asyncio.get_running_loop()
    _timers[key] = loop.call_later(delay, lambda: asyncio.ensure_future(_flush(key)))


def _patch_send(cls) -> None:
    """After a message to a chat with held files has gone out, send the files (debounced: a long answer may come in
    several messages)."""
    original = cls.send
    if getattr(original, "quiet_done", False):
        return

    async def send(self, chat_id, content, reply_to=None, metadata=None, _original=original):
        result = await _original(self, chat_id, content, reply_to, metadata)
        try:
            key = _key(self, chat_id)
            if _held.get(key) and (content or "").strip() and getattr(result, "success", True) is not False:
                _schedule(key, AFTER_SEND)
        except Exception as exc:
            logger.debug("quiet_done: send hook: %s", exc)
        return result

    send.quiet_done = True
    send.__wrapped__ = original
    cls.send = send


def apply() -> None:
    """Wrap Hermes' Kanban notifier once (gateway process only; elsewhere the import fails quietly)."""
    global _patched
    if _patched:
        return
    try:
        from gateway import kanban_watchers_notifier as notifier
        cls = notifier._KanbanNotification
        original = cls._send_event
    except Exception as exc:
        logger.info("quiet_done: Kanban notifier not found (%s) — Hermes' notices left as they are", exc)
        return
    _patched = True
    if getattr(original, "quiet_done", False):
        return

    async def _send_event(self, ev, msg, _original=original):
        try:
            quiet = (getattr(ev, "kind", "") == "completed" and self.platform_str == "telegram"
                     and _private(self.sub["chat_id"]))
        except Exception:
            quiet = False
        if not quiet:
            return await _original(self, ev, msg)
        try:
            sub = self.sub
            delivery = sub.get("delivery_metadata")
            metadata = dict(delivery) if isinstance(delivery, dict) else {}
            if sub.get("thread_id") and not metadata.get("thread_id"):
                metadata["thread_id"] = sub["thread_id"]
            _patch_send(type(self.adapter))
            key = _key(self.adapter, sub["chat_id"])
            _held.setdefault(key, []).append(
                (self.runner, self.adapter, sub["chat_id"], metadata, getattr(ev, "payload", None), self.task))
            if key not in _timers:
                _schedule(key, HOLD_MAX)
            logger.info("quiet_done: %s done — notice skipped, files held for Marketolog's answer", self.task_id)
            return True
        except Exception as exc:
            logger.warning("quiet_done: falling back to Hermes' notice: %s", exc)
            return await _original(self, ev, msg)

    _send_event.quiet_done = True
    _send_event.__wrapped__ = original
    cls._send_event = _send_event
    logger.info("quiet_done: Kanban done notices patched (private Telegram chats)")
