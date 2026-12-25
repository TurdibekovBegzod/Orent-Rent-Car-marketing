"""The Telegram bot's agent: it answers only people given access on Bot users (telegram.allowed), through OpenRouter
(openrouter.py), with the instructions written on Marketing → Connections and the last messages of that conversation.
Everyone else who writes is never answered. Every message both ways is kept (BotMessage: its words sealed; the model,
tokens, cost and time plain), to see later how the agent answers and to count it.

The answer is written in the background (the webhook answers Telegram at once); one conversation is answered one
message at a time, and several messages sent quickly get one answer.
"""

from __future__ import annotations

import logging
import threading
from concurrent.futures import ThreadPoolExecutor
from decimal import Decimal
from typing import Any, Callable, Dict, List

from django.db import close_old_connections, transaction
from django.utils import timezone

from . import openrouter, telegram
from .models import BotMessage, BotUser

HISTORY = 20                             # the conversation's last messages the model is given
TG_LIMIT = 4000                          # one Telegram message is 4096 characters at most

logger = logging.getLogger(__name__)
_pool = ThreadPoolExecutor(max_workers=2, thread_name_prefix="tg-agent")
_locks: Dict[int, threading.Lock] = {}
_locks_lock = threading.Lock()

NOTICES = {
    "not_text": {"uz": "Hozircha faqat matnli xabarlarga javob bera olaman.",
                 "ru": "Пока я отвечаю только на текстовые сообщения.",
                 "en": "For now I can only answer text messages."},
    "failed": {"uz": "Kechirasiz, hozir javob bera olmadim. Birozdan keyin qayta yozing.",
               "ru": "Извините, сейчас не получилось ответить. Напишите чуть позже.",
               "en": "Sorry, I could not answer just now. Please write again in a while."},
}


def _run(fn: Callable[..., Any], *args: Any) -> None:
    close_old_connections()
    try:
        fn(*args)
    except Exception:  # noqa: BLE001 — a background answer's failure is logged, the webhook already answered
        logger.exception("Telegram agenti javob bera olmadi")
    finally:
        close_old_connections()


def submit(fn: Callable[..., Any], *args: Any) -> None:
    """Run `fn` in the background (the tests run it at once)."""
    _pool.submit(_run, fn, *args)


def _lock(telegram_id: int) -> threading.Lock:
    with _locks_lock:
        return _locks.setdefault(telegram_id, threading.Lock())


def _lang(user: BotUser) -> str:
    code = str((user.data or {}).get("language") or "")[:2]
    return code if code in ("ru", "en") else "uz"


def _parts(text: str) -> List[str]:
    """A long answer in pieces Telegram takes, cut at a paragraph or a line where it can."""
    out = []
    while len(text) > TG_LIMIT:
        cut = text.rfind("\n\n", 0, TG_LIMIT)
        cut = cut if cut > TG_LIMIT // 2 else text.rfind("\n", 0, TG_LIMIT)
        cut = cut if cut > TG_LIMIT // 2 else TG_LIMIT
        out.append(text[:cut].rstrip())
        text = text[cut:].lstrip()
    return out + [text] if text else out


def _send(token: str, chat_id: int, text: str) -> tuple:
    """The text sent to the person; (whether it went, the first piece's Telegram message id, Telegram's refusal)."""
    first, error = None, ""
    for piece in _parts(text):
        try:
            got = telegram._call(token, "sendMessage", {"chat_id": chat_id, "text": piece})
        except telegram.TelegramError as exc:
            error = str(exc)[:300]
            break
        if first is None:
            first = got.get("message_id")
    return not error, first, error


def _keep(user: BotUser, text: str, *, kind: str = "text", ok: bool = True, error: str = "",
          message_id: Any = None, got: Dict[str, Any] = None) -> BotMessage:
    got = got or {}
    msg = BotMessage(user=user, direction=BotMessage.OUT, at=timezone.now(), kind=kind, ok=ok,
                     telegram_message_id=message_id if isinstance(message_id, int) else None,
                     model=str(got.get("model") or ""), prompt_tokens=got.get("prompt_tokens"),
                     completion_tokens=got.get("completion_tokens"),
                     cost=Decimal(str(got["cost"])) if got.get("cost") is not None else None,
                     seconds=got.get("seconds"))
    msg.data = {"text": text, **({"error": error} if error else {})}
    msg.save()
    return msg


def _context(user: BotUser) -> List[Dict[str, str]]:
    """The model's messages: the instructions (with who is writing), then the conversation's last turns."""
    info = user.data or {}
    who = str(info.get("name") or "") or " ".join(
        x for x in (str(info.get("first_name") or ""), str(info.get("last_name") or "")) if x)
    role = str(info.get("role") or "")
    system = openrouter.instructions() + (
        "\n\nJavobni Telegram'da o'qishadi: Markdown belgilarisiz (**, #, `) oddiy matn yozing."
        + (f"\nSiz bilan {who}" + (f" ({role})" if role else "") + " yozishmoqda." if who else ""))
    turns = list(user.conversation.filter(kind="text", ok=True).order_by("-pk")[:HISTORY])   # in the order kept
    out = [{"role": "system", "content": system}]
    for m in reversed(turns):
        text = str((m.data or {}).get("text") or "").strip()
        if text:
            out.append({"role": "user" if m.direction == BotMessage.IN else "assistant", "content": text})
    return out


def _claim(telegram_id: int):
    """The person and their last message, claimed for this answer (in the database, so that no other worker answers it
    too) — or None: no access, nothing new, or it is being answered already."""
    with transaction.atomic():
        user = BotUser.objects.select_for_update().filter(telegram_id=telegram_id).first()
        if user is None or user.status != BotUser.MEMBER:
            return None                                              # no access: never answered
        last = user.conversation.filter(direction=BotMessage.IN).order_by("-pk").first()
        if last is None or (user.answering or 0) >= last.pk:
            return None
        BotUser.objects.filter(pk=user.pk).update(answering=last.pk)
        return user, last


def reply(telegram_id: int) -> None:
    """Answer the person's last message, if they have access and it is not answered yet."""
    with _lock(telegram_id):
        claimed = _claim(telegram_id)
        if claimed is None:
            return
        user, last = claimed
        token = telegram.token()
        if not token:
            return
        lang = _lang(user)
        if last.kind != "text":
            notice = NOTICES["not_text"][lang]
            ok, mid, error = _send(token, telegram_id, notice)
            _keep(user, notice, kind="notice", ok=ok, error=error, message_id=mid)
            return
        try:
            telegram._call(token, "sendChatAction", {"chat_id": telegram_id, "action": "typing"})
        except telegram.TelegramError:
            pass
        try:
            got = openrouter.answer(_context(user))
        except openrouter.OpenRouterError as exc:
            notice = NOTICES["failed"][lang]
            ok, mid, error = _send(token, telegram_id, notice)
            _keep(user, notice, kind="failed", ok=ok, error=f"OpenRouter: {exc}" + (f"; Telegram: {error}" if error else ""),
                  message_id=mid)
            return
        ok, mid, error = _send(token, telegram_id, got["text"])
        _keep(user, got["text"], ok=ok, error=error, message_id=mid, got=got)
