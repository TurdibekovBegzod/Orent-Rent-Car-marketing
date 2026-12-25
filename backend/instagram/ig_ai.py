"""Instagram Direct answered by Hermes' support profile — the same agent, by the same guide, as the firm's Telegram
account (tga.py).

Hermes' API is not open to this server, so its side (support/ on /srv/marketolog) asks here, with the Hermes key: a
watcher every few seconds who is due, and a worker of its queue for each of them:

    GET  /api/hermes/tga/ig_next     the customers due an answer now (they are only put in the queue);
    POST /api/hermes/tga/ig_take     {"contact"}, when a worker begins with them: their new messages, and the guide
                                     (marketing/guide.py); nothing when a manager has taken their Bitrix24 deal;
    POST /api/hermes/tga/lead        {"contact"}: the lead card is read before the answer (tga_lead.py), as on Telegram;
    POST /api/hermes/tga/ig_answer   the answer: sent to the customer from here through Meta, and kept.

A customer is handed over only when Instagram's switch is on — or, in its test mode, when they are a tester —, once
the panel's wait has passed since their last message (several quick ones get one answer), while that message is FRESH
(switching the seller on does not answer old chats), inside Instagram's 24 hours, and not while staff write in the
conversation (seller.silent_until: 30 minutes after their message, and as long for them to answer what the customer
wrote meanwhile). With the messages goes what was written without the seller
(seller.missed), so it carries on where staff left off. Handed over and not answered: once more after AGAIN, then it is
left to staff.

ig_next also names the customers staff are answering themselves whose lead card has not read the last messages
("cards"): the bridge has the card read (POST …/tga/lead), so the page's interest bar, the managers' notice and the
Bitrix24 deal follow those conversations too.

The account is guarded as Telegram's is: GAP between any two of the AI's messages, and when Meta says it is too many
(or blocks the account for a while) the AI rests: nothing is handed over or sent until then, the page says why, and
the answer already written goes out afterwards.
"""

from __future__ import annotations

import logging
import time
from datetime import datetime, timedelta
from typing import Any, Dict, List, Mapping, Optional

from django.db import transaction
from django.utils import timezone

from marketing import graph, guide
from marketing.views import settings_env

from . import bitrix_leads, seller
from .models import Contact, Message, SellerState, TgaCard

FRESH = timedelta(hours=2)
CARD_QUIET = timedelta(seconds=60)          # a conversation staff answer: its card is read once it is still this long
AGAIN = timedelta(minutes=4)
TRIES = 2
DUE = 200                                   # customers looked through at a time, the longest waiting first
LAST = 20                                   # a customer's unanswered messages handed over
ALIVE = timedelta(minutes=2)                # the bridge asks every few seconds: silent longer, it is down
PIECE = 950                                 # Instagram takes 1000 bytes of text a message
PIECES = 5
GAP = timedelta(seconds=2)                  # between two messages of the AI, whoever they are for
LIMITED = {4, 17, 32, 613, 80001, 80002, 80006}      # Meta's error numbers: too many calls or messages
BLOCKED = 368                               # its number for an account held back for a while over its rules
REST, REST_BLOCKED = timedelta(minutes=15), timedelta(hours=24)

logger = logging.getLogger(__name__)


def _dms(c: Contact, direction: str):
    return c.messages.filter(direction=direction, kind="dm", error="")


def _staff_wrote(c: Contact, since) -> Optional[Message]:
    """The last message someone from the firm wrote after `since` (the page or Instagram's app), not the seller's."""
    for m in _dms(c, Message.Direction.OUTBOUND).filter(sent_at__gt=since).order_by("-sent_at", "-pk")[:50]:
        if not (m.raw or {}).get("bot"):
            return m
    return None


def _with_the_ai(m: Message, now) -> bool:
    """Whether the bridge was given this message just now: its answer is being written."""
    try:
        return now - datetime.fromisoformat(str(((m.raw or {}).get("ai") or {}).get("at") or "")) < AGAIN
    except ValueError:
        return False


def writing(c: Contact, last: Optional[Message]) -> bool:
    """Whether the AI has the customer's last message and is writing its answer now (both channels mark it so)."""
    return bool(last and last.direction == Message.Direction.INBOUND and _with_the_ai(last, timezone.now())
                and seller.answers()(c))


