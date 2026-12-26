"""Marketing → Messages → Channels and testing (desk.py's /api/seller/ai, testing, testers, reply-delay): the seller's
switches, kept in the database (SellerState, SellerTester).

The seller is one agent, Hermes' support profile, on both channels: Instagram Direct (ig_ai.py) and the firm's Telegram
account (tga.py). Each channel has its own switch and its own test mode, in which only its testers are answered: trying
Instagram out does not stop the answers on Telegram.

Staff and the seller in one conversation (the owner, 2026-12-24), the same on both channels:

  - someone from the firm wrote there (on the page, or in the app itself): the seller keeps silent for PAUSE after that
    message; what the customer writes meanwhile waits PAUSE for staff to answer it, and only then is the seller's
    (silent_until);
  - when it does answer, it is shown first what was written without it (missed), so it carries the conversation on
    instead of starting it anew;
  - staff can end that silence at once on the page («Back to the seller», release).

Whoever writes is a customer to the seller — except the people listed on the page as not to be answered (SellerSkipped:
a colleague's own account, say; the owner, 2026-12-24): their messages are kept, staff answer them.
"""

from __future__ import annotations

import logging
import re
from datetime import datetime, timedelta
from typing import Any, Callable, Dict, Iterable, List, Optional

from django.utils import timezone

from marketing.brands import BrandError, _say

from .models import Contact, Message, SellerSkipped, SellerState, SellerTester

WAITS = (1, 120)                            # the seconds the panel may set before an answer
WHO = re.compile(r"@?([A-Za-z0-9._]{1,64})")
PAUSE = timedelta(minutes=30)               # staff wrote: the seller is silent this long, and gives them this long to answer
MISSED = 20                                 # the conversation's last messages the seller is shown when its transcript
                                            # is new (the owner, 2026-12-26: its notes of the conversation, rewritten
                                            # every 20 messages — tga_lead.memory — and the last 20 messages)
MISSED_DAYS = 14
MISSED_TEXT = 1500

logger = logging.getLogger(__name__)


def _ms(dt) -> Optional[int]:
    return int(dt.timestamp() * 1000) if dt else None


def state() -> SellerState:
    row, _ = SellerState.objects.get_or_create(pk=1)
    return row


def ai(st: Optional[SellerState] = None) -> Dict[str, Dict[str, Any]]:
    """Each channel's switch as the page reads it: Instagram's and the firm's Telegram account's can be on (not in test
    mode)."""
    st = st or state()
    from .desk import CHANNELS

    out = {ch: {"off": True, "by": None, "at": None} for ch in CHANNELS}
    out["ig"] = {"off": not (st.ig_on and not st.testing), "by": st.ig_by or None, "at": _ms(st.ig_at)}
    out["tga"] = {"off": not (st.tga_on and not st.tga_testing), "by": st.tga_by or None, "at": _ms(st.tga_at)}
    return out


def testing(st: Optional[SellerState] = None) -> Dict[str, Any]:
    st = st or state()
    listed = lambda rows: [{"id": t.pk, "scope": t.scope, "who": t.who if t.who.isdigit() else f"@{t.who}", "by": t.by,  # noqa: E731
                            "at": _ms(t.at)} for t in rows.order_by("at", "pk")]
    return {"on": st.testing or st.tga_testing, "channels": {"ig": st.testing, "tga": st.tga_testing}, "from": "page", "by": st.testing_by or None, "at": _ms(st.testing_at),
            "testers": listed(SellerTester.objects), "env_testers": 0, "skipped": listed(SellerSkipped.objects),
            "wait": {"seconds": st.wait_seconds, "from": "page"}}


def switch_ai(channel: str, on: bool, by: str, lang: str) -> Dict[str, Any]:
    if channel not in ("ig", "tga"):
        raise BrandError(_say(lang, "Bu serverda mijozlar Instagram'dan va firmaning Telegram akkauntiga yozadi: Telegram "
                                    "bot xodimlar uchun (Bot foydalanuvchilari).",
                              "Customers write on Instagram and to the firm's Telegram account here: the Telegram bot is "
                              "for staff (Bot users)."), "not_here", 409)
    st = state()
    if st.tga_testing if channel == "tga" else st.testing:
        raise BrandError(_say(lang, "Sinov rejimi yoqilgan: avval uni o'chiring.", "Test mode is on: switch it off first."),
                         "seller.testing", 409)
    if channel == "tga":
        st.tga_on, st.tga_by, st.tga_at = bool(on), by, timezone.now()
    else:
        st.ig_on, st.ig_by, st.ig_at = bool(on), by, timezone.now()
    st.save()
    logger.info("%s AI javobi %s (%s)", "Telegram akkaunt" if channel == "tga" else "Instagram",
                "yoqildi" if on else "o'chirildi", by)
    return {"ai": ai(st)}


