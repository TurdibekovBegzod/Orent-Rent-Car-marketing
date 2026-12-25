"""Instagram webhook'larini tekshirish va qayta ishlash."""

from __future__ import annotations

import hashlib
import hmac
import logging
from datetime import datetime, timedelta
from datetime import timezone as dt_timezone

from django.db import transaction
from django.utils import timezone

from . import bitrix_leads
from .models import Contact, Message, WebhookEvent

logger = logging.getLogger(__name__)


def verify_signature(body: bytes, header: str | None, secret: str) -> bool:
    """X-Hub-Signature-256 ("sha256=<hex>") imzosini App Secret bilan tekshiradi."""
    if not secret or not header or not header.startswith("sha256="):
        return False
    expected = hmac.new(secret.encode("utf-8"), body, hashlib.sha256).hexdigest()
    return hmac.compare_digest(expected, header[len("sha256="):].strip().lower())


def _parse_ts(value) -> datetime:
    """Meta vaqt belgisi (millisekund) -> aware datetime. Noto'g'ri bo'lsa hozirgi vaqt."""
    try:
        return datetime.fromtimestamp(int(value) / 1000, tz=dt_timezone.utc)
    except (TypeError, ValueError, OverflowError, OSError):
        return timezone.now()


def _id(obj) -> str:
    return str((obj or {}).get("id") or "")


def _parse_time(value) -> datetime:
    """entry.time: soniya (izohlar) yoki millisekund."""
    try:
        n = int(value)
    except (TypeError, ValueError):
        return timezone.now()
    return _parse_ts(n * 1000 if n < 10 ** 11 else n)


def _apply_referral(contact: Contact, referral: dict | None) -> None:
    """Mijozni birinchi olib kelgan reklamani eslab qoladi (keyingilari bosilmaydi)."""
    if not referral or contact.source_ad_id or contact.source_referral:
        return
    contact.source_ad_id = str(referral.get("ad_id") or "")[:64]
    contact.source_referral = referral
    contact.save(update_fields=["source_ad_id", "source_referral"])


def _touch_contact(contact: Contact, sent_at: datetime, inbound: bool) -> None:
    fields = []
    if contact.last_message_at is None or sent_at > contact.last_message_at:
        contact.last_message_at = sent_at
        fields.append("last_message_at")
    if inbound and (contact.last_inbound_at is None or sent_at > contact.last_inbound_at):
        contact.last_inbound_at = sent_at
        fields.append("last_inbound_at")
    if fields:
        contact.save(update_fields=fields)


def _handle_messaging(event: WebhookEvent, account_id: str, item: dict) -> int:
    """entry[].messaging[] dagi bitta elementni qayta ishlaydi. Yangi saqlangan xabarlar sonini qaytaradi."""
    sender_id = _id(item.get("sender"))
    recipient_id = _id(item.get("recipient"))
    message = item.get("message")
    referral = item.get("referral") or (message or {}).get("referral")

    if not isinstance(message, dict):
        # Faqat reklama referral'i (xabarsiz) — mijozni va manbani yozib qo'yamiz.
        if referral and sender_id:
            contact, _ = Contact.objects.get_or_create(igsid=sender_id)
            _apply_referral(contact, referral)
        return 0

    is_echo = bool(message.get("is_echo"))
    contact_igsid = recipient_id if is_echo else sender_id
    if not contact_igsid:
        logger.warning("Webhook xabarida sender/recipient yo'q: event #%s", event.pk)
        return 0

    contact, _ = Contact.objects.get_or_create(igsid=contact_igsid)
    mid = message.get("mid") or None

    if message.get("is_deleted"):
        # Foydalanuvchi xabarni qaytarib oldi (unsend) — matn va ilovalarni o'chiramiz.
        if mid:
            Message.objects.filter(mid=mid).update(
                text="", attachments=[], raw={}, is_deleted=True
            )
        return 0

    sent_at = _parse_ts(item.get("timestamp"))
    direction = Message.Direction.OUTBOUND if is_echo else Message.Direction.INBOUND
    defaults = {
        "contact": contact,
        "account_id": account_id[:64],
        "direction": direction,
        "text": message.get("text") or "",
        "attachments": message.get("attachments") or [],
        "reply_to_mid": str((message.get("reply_to") or {}).get("mid") or "")[:512],
        "ad_id": str((referral or {}).get("ad_id") or "")[:64],
        "referral": referral,
        "sent_at": sent_at,
        "event": event,
        "raw": item,
    }

    if mid:
        msg, created = Message.objects.get_or_create(mid=mid, defaults=defaults)
    else:
        msg = Message.objects.create(mid=None, **defaults)
        created = True

    if created:
        _touch_contact(contact, sent_at, inbound=not is_echo)
        if not is_echo:
            _apply_referral(contact, referral)
            bitrix_leads.direct_message(contact, msg.text)
    return int(created)