def _attachments(m: Message) -> List[Dict[str, str]]:
    from . import files

    out = []
    for a, shown in zip([a for a in m.attachments or [] if isinstance(a, dict)], files.media(m)):
        if a.get("type") == "template":              # Instagram's own card (a phone's buttons, say): no file in it
            continue
        payload = a.get("payload") if isinstance(a.get("payload"), dict) else {}
        out.append({"kind": shown["kind"], "name": shown["name"], "url": str(payload.get("url") or "")})
    return out


def _since_last_answer(c: Contact) -> List[str]:
    """What staff wrote after the seller's last answer: the AI has not seen it."""
    rows: List[str] = []
    for m in _dms(c, Message.Direction.OUTBOUND).order_by("-sent_at", "-pk")[:10]:
        if (m.raw or {}).get("bot"):
            break
        if m.text:
            rows.append(m.text[:1000])
    return rows[::-1]


def _take(pk: int, wait: int, hand: bool = True, fresh: bool = False) -> Optional[Dict[str, Any]]:
    """This customer's unanswered messages, marked as handed over (one caller gets them), and what was written without
    the seller (fresh: its transcript is new — the conversation's last messages whoever wrote them); None: nothing to
    answer. hand=False: only whether there are any."""
    now = timezone.now()
    with transaction.atomic():
        c = Contact.objects.select_for_update().filter(pk=pk).first()
        last = c and _dms(c, Message.Direction.INBOUND).order_by("-sent_at", "-pk").first()
        if not last or last.is_deleted or last.pk <= (c.bot_upto or 0):
            return None
        tries = int(((last.raw or {}).get("ai") or {}).get("tries") or 0)
        if not timedelta(seconds=wait) <= now - last.sent_at < FRESH or tries >= TRIES:
            return None
        if seller.silent_until(c, now):              # staff write there: theirs for now
            return None
        staff = _staff_wrote(c, now - timedelta(days=365))
        new = _dms(c, Message.Direction.INBOUND).filter(pk__gt=c.bot_upto or 0, is_deleted=False,
                                                        sent_at__gt=now - timedelta(hours=24))
        if staff:
            new = new.filter(sent_at__gt=staff.sent_at)
        rows = list(new.order_by("-sent_at", "-pk")[:LAST])[::-1]
        if not any(m.text.strip() or _attachments(m) for m in rows):
            return None
        if any(_with_the_ai(m, now) for m in rows):      # written meanwhile: answered next, not together
            return None
        if not hand:
            return {"contact": c.pk}
        last.raw = {**(last.raw or {}), "ai": {"at": now.isoformat(), "tries": tries + 1}}
        last.save(update_fields=["raw"])
        return {"contact": c.pk, "message": last.pk, "name": c.name, "username": c.username,
                "messages": [{"text": m.text, "attachments": _attachments(m)} for m in rows],
                "staff": _since_last_answer(c),      # for a bridge from before `missed`
                "missed": seller.missed(c, skip_pks=[m.pk for m in rows], whole=fresh)}


def _limited(st: SellerState) -> Optional[datetime]:
    """Until when the AI rests after Meta's warning; None: it does not."""
    try:
        until = datetime.fromisoformat(str((st.ig_limited or {}).get("until") or ""))
    except ValueError:
        return None
    return until if until > timezone.now() else None


def _warned(exc: graph.MetaError) -> bool:
    """Whether Meta refused because it is too much (not over this one message): the AI rests from now on."""
    blocked = exc.code == BLOCKED or "(#368)" in str(exc)
    if not (blocked or exc.code in LIMITED or graph.LIMITED.search(str(exc))):
        return False
    until = timezone.now() + (REST_BLOCKED if blocked else REST)
    why = "Meta akkauntni vaqtincha cheklagan" if blocked else "Meta juda ko'p so'rov deb ogohlantirdi"
    SellerState.objects.filter(pk=1).update(ig_limited={"reason": why, "until": until.isoformat()})
    logger.warning("Instagram AI %s gacha to'xtadi: %s", until.isoformat(), str(exc)[:200])
    return True


