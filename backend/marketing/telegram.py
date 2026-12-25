"""Marketing → Connections → Telegram bot, and Bot users: the firm's own Telegram bot — it talks with the project's owner
and the people given access here, not with customers.

The bot: its token from @BotFather and what Telegram says of it (name, @username, id, webhook), and the webhook's secret,
are kept only in the database, sealed (TelegramBot, vault.py): nothing of it is in .env, and neither the token nor the
secret ever comes back to the page. Saving asks Telegram (getMe) whether the token is a bot's before it is kept; "Check"
asks again, with getWebhookInfo. "Connect the webhook" (connect) is the one change made at Telegram: setWebhook to this
server's /api/telegram/webhook/, with a secret Telegram sends back in every call's header (receive refuses any other).

Bot users: whoever writes to the bot in a private chat is kept (BotUser: their Telegram id plain, their names, @username
and language sealed) and waits on the Bot users page until access is given there (grant). Only those with access are
answered, by the bot's agent (agent.py, through OpenRouter); the others are never answered. Every message both ways is
kept (BotMessage, its words sealed) and shown on Bot users, to see how the agent answers.

With HERMES_KEY set, Hermes runs the bot instead (hermes.py): it takes the messages itself — no webhook here, and
"Connect the webhook" is refused — and asks this server at every message whether the sender has access. Bot users
works the same; the answers kept are Hermes'.
"""

from __future__ import annotations

import hmac
import json
import logging
import re
import secrets
import urllib.error
import urllib.request
from datetime import datetime, timezone as dt_timezone
from typing import Any, Dict, List, Mapping, Optional
from urllib.parse import urlparse

from django.conf import settings
from django.db import transaction
from django.utils import timezone

from . import openrouter
from .brands import BrandError, _say
from .models import BotMessage, BotUser, TelegramBot

TOKEN = re.compile(r"\d{5,15}:[A-Za-z0-9_-]{30,64}")
API = "https://api.telegram.org"     # TELEGRAM_API_URL in .env: the local telegram-bot-api Hermes uses
TIMEOUT = 15
MAX_NAME = 100
MAX_LIST = 50

logger = logging.getLogger(__name__)


class TelegramError(Exception):
    """Telegram refused, or did not answer: its own words only, never the token."""

    def __init__(self, message: str, unreachable: bool = False):
        super().__init__(message)
        self.unreachable = unreachable


def api_base() -> str:
    """Where the bot's Bot API calls go: Telegram's cloud, or the local telegram-bot-api server Hermes serves the bot
    from (files up to 2 GB). A bot moved to the local server must never be called on the cloud again — that would log
    it back in there and take its messages away from Hermes."""
    return str(getattr(settings, "TELEGRAM_API_URL", "") or API).rstrip("/")