def switch_testing(on: bool, by: str, channel: str = "") -> Dict[str, Any]:
    """Test mode of one channel ("" both): on, that channel's switch goes off (the panel's rule) and only its testers
    are answered; the other channel goes on as it was."""
    st = state()
    on, now = bool(on), timezone.now()
    st.testing_by, st.testing_at = by, now
    if channel != "tga":
        st.testing = on
        if on and st.ig_on:
            st.ig_on, st.ig_by, st.ig_at = False, by, now
    if channel != "ig":
        st.tga_testing = on
        if on and st.tga_on:
            st.tga_on, st.tga_by, st.tga_at = False, by, now
    st.save()
    logger.info("Sinov rejimi (%s) %s (%s)", channel or "hamma kanal", "yoqildi" if on else "o'chirildi", by)
    return {"testing": testing(st), "ai": ai(st)}


def _listed(model, scope: str, who: str, by: str, lang: str) -> Dict[str, Any]:
    if scope not in ("instagram", "telegram"):
        raise BrandError(_say(lang, "Instagram yoki Telegram akkaunti bo'ladi.",
                              "It is an Instagram or Telegram account."), "not_here", 409)
    found = WHO.fullmatch(str(who or "").strip())
    if not found:
        raise BrandError(_say(lang, "@username yoki ID kiriting.", "Type an @username or id."), "seller.who")
    _, added = model.objects.get_or_create(scope=scope, who=found.group(1).lower(), defaults={"by": by})
    return {"testing": testing(), "added": added}


def add_tester(scope: str, who: str, by: str, lang: str) -> Dict[str, Any]:
    return _listed(SellerTester, scope, who, by, lang)


def remove_tester(pk: int) -> Dict[str, Any]:
    SellerTester.objects.filter(pk=pk).delete()
    return {"testing": testing()}


def add_skipped(scope: str, who: str, by: str, lang: str) -> Dict[str, Any]:
    """Someone the seller is not to answer, by their Telegram or Instagram @username or id."""
    got = _listed(SellerSkipped, scope, who, by, lang)
    logger.info("AI javob bermaydiganlar ro'yxatiga qo'shildi: %s:%s (%s)", scope, who, by)
    return got


def remove_skipped(pk: int) -> Dict[str, Any]:
    SellerSkipped.objects.filter(pk=pk).delete()
    return {"testing": testing()}


def skipped(c: Contact) -> bool:
    """Whether this customer is listed as not to be answered by the seller."""
    return SellerSkipped.objects.filter(scope=_scope(c), who__in=_names(c)).exists()


def set_wait(seconds: Any, lang: str) -> Dict[str, Any]:
    try:
        n = int(seconds)
    except (TypeError, ValueError):
        n = 0
    if not WAITS[0] <= n <= WAITS[1]:
        raise BrandError(_say(lang, f"Kutish {WAITS[0]}–{WAITS[1]} soniya bo'ladi.",
                              f"The wait is {WAITS[0]}–{WAITS[1]} seconds."), "seller.wait")
    st = state()
    st.wait_seconds = n
    st.save(update_fields=["wait_seconds", "updated_at"])
    return {"testing": testing(st)}


def _names(c: Contact) -> set:
    """How a tester may be written for this customer: their id (Telegram's without "tga:") or @username."""
    ident = c.igsid.split(":", 1)[1] if c.channel == Contact.TGA else c.igsid
    return {ident} | ({c.username.lower()} if c.username else set())


def _scope(c: Contact) -> str:
    return "telegram" if c.channel == Contact.TGA else "instagram"


def in_test(c: Contact, st: Optional[SellerState] = None) -> bool:
    """Whether this customer's channel is in test mode."""
    st = st or state()
    return st.tga_testing if c.channel == Contact.TGA else st.testing