def _turn() -> bool:
    """Waits for this message's turn, GAP after the one before it (of any customer); False: the AI rests meanwhile."""
    with transaction.atomic():
        st = SellerState.objects.select_for_update().get(pk=seller.state().pk)
        now = timezone.now()
        at = max(now, st.ig_next_send or now)
        st.ig_next_send = at + GAP
        st.save(update_fields=["ig_next_send"])
    if at > now:
        time.sleep((at - now).total_seconds())
    return _limited(seller.state()) is None


def _later() -> Dict[str, Any]:
    until = _limited(seller.state())
    return {"result": "limited", "seconds": max(1, round((until - timezone.now()).total_seconds())) if until else 1}


def ig_next(params: Mapping[str, Any]) -> Dict[str, Any]:
    """{"due": customers to answer now}; this call is also the bridge's sign of life."""
    from .desk import fill_profile

    st = seller.state()
    st.ig_seen_at = timezone.now()
    st.save(update_fields=["ig_seen_at", "updated_at"])
    if not (st.ig_on or st.testing) or _limited(st):
        return {"due": []}
    now = timezone.now()
    due: List[int] = []
    cards: List[int] = []
    answered = seller.answers(st)
    recent = list(Contact.objects.filter(channel=Contact.IG, last_inbound_at__gt=now - FRESH).order_by("last_inbound_at")[:DUE])
    read = dict(TgaCard.objects.filter(contact__in=recent).values_list("contact_id", "updated_at"))
    for c in recent:
        if not c.username and fill_profile(c.pk):    # a tester may be known by @username only
            c.refresh_from_db()
        if not answered(c):
            continue
        if _take(c.pk, st.wait_seconds, hand=False):
            due.append(c.pk)
        elif _behind(c, read.get(c.pk), now):
            cards.append(c.pk)
    return {"due": due, "cards": cards}


def _behind(c: Contact, read: Optional[datetime], now: datetime) -> bool:
    """Whether staff are answering this customer themselves and the lead card has not read the last messages yet."""
    at = c.last_message_at
    if not at or now - at < CARD_QUIET or (read and read >= at):
        return False
    staff = seller.staff_last(c)
    return bool(staff and not _dms(c, Message.Direction.OUTBOUND).filter(sent_at__gt=staff.sent_at).exists())


def ig_take(body: Mapping[str, Any]) -> Dict[str, Any]:
    """{"item": the customer's new messages, "guide"} for the worker that begins with them now; {"item": None}: not (any more)."""
    pk = body.get("contact")
    c = Contact.objects.filter(pk=pk, channel=Contact.IG).first() if type(pk) is int else None
    if c is None or _limited(seller.state()):        # resting: due again afterwards
        return {"item": None}
    bitrix_leads.look_now(c)                         # a manager may have taken the deal: before the AI starts writing
    st = seller.state()
    got = _take(c.pk, st.wait_seconds, fresh=body.get("fresh") is True) if seller.answers(st)(c) else None
    return {"item": got, "guide": guide.given()} if got else {"item": None}


def _claim(contact_pk: int, message_pk: int) -> Optional[Contact]:
    """The customer, if this answer is still to go: not answered up to this message, and staff have not written since."""
    with transaction.atomic():
        c = Contact.objects.select_for_update().filter(pk=contact_pk, channel=Contact.IG).first()
        m = c and _dms(c, Message.Direction.INBOUND).filter(pk=message_pk).first()
        if not m or (c.bot_upto or 0) >= m.pk or _staff_wrote(c, m.sent_at):
            return None
        c.bot_upto = m.pk
        c.save(update_fields=["bot_upto"])
        return c