def _call(token: str, method: str, params: Optional[Mapping[str, Any]] = None) -> Dict[str, Any]:
    """One Bot API call: a read (getMe, getWebhookInfo) without params, or a change sent as JSON. Its `result`."""
    url = f"{api_base()}/bot{token}/{method}"
    if params is None:
        req = urllib.request.Request(url, method="GET")
    else:
        req = urllib.request.Request(url, data=json.dumps(params).encode(), method="POST",
                                     headers={"Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=TIMEOUT) as r:  # noqa: S310 — https Bot API only
            raw = r.read()
    except urllib.error.HTTPError as exc:
        raw = exc.read()
    except (urllib.error.URLError, TimeoutError, OSError) as exc:
        raise TelegramError(f"Telegram did not answer ({type(exc).__name__})", unreachable=True) from None
    try:
        body = json.loads(raw or b"{}")
    except ValueError:
        body = {}
    if not isinstance(body, dict) or not body.get("ok"):
        said = str((body or {}).get("description") or "no answer") if isinstance(body, dict) else "no answer"
        raise TelegramError(said.replace(token, "***"))
    result = body.get("result")
    return result if isinstance(result, dict) else {}


def hook_url() -> str:
    """Where Telegram is to send the bot's messages: this server's webhook."""
    public = str(getattr(settings, "PUBLIC_URL", "") or "").rstrip("/")
    return f"{public}/api/telegram/webhook/" if public else ""


def _read(token: str) -> Dict[str, Any]:
    """What Telegram says of the bot: who it is and where its updates go (only whether that is here, and the host:
    another program's address may hold its own secret)."""
    me = _call(token, "getMe")
    if not me.get("is_bot"):
        raise TelegramError("not a bot's token")
    hook = _call(token, "getWebhookInfo")
    url = str(hook.get("url") or "")
    return {
        "id": me.get("id"), "username": str(me.get("username") or ""), "name": str(me.get("first_name") or ""),
        "groups": bool(me.get("can_join_groups")), "reads_groups": bool(me.get("can_read_all_group_messages")),
        "webhook": {"set": bool(url), "host": urlparse(url).hostname or "", "ours": bool(url) and url == hook_url(),
                    "pending": int(hook.get("pending_update_count") or 0),
                    "last_error": str(hook.get("last_error_message") or "")},
    }


def _row() -> Optional[TelegramBot]:
    return TelegramBot.objects.order_by("pk").first()


def saved() -> Optional[Dict[str, Any]]:
    """The bot as kept, opened (with its token and secret): for the server's own use, never for the page. None: no bot,
    or it does not open (sealed under another FIELD_ENCRYPTION_KEY)."""
    row = _row()
    data = row.data if row and row.sealed else None
    return data if isinstance(data, dict) and data.get("token") else None


def token() -> str:
    """The bot's token, opened; "" when there is none."""
    return str((saved() or {}).get("token") or "")


def run_by_hermes() -> bool:
    """Whether Hermes runs the bot (hermes.py): it takes the bot's messages itself and asks this server who has
    access, so no webhook is set here and this server's own agent answers nobody."""
    return bool(getattr(settings, "HERMES_KEY", ""))


def page() -> Dict[str, Any]:
    """The bot as the page shows it: everything but the token and the webhook's secret."""
    row = _row()
    data = saved()
    if data is None:
        return {"set": False, "locked": bool(row and row.sealed), "bot": None, "hook_url": hook_url(),
                "hermes": run_by_hermes()}
    shown = {k: v for k, v in data.items() if k not in ("token", "secret")}
    return {"set": True, "locked": False, "bot": shown, "hook_url": hook_url(), "hermes": run_by_hermes()}


def _keep(data: Mapping[str, Any]) -> None:
    row = _row() or TelegramBot()
    row.data = dict(data)
    row.save()


def _refused(exc: TelegramError, lang: str) -> BrandError:
    if exc.unreachable:
        return BrandError(_say(lang, f"Telegram javob bermadi: {exc}. Birozdan keyin qayta urinib ko'ring.",
                               f"Telegram did not answer: {exc}. Try again in a while."), "tg.unreachable", 502)
    return BrandError(_say(lang, f"Telegram tokenni qabul qilmadi: {exc}. @BotFather bergan tokenni to'liq kiriting.",
                           f"Telegram refused the token: {exc}. Paste the whole token @BotFather gave."),
                      "tg.refused", 400)


def save(body: Mapping[str, Any], lang: str) -> Dict[str, Any]:
    """A bot's token as typed: kept, sealed, once Telegram says it is a bot's. The same bot keeps its webhook's secret;
    another bot gets a new one (the old bot's calls are then refused here)."""
    typed = str(body.get("token") or "").strip()
    if not TOKEN.fullmatch(typed):
        raise BrandError(_say(lang, "Token 123456789:AAH… ko'rinishida bo'ladi — @BotFather bergan tokenni to'liq "
                                    "kiriting.",
                              "A token looks like 123456789:AAH… — paste the whole token @BotFather gave."), "tg.token")
    try:
        info = _read(typed)
    except TelegramError as exc:
        raise _refused(exc, lang) from None
    before = saved() or {}
    secret = str(before.get("secret") or "") if before.get("id") == info.get("id") else ""
    _keep({"token": typed, **info, "secret": secret, "ok": True, "error": "",
           "checked_at": timezone.now().isoformat(timespec="seconds")})
    return page()


def _none(lang: str) -> BrandError:
    return BrandError(_say(lang, "Avval bot tokenini saqlang.", "Save the bot's token first."), "tg.none")


def check(lang: str) -> Dict[str, Any]:
    """Ask Telegram again about the saved bot; what it said (or its refusal) is kept with it."""
    data = saved()
    if data is None:
        raise _none(lang)
    now = timezone.now().isoformat(timespec="seconds")
    try:
        data.update(_read(data["token"]), ok=True, error="", checked_at=now)
    except TelegramError as exc:
        data.update(ok=False, error=str(exc)[:200], checked_at=now)
    _keep(data)
    return page()


def connect(lang: str) -> Dict[str, Any]:
    """The bot's messages sent here: setWebhook to this server, with the secret Telegram is to send back. A webhook
    another program had on the bot is replaced (that program gets no more messages)."""
    if run_by_hermes():
        raise BrandError(_say(lang, "Bu botni Hermes jamoasi ishlatadi: webhook ulansa, Hermes xabar olmay qoladi.",
                              "Hermes runs this bot: with a webhook here, Hermes would get no more messages."),
                         "tg.hermes", 409)
    data = saved()
    if data is None:
        raise _none(lang)
    url = hook_url()
    if not url.startswith("https://"):
        raise BrandError(_say(lang, "Serverning ochiq https manzili (PUBLIC_URL) sozlanmagan.",
                              "The server's public https address (PUBLIC_URL) is not set."), "tg.no_url")
    secret = str(data.get("secret") or "") or secrets.token_urlsafe(32)
    try:
        _call(data["token"], "setWebhook", {"url": url, "secret_token": secret, "allowed_updates": ["message"],
                                            "max_connections": 10})
        info = _read(data["token"])
    except TelegramError as exc:
        raise _refused(exc, lang) from None
    data.update(info, secret=secret, ok=True, error="", checked_at=timezone.now().isoformat(timespec="seconds"))
    _keep(data)
    return page()


def remove() -> None:
    """The bot forgotten here. A webhook that sends its messages here is taken off at Telegram first (they would only
    be refused now); who wrote to it stays, for when it is saved again."""
    data = saved()
    if data and (data.get("webhook") or {}).get("ours"):
        try:
            _call(data["token"], "deleteWebhook", {})
        except TelegramError as exc:
            logger.warning("Telegram webhook olib tashlanmadi: %s", exc)
    TelegramBot.objects.all().delete()


# ------------------------------------------------------------------------------------------- the bot's messages


KINDS = ("photo", "voice", "video", "video_note", "audio", "document", "sticker", "animation", "location", "contact")


def receive(secret: str, update: Mapping[str, Any]) -> bool:
    """One update Telegram sent to the webhook. False: not from Telegram (no bot, or not its secret) — refused. A private
    message is kept for its sender, who waits on Bot users if new; a member's is then answered by the agent, in the
    background (agent.reply)."""
    data = saved()
    kept = str((data or {}).get("secret") or "")
    if not kept or not hmac.compare_digest(kept.encode(), str(secret or "").encode()):
        return False
    msg = update.get("message")
    if not isinstance(msg, dict) or not isinstance(msg.get("chat"), dict) or msg["chat"].get("type") != "private":
        return True
    sender = msg.get("from")
    if not isinstance(sender, dict) or sender.get("is_bot") or not isinstance(sender.get("id"), int):
        return True
    when = msg.get("date")
    at = datetime.fromtimestamp(when, tz=dt_timezone.utc) if isinstance(when, int) else timezone.now()
    member = _seen(sender, at, msg)
    if member and not run_by_hermes():                               # Hermes answers its own bot
        from . import agent

        agent.submit(agent.reply, sender["id"])
    return True


def _seen(sender: Mapping[str, Any], at: datetime, msg: Mapping[str, Any]) -> bool:
    """The sender kept (new ones wait) and their message with them, once (Telegram may send an update again). True: a
    new message from someone with access."""
    mid = msg.get("message_id") if isinstance(msg.get("message_id"), int) else None
    text = msg.get("text")
    kind = "text" if isinstance(text, str) else next((k for k in KINDS if k in msg), "other")
    with transaction.atomic():
        row = BotUser.objects.select_for_update().filter(telegram_id=sender["id"]).first()
        if row is None:
            row = BotUser(telegram_id=sender["id"], status=BotUser.WAITING, first_seen=at, last_seen=at)
            info: Dict[str, Any] = {}
        else:
            info = row.data or {}
        info.update(username=str(sender.get("username") or ""), first_name=str(sender.get("first_name") or ""),
                    last_name=str(sender.get("last_name") or ""), language=str(sender.get("language_code") or ""))
        if mid is not None and row.pk and row.conversation.filter(direction=BotMessage.IN, telegram_message_id=mid).exists():
            return False
        row.data = info
        row.messages += 1
        row.last_seen = max(row.last_seen, at)
        row.save()
        kept = BotMessage(user=row, direction=BotMessage.IN, at=at, kind=kind, telegram_message_id=mid)
        kept.data = {"text": text if kind == "text" else str(msg.get("caption") or "")}
        kept.save()
        return row.status == BotUser.MEMBER


def allowed(telegram_id: int) -> bool:
    """Whether the bot's agent may answer this Telegram account: only someone given access on Bot users."""
    return BotUser.objects.filter(telegram_id=telegram_id, status=BotUser.MEMBER).exists()


# ----------------------------------------------------------------------------------------------------- Bot users


def _iso(at: Optional[datetime]) -> Optional[str]:
    return at.isoformat(timespec="seconds") if at else None


def _account(row: BotUser, info: Mapping[str, Any], bot: Mapping[str, Any]) -> Dict[str, Any]:
    tg_name = " ".join(x for x in (str(info.get("first_name") or ""), str(info.get("last_name") or "")) if x)
    return {"username": str(info.get("username") or "") or None, "tg_name": tg_name,
            "front": bot.get("username") or None, "front_label": str(bot.get("name") or ""), "messages": row.messages,
            "first_seen": _iso(row.first_seen), "last_seen": _iso(row.last_seen),
            "language": str(info.get("language") or "") or None}


def _ask(can_ask: Any) -> Dict[str, Any]:
    if can_ask == "*" or can_ask is None:
        return {"everyone": True, "unset": can_ask is None, "departments": [], "agents": [], "unknown": []}
    return {"everyone": False, "unset": False, "departments": [], "agents": [], "unknown": list(can_ask)}


def people_page(lang: str) -> Dict[str, Any]:
    """Bot users (GET /api/people): who waits, who has access and who is hidden. The page says when the bot's messages
    do not reach this server (no bot, or its webhook is not here)."""
    bot = page().get("bot") or {}
    rows = [(r, r.data or {}) for r in BotUser.objects.all()]
    names: Dict[str, int] = {}
    for r, info in rows:
        n = _account(r, info, bot)["tg_name"].casefold()
        if n:
            names[n] = names.get(n, 0) + 1
    waiting: List[Dict[str, Any]] = []
    hidden: List[Dict[str, Any]] = []
    members: List[Dict[str, Any]] = []
    for r, info in rows:
        acc = _account(r, info, bot)
        if r.status == BotUser.MEMBER:
            members.append({**acc, "key": str(r.telegram_id), "telegram_id": r.telegram_id,
                            "name": str(info.get("name") or acc["tg_name"] or r.telegram_id),
                            "role": str(info.get("role") or ""), "owner": False, "ask": _ask(info.get("can_ask", "*")),
                            "fronts": info.get("fronts"), "approver_for": list(info.get("approver_for") or []),
                            "auto_approve": list(info.get("auto_approve") or []), "roles": list(info.get("roles") or []),
                            "source": "people"})
        else:
            row = {**acc, "key": str(r.telegram_id), "telegram_id": r.telegram_id,
                   "same_name": names.get(acc["tg_name"].casefold(), 0) > 1,
                   "hidden_at": _iso(r.hidden_at), "hidden_by": r.hidden_by or None}
            (hidden if r.status == BotUser.HIDDEN else waiting).append(row)
    waiting.sort(key=lambda c: c["last_seen"] or "", reverse=True)
    hidden.sort(key=lambda c: c["hidden_at"] or "", reverse=True)
    members.sort(key=lambda m: m["name"].casefold())
    fronts = ([{"id": bot["username"], "label": bot.get("name") or f"@{bot['username']}", "type": "telegram"}]
              if bot.get("username") else [])
    if not bot.get("username"):
        notice = _say(lang, "Telegram bot ulanmagan: uni Marketing → Ulanishlar → Telegram bot'da ulang.",
                      "No Telegram bot is connected: connect it on Marketing → Connections → Telegram bot.")
    elif run_by_hermes():
        notice = ""                                    # Hermes takes the messages and answers: no webhook, no OpenRouter
    elif not (bot.get("webhook") or {}).get("ours"):
        notice = _say(lang, f"@{bot['username']} xabarlari hali bu serverga kelmaydi: Marketing → Ulanishlar → Telegram "
                            "bot'da «Webhookni ulash»ni bosing.",
                      f"@{bot['username']}'s messages do not reach this server yet: press «Connect the webhook» on "
                      "Marketing → Connections → Telegram bot.")
    elif not openrouter.saved():
        notice = _say(lang, "Agent ulanmagan: Marketing → Ulanishlar → OpenRouter'da kalit va modelni saqlang. Ungacha "
                            "ruxsat berilganlarga ham javob berilmaydi.",
                      "The agent is not connected: save the key and the model on Marketing → Connections → OpenRouter. "
                      "Until then, nobody is answered, even with access.")
    else:
        notice = ""
    out: Dict[str, Any] = {"waiting": waiting, "members": members, "hidden": hidden, "departments": [], "fronts": fronts,
                           "roles": [], "counts": {"waiting": len(waiting), "members": len(members), "hidden": len(hidden)},
                           "can_owner": False}
    if notice:
        out["notice"] = notice
    return out


def _person(body: Mapping[str, Any], lang: str, *states: str) -> BotUser:
    raw = body.get("telegram_id", body.get("key"))
    try:
        tid = int(str(raw))
    except (TypeError, ValueError):
        tid = 0
    row = BotUser.objects.filter(telegram_id=tid, status__in=states).first() if tid else None
    if row is None:
        raise BrandError(_say(lang, "Bu odam ro'yxatda yo'q yoki holati o'zgargan: sahifani yangilang.",
                              "This person is not on that list any more: reload the page."), "people.missing", 404)
    return row


def _strings(value: Any) -> List[str]:
    if not isinstance(value, list):
        return []
    return [str(x)[:60] for x in value if isinstance(x, (str, int))][:MAX_LIST]


def _access(body: Mapping[str, Any], info: Dict[str, Any], lang: str) -> None:
    role = " ".join(str(body.get("role") or "").split())
    if len(role) > MAX_NAME:
        raise BrandError(_say(lang, f"Lavozim {MAX_NAME} belgigacha.", f"The role is up to {MAX_NAME} characters."),
                         "people.role")
    can_ask = body.get("can_ask", "*")
    info.update(role=role, can_ask="*" if can_ask == "*" else _strings(can_ask),
                fronts=None if body.get("fronts") is None else _strings(body.get("fronts")),
                approver_for=_strings(body.get("approver_for")), auto_approve=_strings(body.get("auto_approve")))
    if "roles" in body:
        info["roles"] = _strings(body.get("roles"))


def _label(row: BotUser, info: Mapping[str, Any]) -> str:
    named = str(info.get("name") or "")
    if named:
        return named
    tg = " ".join(x for x in (str(info.get("first_name") or ""), str(info.get("last_name") or "")) if x)
    return tg or (f"@{info['username']}" if info.get("username") else str(row.telegram_id))


def _notify(row: BotUser, info: Mapping[str, Any]) -> bool:
    """The person told in the bot that they have access (the grant dialog's box): in their Telegram's language."""
    bot = saved()
    if not bot:
        return False
    lang = str(info.get("language") or "")
    text = {"ru": "Здравствуйте! Вам открыт доступ к этому боту.",
            "en": "Hello! You now have access to this bot."}.get(lang[:2], "Assalomu alaykum! Sizga bu botdan foydalanishga "
                                                                         "ruxsat berildi.")
    try:
        _call(bot["token"], "sendMessage", {"chat_id": row.telegram_id, "text": text})
        return True
    except TelegramError as exc:
        logger.warning("Ruxsat haqida xabar yuborilmadi (%s): %s", row.telegram_id, exc)
        return False


def people_action(action: str, body: Mapping[str, Any], by: str, lang: str) -> Dict[str, Any]:
    """A change on Bot users: grant (a waiting or hidden person gets access), change, auto, remove (access taken away:
    back to waiting), hide, show. The answer: the server's sentence and the page after it."""
    with transaction.atomic():
        if action == "grant":
            row = _person(body, lang, BotUser.WAITING, BotUser.HIDDEN)
            info = row.data or {}
            name = " ".join(str(body.get("name") or "").split())
            if not name or len(name) > MAX_NAME:
                raise BrandError(_say(lang, f"Ismni yozing ({MAX_NAME} belgigacha).",
                                      f"Write the name (up to {MAX_NAME} characters)."), "people.name")
            _access(body, info, lang)
            info["name"] = name
            row.data = info
            row.status, row.granted_at, row.granted_by = BotUser.MEMBER, timezone.now(), by[:150]
            row.hidden_at, row.hidden_by = None, ""
            row.save()
            said = _say(lang, f"{name}ga ruxsat berildi", f"{name} now has access")
        elif action in ("change", "auto"):
            row = _person(body, lang, BotUser.MEMBER)
            info = row.data or {}
            if action == "change":
                _access(body, info, lang)
            else:
                info["auto_approve"] = _strings(body.get("auto_approve"))
            row.data = info
            row.save()
            said = _say(lang, f"{_label(row, info)}: o'zgarishlar saqlandi", f"{_label(row, info)}: changes saved")
        elif action == "remove":
            row = _person(body, lang, BotUser.MEMBER)
            info = row.data or {}
            label = _label(row, info)
            for k in ("name", "role", "can_ask", "fronts", "approver_for", "auto_approve", "roles"):
                info.pop(k, None)
            row.data = info
            row.status, row.granted_at, row.granted_by = BotUser.WAITING, None, ""
            row.save()
            said = _say(lang, f"{label}dan ruxsat olindi: endi bot unga javob bermaydi",
                        f"{label} no longer has access: the bot will not answer them")
        elif action in ("hide", "show"):
            row = _person(body, lang, BotUser.WAITING if action == "hide" else BotUser.HIDDEN)
            info = row.data or {}
            if action == "hide":
                row.status, row.hidden_at, row.hidden_by = BotUser.HIDDEN, timezone.now(), by[:150]
                said = _say(lang, f"{_label(row, info)} yashirildi", f"{_label(row, info)} is hidden")
            else:
                row.status, row.hidden_at, row.hidden_by = BotUser.WAITING, None, ""
                said = _say(lang, f"{_label(row, info)} kutayotganlar ro'yxatiga qaytdi",
                            f"{_label(row, info)} is back on the waiting list")
            row.save()
        else:
            raise BrandError(_say(lang, "Bu serverda hali yo'q.", "Not on this server yet."), "not_here", 409)
    if action == "grant" and body.get("notify"):
        said += _say(lang, " va botda xabar qilindi", " and told in the bot") if _notify(row, row.data or {}) else \
            _say(lang, ", lekin botda xabar yuborilmadi", ", but the bot could not tell them")
    return {"message": said + ".", "page": people_page(lang)}


def conversation(body: Mapping[str, Any], lang: str) -> Dict[str, Any]:
    """One person's conversation with the bot, the last 300 messages, oldest first: what they wrote and what the agent
    answered, with each answer's model, tokens, cost and time."""
    row = _person(body, lang, BotUser.WAITING, BotUser.MEMBER, BotUser.HIDDEN)
    info = row.data or {}
    msgs = list(row.conversation.order_by("-pk")[:301])              # in the order kept (Telegram's clock may differ)
    more = len(msgs) > 300
    out = []
    for m in reversed(msgs[:300]):
        sealed = m.data or {}
        out.append({"id": m.pk, "direction": m.direction, "at": _iso(m.at), "kind": m.kind, "ok": m.ok,
                    "text": str(sealed.get("text") or ""), "error": str(sealed.get("error") or ""), "model": m.model,
                    "prompt_tokens": m.prompt_tokens, "completion_tokens": m.completion_tokens,
                    "cost": float(m.cost) if m.cost is not None else None, "seconds": m.seconds})
    return {"telegram_id": row.telegram_id, "name": _label(row, info), "status": row.status, "more": more,
            "messages": out}
