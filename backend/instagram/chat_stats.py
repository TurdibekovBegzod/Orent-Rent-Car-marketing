"""Marketing → Analytics → Conversations and leads: how many customers wrote on each channel (Instagram Direct, the
firm's Telegram account), how many of those conversations became a lead (bitrix_leads.leads: a phone left, or a
Bitrix24 deal) and how many still wait for an answer (the last message is the customer's). Counted from the panel's
own database at every look: nothing is read from Meta or Bitrix24."""

from __future__ import annotations

from datetime import timedelta
from typing import Any, Dict

from django.db.models import OuterRef, Subquery
from django.utils import timezone

from . import bitrix_leads
from .models import Contact, Message

DAYS = 30                                   # as the rest of the analytics page


def numbers(days: int = DAYS) -> Dict[str, Any]:
    """{"days", "ig", "tga", "total": {"chats", "leads", "unanswered": of the last `days` days, "all_chats": ever}}.
    A conversation is a customer who wrote in Direct or to the account (a comment under a post alone is not one);
    unanswered: its last message that reached it is the customer's."""
    dms = Message.objects.filter(kind="dm")
    wrote = dms.filter(direction=Message.Direction.INBOUND)
    ever = Contact.objects.filter(pk__in=wrote.values("contact_id"))
    last = dms.filter(contact=OuterRef("pk"), error="").order_by("-sent_at", "-pk").values("direction")[:1]
    recent = (Contact.objects.filter(pk__in=wrote.filter(sent_at__gte=timezone.now() - timedelta(days=days)).values("contact_id"))
              .annotate(last_from=Subquery(last)))
    lead = bitrix_leads.leads().values("pk")
    out: Dict[str, Any] = {"days": days}
    for key, channel in (("ig", Contact.IG), ("tga", Contact.TGA), ("total", "")):
        a, r = (qs.filter(channel=channel) if channel else qs for qs in (ever, recent))
        out[key] = {"chats": r.count(), "leads": r.filter(pk__in=lead).count(),
                    "unanswered": r.filter(last_from=Message.Direction.INBOUND).count(), "all_chats": a.count()}
    return out