def pieces(text: str) -> List[str]:
    """The answer as Instagram takes it: messages of at most PIECE bytes, cut at a paragraph, a sentence or a space."""
    out: List[str] = []
    rest = text.strip()
    while rest and len(out) < PIECES:
        if len(rest.encode()) <= PIECE:
            out.append(rest)
            break
        head = rest.encode()[:PIECE].decode(errors="ignore")
        cut = next((i + len(s) for s in ("\n\n", "\n", ". ", "? ", "! ", " ")
                    if (i := head.rfind(s)) > len(head) // 3), len(head))
        out.append(rest[:cut].strip())
        rest = rest[cut:].strip()
    return out


def ig_answer(body: Mapping[str, Any]) -> Dict[str, Any]:
    """The AI's answer sent to the customer: {"result": "sent", "refused", or why it was not sent}; "limited": Meta
    wants less, ask again with it in `seconds`."""
    from .desk import WINDOW, _brand_of, _by_account, deliver

    text = str(body.get("text") or "").strip()
    contact, message = body.get("contact"), body.get("message")
    if not text or type(contact) is not int or type(message) is not int:
        return {"result": "empty"}
    c = Contact.objects.filter(pk=contact, channel=Contact.IG).first()
    if c:
        bitrix_leads.look_now(c)                     # a manager may have taken the deal while the AI was writing
    if c is None or not seller.answers()(c):
        return {"result": "off"}                     # switched off while the AI was writing
    if not c.last_inbound_at or timezone.now() - c.last_inbound_at >= WINDOW:
        return {"result": "window"}
    if _limited(seller.state()) or not _turn():
        return _later()
    before = c.bot_upto
    c = _claim(contact, message)
    if c is None:
        return {"result": "not_this"}
    env = settings_env()
    _, b = _brand_of(c, c.messages.filter(pk=message).first(), _by_account(env), env)
    if not b or not b.get("ig_user_id"):
        return {"result": "no_account"}
    raw = {"bot": "hermes", **{k: body[k] for k in ("model", "seconds") if isinstance(body.get(k), (int, float, str))
                               and not isinstance(body.get(k), bool)}}
    for n, piece in enumerate(pieces(text)):
        if n:
            _turn()                                  # begun, it is finished: resting or not
        try:
            mid, error = deliver(env, b, c.igsid, piece), ""
        except LookupError as exc:
            mid, error = "", str(exc)
        except graph.MetaError as exc:
            if _warned(exc) and not n:               # nothing of it went out: the same answer goes when the rest is over
                Contact.objects.filter(pk=c.pk, bot_upto=message).update(bot_upto=before)
                return _later()
            said = str(exc)
            mid, error = "", ("ig_unreachable: " if "did not answer" in said else "ig_refused: ") + said
        _keep(c, b, piece, mid, error, raw)
        if error:
            logger.warning("Instagram javobi yuborilmadi (mijoz #%s): %s", c.pk, error[:200])
            return {"result": "refused"}
    return {"result": "sent"}


def _keep(c: Contact, b: Mapping[str, str], text: str, mid: str, error: str, raw: Dict[str, Any]) -> None:
    """One message of the answer in the conversation: sent (Meta's id; its echo may have come first), or not (why)."""
    now = timezone.now()
    fields = {"contact": c, "account_id": str(b.get("ig_user_id") or "")[:64], "direction": Message.Direction.OUTBOUND,
              "text": text, "sent_at": now, "error": error[:300], "raw": raw}
    if not mid:
        Message.objects.create(mid=None, **fields)
        return
    m, made = Message.objects.get_or_create(mid=mid, defaults=fields)
    if not made:
        m.raw = {**(m.raw or {}), **raw}
        m.save(update_fields=["raw"])
    Contact.objects.filter(pk=c.pk).update(last_message_at=max(now, c.last_message_at or now))


def health() -> Optional[Dict[str, Any]]:
    """A warning for the page when Instagram is to be answered and the bridge is silent or Meta wants less; None:
    nothing to say."""
    st = seller.state()
    if not (st.ig_on or st.testing):
        return None
    if st.ig_seen_at and timezone.now() - st.ig_seen_at <= ALIVE:
        until = _limited(st)
        return until and {"state": "warn", "code": "ig_limited",
                          "detail": f"{st.ig_limited['reason']} — {timezone.localtime(until).strftime('%d.%m %H:%M')} gacha"}
    seen = timezone.localtime(st.ig_seen_at).strftime("%d.%m %H:%M") if st.ig_seen_at else "-"
    return {"state": "bad", "code": "ig_ai_unreachable", "detail": seen}
