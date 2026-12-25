"""The firm's own Telegram account (channel "tga") in Marketing → Messages: what its bridge — Hermes' support bridge on
/srv/marketolog (support/bridge.py, Telethon) — hands over, kept as Contact / Message like Instagram's Direct.

    POST /api/hermes/tga/message   a person wrote to the account: kept
    POST /api/hermes/tga/begin     a worker begins with that person's answer: whether the AI may answer them now (the
                                   channel's switch, or test mode and its Telegram testers; not when a manager has
                                   their Bitrix24 deal, nor someone listed as not to be answered) and, if so, the rules
                                   it answers by: Marketing → Guide as it is at this moment (marketing/guide.py), and
                                   what was written without it (seller.missed). While staff write there it is told to
                                   wait ("wait": seller.silent_until) and which of the waiting messages staff answered
                                   themselves ("staff_at"). {"check": true}: asked once more before sending
    POST /api/hermes/tga/lead      before the AI answers: the conversation's lead card, and the managers told when there is
                                   something to tell (instagram/tga_lead.py)
    POST /api/hermes/tga/answer    what the AI (Hermes' support profile) answered: kept as the seller's message
    POST /api/hermes/tga/staff     what someone from the firm wrote in the Telegram app itself: kept as theirs
    GET  /api/hermes/tga/outbox    what staff wrote on this page and the bridge is to send, and the page's wait before
                                   an answer; each call also tells this server the bridge is alive (the page's health)
                                   and which account it serves
    POST /api/hermes/tga/sent      one of those sent (its Telegram message id) or refused (Telegram's words)

All with the Hermes key (HERMES_KEY, marketing/hermes.py). A customer here is Contact(channel="tga",
igsid="tga:<Telegram user id>"); a message's mid is "tga:<chat id>:<message id>", so one handed over twice is kept once.
Telegram has no 24-hour window: staff may answer any time.
"""

from __future__ import annotations

import logging
from datetime import datetime, timedelta, timezone as dt_timezone
from typing import Any, Dict, Mapping, Optional

from django.db import transaction
from django.utils import timezone

from marketing import guide

from . import bitrix_leads, seller
from .models import Contact, Message

logger = logging.getLogger(__name__)

ALIVE = timedelta(minutes=2)                # the bridge polls every few seconds: silent longer → it is down
RESEND = timedelta(minutes=2)               # a reply handed out and not reported back is handed out again
MAX_TEXT = 4000                             # one Telegram message
OUTBOX = 20                                 # replies handed to the bridge at a time


def _id(value: Any) -> Optional[int]:
    try:
        n = int(str(value))
    except (TypeError, ValueError):
        return None
    return n if n > 0 else None


def _at(value: Any):
    return datetime.fromtimestamp(value, tz=dt_timezone.utc) if isinstance(value, int) and value > 0 else timezone.now()


def ref(telegram_id: int) -> str:
    return f"tga:{telegram_id}"


def _contact(body: Mapping[str, Any]) -> Optional[Contact]:
    """The person, made on their first message; their @username and name follow what Telegram says now."""
    tid = _id(body.get("telegram_id"))
    if tid is None:
        return None
    c, _ = Contact.objects.get_or_create(igsid=ref(tid), defaults={"channel": Contact.TGA})
    name = " ".join(x for x in (str(body.get("first_name") or "").strip(), str(body.get("last_name") or "").strip()) if x)
    changed = []
    for field, value in (("username", str(body.get("username") or "").lstrip("@")[:64]), ("name", name[:128])):
        if value and getattr(c, field) != value:
            setattr(c, field, value)
            changed.append(field)
    if c.channel != Contact.TGA:
        c.channel = Contact.TGA
        changed.append("channel")
    if changed:
        c.save(update_fields=changed)
    return c


def _keep(c: Contact, direction: str, mid: Optional[str], text: str, at, raw: Dict[str, Any]) -> bool:
    """One message kept once (by its mid); the conversation's times follow. True when it is new."""
    if mid and Message.objects.filter(mid=mid).exists():
        return False
    Message.objects.create(contact=c, account_id="tga", mid=mid, direction=direction, kind="dm",
                           text=text[:MAX_TEXT * 5], sent_at=at, raw=raw)
    fields = {}
    if not c.last_message_at or at > c.last_message_at:
        fields["last_message_at"] = at
    if direction == Message.Direction.INBOUND and (not c.last_inbound_at or at > c.last_inbound_at):
        fields["last_inbound_at"] = at
    if fields:
        Contact.objects.filter(pk=c.pk).update(**fields)
    return True