def _handle_comment(event: WebhookEvent, account_id: str, value: dict, at: datetime) -> int:
    """entry[].changes[] dagi bitta izoh (field "comments"): mijozning post ostidagi izohi yoki biznesning unga ochiq
    javobi — o'sha mijozning suhbatiga, Direct xabarlari qatoriga (kind comment / comment_reply). Izoh Direct'ning
    24 soatlik oynasini ochmaydi va sotuvchi unga Direct'da javob bermaydi."""
    cid = str(value.get("id") or "")
    if not cid:
        return 0
    who = value.get("from") if isinstance(value.get("from"), dict) else {}
    from_id, username = _id(who), str(who.get("username") or "")[:64]
    parent = str(value.get("parent_id") or "")
    ours = bool(from_id) and from_id == account_id
    if ours:                                         # biznes javobi: kimning izohiga yozilgan bo'lsa, o'shaning suhbati
        asked = Message.objects.filter(mid=f"c:{parent}").select_related("contact").first() if parent else None
        if asked is None:
            return 0
        contact = asked.contact
    else:
        if not from_id:
            return 0
        contact = (Contact.objects.filter(igsid=from_id).first()
                   or (Contact.objects.filter(username__iexact=username).first() if username else None)
                   or Contact.objects.create(igsid=from_id))
        if username and not contact.username:
            contact.username = username
            contact.save(update_fields=["username"])
    _, created = Message.objects.get_or_create(mid=f"c:{cid}"[:512], defaults={
        "contact": contact, "account_id": account_id[:64],
        "direction": Message.Direction.OUTBOUND if ours else Message.Direction.INBOUND,
        "kind": "comment_reply" if ours else "comment", "text": str(value.get("text") or ""),
        "reply_to_mid": f"c:{parent}"[:512] if parent else "", "sent_at": at, "event": event,
        "raw": {"comment": value},
    })
    if created:
        _touch_contact(contact, at, inbound=False)
    return int(created)


def _lead_later(value: dict, page_id: str) -> None:
    from .leads import receive_later

    leadgen_id, page = str(value.get("leadgen_id") or ""), str(value.get("page_id") or page_id)
    transaction.on_commit(lambda: receive_later(leadgen_id, page))


def process_event(event: WebhookEvent) -> bool:
    """Saqlangan webhook hodisasini qayta ishlaydi. Muvaffaqiyatli bo'lsa True.

    Bir xil hodisani qayta ishlash xavfsiz: xabarlar mid bo'yicha takrorlanmaydi.
    """
    payload = event.payload if isinstance(event.payload, dict) else {}
    try:
        with transaction.atomic():
            created = 0
            for entry in payload.get("entry") or []:
                if not isinstance(entry, dict):
                    continue
                account_id = str(entry.get("id") or "")
                for item in entry.get("messaging") or []:
                    if isinstance(item, dict):
                        created += _handle_messaging(event, account_id, item)
                for change in entry.get("changes") or []:
                    if not isinstance(change, dict) or not isinstance(change.get("value"), dict):
                        continue
                    if change.get("field") == "comments":
                        created += _handle_comment(event, account_id, change["value"], _parse_time(entry.get("time")))
                    elif change.get("field") == "leadgen":    # a lead form filled: read from Meta in the background
                        _lead_later(change["value"], account_id)
    except Exception as exc:  # noqa: BLE001 — hodisani "xato" deb belgilab, Meta'ga baribir 200 qaytaramiz
        logger.exception("Webhook hodisasi #%s qayta ishlanmadi", event.pk)
        event.status = WebhookEvent.Status.FAILED
        event.error = f"{type(exc).__name__}: {exc}"[:2000]
        event.processed_at = timezone.now()
        event.save(update_fields=["status", "error", "processed_at"])
        return False

    event.status = WebhookEvent.Status.PROCESSED
    event.error = ""
    event.processed_at = timezone.now()
    event.save(update_fields=["status", "error", "processed_at"])
    if created:
        logger.info("Webhook hodisasi #%s: %s ta yangi xabar saqlandi", event.pk, created)
    return True


def purge_contact(contact: Contact) -> dict[str, int]:
    """Mijozning barcha ma'lumotlarini o'chiradi (data deletion so'rovi uchun).

    Mijoz, uning xabarlari va uning IGSID'si uchraydigan xom webhook hodisalari o'chiriladi.
    """
    igsid = contact.igsid
    with transaction.atomic():
        messages = contact.messages.count()
        events_qs = WebhookEvent.objects.filter(payload__icontains=igsid)
        events = events_qs.count()
        events_qs.delete()
        contact.delete()
    logger.info("Mijoz ma'lumotlari o'chirildi: %s ta xabar, %s ta hodisa", messages, events)
    return {"messages": messages, "events": events}


def purge_old_events(days: int) -> int:
    """Belgilangan kundan eski xom webhook hodisalarini o'chiradi (xabarlar saqlanib qoladi)."""
    cutoff = timezone.now() - timedelta(days=days)
    deleted, _ = WebhookEvent.objects.filter(received_at__lt=cutoff).delete()
    return deleted