def answers(st: Optional[SellerState] = None) -> Callable[[Contact], bool]:
    """Whom the seller answers now: every customer of a channel whose switch is on; of a channel in test mode, its
    testers alone. Not a customer whose Bitrix24 deal a manager has taken (bitrix_leads.held), nor someone listed as
    not to be answered (SellerSkipped). Whether it is silent just now because staff write there is silent_until's."""
    from . import bitrix_leads

    st = st or state()
    taken = set(bitrix_leads.held().values_list("contact_id", flat=True))
    testers: Dict[str, set] = {"instagram": set(), "telegram": set()}
    if st.testing or st.tga_testing:
        for scope, who in SellerTester.objects.values_list("scope", "who"):
            testers.setdefault(scope, set()).add(who)
    never: Dict[str, set] = {"instagram": set(), "telegram": set()}
    for scope, who in SellerSkipped.objects.values_list("scope", "who"):
        never.setdefault(scope, set()).add(who)

    def answered(c: Contact) -> bool:
        if c.pk in taken or _names(c) & never.get(_scope(c), set()):
            return False
        if in_test(c, st):
            return bool(_names(c) & testers.get(_scope(c), set()))
        return st.tga_on if c.channel == Contact.TGA else st.ig_on
    return answered


# ------------------------------------------------------------------ staff and the seller in one conversation

def _dms(c: Contact):
    return c.messages.filter(kind="dm", error="")


def _by_seller(m: Message) -> bool:
    return bool((m.raw or {}).get("bot"))


def staff_last(c: Contact) -> Optional[Message]:
    """The last message someone from the firm wrote in the conversation (the page, or the app itself), not the seller's."""
    for m in _dms(c).filter(direction=Message.Direction.OUTBOUND).order_by("-sent_at", "-pk")[:50]:
        if not _by_seller(m):
            return m
    return None


def silent_until(c: Contact, now: Optional[datetime] = None) -> Optional[datetime]:
    """Until when the seller keeps silent here because staff write in the conversation; None: it may answer.

    PAUSE after staff's last message. A customer's message that came inside that time is staff's to answer for PAUSE
    of its own: staff 10:00, the customer 10:25 → the seller answers at 10:55 if staff have not. Staff's messages from
    before the conversation was given back to the seller (release) do not count."""
    now = now or timezone.now()
    staff = staff_last(c)
    if staff is None or (c.released_at and staff.sent_at <= c.released_at):
        return None
    until = staff.sent_at + PAUSE
    if until + PAUSE <= now:                         # whatever came inside the pause has waited its time too
        return None
    first = (_dms(c).filter(direction=Message.Direction.INBOUND, is_deleted=False, sent_at__gt=staff.sent_at)
             .order_by("sent_at", "pk").first())
    if first and first.sent_at < until:
        until = first.sent_at + PAUSE
    return until if until > now else None


def missed(c: Contact, skip_pks: Iterable[int] = (), skip_mids: Iterable[str] = (), whole: bool = False) -> List[Dict[str, str]]:
    """What was written in the conversation without the seller, for it to read before it answers: the messages after
    its own last answer (whole: the last ones whoever wrote them — its transcript is new, it remembers nothing),
    without those it is handed now to answer (skip_pks: their numbers here, skip_mids: their mids). Oldest first:
    [{"who": "customer" | "staff" | "seller", "at": "24.12 13:17", "text"}]."""
    rows = _dms(c).filter(is_deleted=False, sent_at__gt=timezone.now() - timedelta(days=MISSED_DAYS))
    if not whole:
        for m in rows.filter(direction=Message.Direction.OUTBOUND).order_by("-sent_at", "-pk")[:200]:
            if _by_seller(m):
                rows = rows.filter(sent_at__gt=m.sent_at)
                break
    rows = rows.exclude(pk__in=list(skip_pks))
    mids = [x for x in skip_mids if x]
    if mids:
        rows = rows.exclude(mid__in=mids)
    out = []
    for m in list(rows.order_by("-sent_at", "-pk")[:MISSED])[::-1]:
        who = "customer" if m.direction == Message.Direction.INBOUND else "seller" if _by_seller(m) else "staff"
        out.append({"who": who, "at": timezone.localtime(m.sent_at).strftime("%d.%m %H:%M"),
                    "text": (m.text.strip() or "[fayl]")[:MISSED_TEXT]})
    return out if any(x["who"] != "seller" for x in out) else []


def release(c: Contact, by: str) -> None:
    """Back to the seller before the pause is over: it answers the customer's next message, having read what was
    written meanwhile."""
    Contact.objects.filter(pk=c.pk).update(released_at=timezone.now())
    logger.info("Suhbat sotuvchiga qaytdi: mijoz #%s (%s)", c.pk, by)


def pause(c: Contact, now: Optional[datetime] = None) -> Dict[str, Any]:
    """The conversation's pause as the page shows it: the seller is silent until a time, after staff wrote there."""
    now = now or timezone.now()
    recent = c.last_message_at and now - c.last_message_at < 2 * PAUSE      # a pause never outlives that
    until = silent_until(c, now) if recent else None
    return {"paused": bool(until), "paused_until": _ms(until), "taken_by": None}