def _mid(body: Mapping[str, Any]) -> Optional[str]:
    chat, msg = _id(body.get("telegram_id")), _id(body.get("message_id"))
    return f"tga:{chat}:{msg}" if chat and msg else None


def message(body: Mapping[str, Any]) -> Dict[str, Any]:
    """A person's message: kept."""
    c = _contact(body)
    if c is None:
        return {"kept": False}
    return {"kept": _keep(c, Message.Direction.INBOUND, _mid(body), str(body.get("text") or ""), _at(body.get("date")),
                          {"kind": str(body.get("kind") or "text")[:20]})}


def begin(body: Mapping[str, Any]) -> Dict[str, Any]:
    """{"ai"}: whether the AI may answer this person at all. If so: {"staff_at"} when someone from the firm last wrote
    there (what the person wrote before that is answered: not the AI's), {"wait"} the seconds it is to keep silent yet
    because staff write there (seller.silent_until), and — when it is to answer now — {"guide"} the rules it answers by
    and {"missed"} what was written without it. The worker says which messages it has to answer ({"ids"}: Telegram's)
    and whether its transcript is new ({"fresh"})."""
    tid = _id(body.get("telegram_id")) or 0
    c = Contact.objects.filter(igsid=ref(tid)).first()
    if c is None:
        return {"ai": False}
    bitrix_leads.look_now(c)                         # a manager may have taken the deal, or let it go, just now
    if not seller.answers()(c):
        return {"ai": False}
    out: Dict[str, Any] = {"ai": True}
    staff, now = seller.staff_last(c), timezone.now()
    if staff:
        out["staff_at"] = int(staff.sent_at.timestamp())
    until = seller.silent_until(c, now)
    if until:
        out["wait"] = max(1, int((until - now).total_seconds()) + 1)
    if body.get("check"):
        return out
    if until:
        return {**out, "guide": guide.given()}       # the rules all the same: a bridge that does not wait has them
    m = c.messages.filter(direction=Message.Direction.INBOUND).order_by("-sent_at", "-pk").first()
    if m:                                            # the page shows «writing» from here on
        m.raw = {**(m.raw or {}), "ai": {"at": now.isoformat()}}
        m.save(update_fields=["raw"])
    ids = body.get("ids") if isinstance(body.get("ids"), list) else []
    mids = [f"tga:{tid}:{i}" for i in ids if type(i) is int]
    return {**out, "guide": guide.given(), "missed": seller.missed(c, skip_mids=mids, whole=body.get("fresh") is True)}


def answer(body: Mapping[str, Any]) -> Dict[str, Any]:
    """The AI's answer (sent by the bridge already): kept as the seller's."""
    c = Contact.objects.filter(igsid=ref(_id(body.get("telegram_id")) or 0)).first()
    text = str(body.get("text") or "").strip()
    if c is None or not text:
        return {"kept": False}
    raw = {"bot": True, **{k: body[k] for k in ("model", "prompt_tokens", "completion_tokens", "seconds")
                           if isinstance(body.get(k), (int, float, str)) and not isinstance(body.get(k), bool)}}
    return {"kept": _keep(c, Message.Direction.OUTBOUND, _mid(body), text, timezone.now(), raw)}


def staff(body: Mapping[str, Any]) -> Dict[str, Any]:
    """Written by someone from the firm in the Telegram app (the bridge saw it go out): kept as theirs."""
    c = _contact(body) if body.get("first_name") or body.get("username") else \
        Contact.objects.filter(igsid=ref(_id(body.get("telegram_id")) or 0)).first()
    text = str(body.get("text") or "").strip()
    if c is None or not text:
        return {"kept": False}
    return {"kept": _keep(c, Message.Direction.OUTBOUND, _mid(body), text, _at(body.get("date")), {"app": True})}


def queue(c: Contact, text: str, by: str) -> Message:
    """A reply written on this page: waits for the bridge (outbox), shown at once as staff's."""
    now = timezone.now()
    m = Message.objects.create(contact=c, account_id="tga", mid=None, direction=Message.Direction.OUTBOUND, kind="dm",
                               text=text, sent_at=now, raw={"panel": by, "outbox": "pending"})
    if not c.last_message_at or now > c.last_message_at:
        Contact.objects.filter(pk=c.pk).update(last_message_at=now)
    return m


def outbox(params: Mapping[str, Any]) -> Dict[str, Any]:
    """Replies for the bridge to send; this call is also its sign of life (and of the account it serves)."""
    st = seller.state()
    account = {k: str(params.get(k) or "")[:200] for k in ("id", "name", "username", "phone", "limited_reason",
                                                         "limited_until") if params.get(k)}
    st.tga_seen_at = timezone.now()
    fields = ["tga_seen_at", "updated_at"]
    if account and account != st.tga_account:
        st.tga_account = account
        fields.append("tga_account")
    st.save(update_fields=fields)
    stale = (timezone.now() - RESEND).isoformat()
    items = []
    with transaction.atomic():
        rows = (Message.objects.select_for_update().select_related("contact")
                .filter(account_id="tga", direction=Message.Direction.OUTBOUND, mid__isnull=True)
                .order_by("pk")[:200])
        for m in rows:
            state = (m.raw or {}).get("outbox")
            if state == "pending" or (state == "sending" and str((m.raw or {}).get("handed_at") or "") < stale):
                m.raw = {**m.raw, "outbox": "sending", "handed_at": timezone.now().isoformat()}
                m.save(update_fields=["raw"])
                items.append({"id": m.pk, "telegram_id": _id(m.contact.igsid.split(":", 1)[1]), "text": m.text})
                if len(items) >= OUTBOX:
                    break
    return {"items": items, "wait": st.wait_seconds}           # the panel's wait before an answer


def sent(body: Mapping[str, Any]) -> Dict[str, Any]:
    """The bridge's report on one reply: sent (its message id) or refused (Telegram's words, shown on the page)."""
    m = Message.objects.filter(pk=_id(body.get("id")) or 0, account_id="tga", mid__isnull=True).select_related("contact").first()
    if m is None:
        return {"kept": False}
    error = str(body.get("error") or "")[:300]
    if error:
        m.raw, m.error = {**(m.raw or {}), "outbox": "failed"}, error
        m.save(update_fields=["raw", "error"])
        logger.warning("Telegram akkaunt javobi yuborilmadi (mijoz #%s): %s", m.contact_id, error)
        return {"kept": True}
    chat = _id(m.contact.igsid.split(":", 1)[1])
    mid = f"tga:{chat}:{_id(body.get('message_id'))}" if _id(body.get("message_id")) else None
    m.raw = {**(m.raw or {}), "outbox": "sent"}
    if mid and not Message.objects.filter(mid=mid).exists():
        m.mid = mid
    m.save(update_fields=["raw", "mid"])
    return {"kept": True}


def health() -> Dict[str, Any]:
    """The page's line for the account: off (never connected), ok (the bridge called lately), unreachable, or limited
    (the bridge's guard rests the AI: Telegram said to wait or limited the account, or the hourly cap was reached)."""
    st = seller.state()
    if not st.tga_seen_at:
        return {"state": "off", "code": "tga_off"}
    info = st.tga_account or {}
    account = str(info.get("username") or info.get("name") or "")
    if timezone.now() - st.tga_seen_at > ALIVE:
        return {"state": "bad", "code": "tga_unreachable", "detail": timezone.localtime(st.tga_seen_at).strftime("%d.%m %H:%M"),
                "account": account}
    until = _id(info.get("limited_until"))
    if info.get("limited_reason") and until and until > timezone.now().timestamp():
        when = timezone.localtime(datetime.fromtimestamp(until, tz=dt_timezone.utc)).strftime("%d.%m %H:%M")
        return {"state": "warn", "code": "tga_limited", "detail": f"{info['limited_reason']} — {when} gacha",
                "account": account}
    return {"state": "ok", "code": "tga_ok", "account": account}
