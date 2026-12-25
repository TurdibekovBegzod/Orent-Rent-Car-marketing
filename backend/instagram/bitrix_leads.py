"""New leads to Bitrix24 (marketing/bitrix.py keeps the connection): each becomes a contact and a deal on the chosen
funnel and stage (the Telegram account's leads on its own pair, when one is saved for it). They come from three places:
a Meta lead form (leads.py), and the conversations on the firm's Telegram account and in Instagram Direct once the
customer has given a phone and their own name (tga_lead.ready: the AI asks for them). Where no AI answers, a phone in a
Direct message is enough (direct_message); and a customer who left a phone and fell silent before the name was learnt
becomes a lead after NAMELESS all the same (late), so none is lost.

A lead is put in a queue (BitrixDeal) only while Bitrix24 is connected, and none from before it was. A timer runs
`push_bitrix` every minute: what is due is sent. A conversation waits until it has been quiet for QUIET (at most
LONGEST), so the deal has what the customer said after the phone too. What fails is tried again, ever more rarely.

A lead makes one deal: its own mark (ORIGIN_ID) is looked for in Bitrix24 before a deal is added. A contact with the
same phone is used as it is. Nothing that is already in Bitrix24 is changed or deleted.

After that the same minute's run follows the conversations' deals:
  - look(): where each deal stands. A manager who moves it out of the column it was opened in has taken the customer:
    the AI answers them no more (held, seller.py) until the deal is closed, deleted or put back;
  - note(): what the customer wrote after the deal was made is added to its history as a comment, once they are quiet.
"""

from __future__ import annotations

import logging
import re
from datetime import timedelta
from typing import Any, Dict, List, Mapping, Optional

from django.db.models import F
from django.utils import timezone
from django.utils.dateparse import parse_datetime

from marketing import bitrix
from marketing.bitrix import BitrixError

from .models import BitrixDeal, Contact, Lead, Message

logger = logging.getLogger(__name__)

QUIET = timedelta(minutes=5)
NAMELESS = timedelta(minutes=30)            # a phone, no name, and silent this long: a lead under the profile's name
LONGEST = timedelta(minutes=20)
TRIES = 12
FOLLOWED = timedelta(days=90)               # a conversation silent this long: its deal is not looked at any more
NO_NEWS = re.compile(r"[\W_]*(?:(?:assalomu? ?alaykum|salom|rahmat|raxmat|katta|ok|okay|xo.?p|xop|ha|yo.?q|yoq|mayli|bo.?ldi|yaxshi|"
                     r"tushunarli|спасибо|хорошо|ок|да|нет|понятно|здравствуйте|рахмат|салом|хоп|хўп|ҳа|йўқ|майли)[\W_]*)*", re.I)
ORIGIN = "rentcar-panel"
# A phone in free text: +998 and the like, or nine digits that start with an Uzbek operator's code (a tax ID does not).
PHONE = re.compile(r"(?<!\d)(?:\+?998[\s().-]*\d{2}|(?:33|50|55|6[1-9]|7[0-9]|8[78]|9[0-57-9]))[\s().-]*\d{3}[\s.-]*\d{2}[\s.-]*\d{2}(?!\d)"
                   r"|\+\d(?:[\s().-]*\d){9,13}(?!\d)")


def phone_in(text: str) -> str:
    m = PHONE.search(text or "")
    return m[0].strip() if m else ""


def _digits(phone: str) -> str:
    """The number with its country code (nine digits are an Uzbek number without it)."""
    d = re.sub(r"\D", "", phone)
    return f"998{d}" if len(d) == 9 else d


APART = re.compile(r"[,;/|\n]+|\s+(?:va|yoki|и|или|and|or)\s+", re.I)


def numbers(phone: str) -> List[str]:
    """The numbers in what was left as a phone, each with its country code: a customer may give two («90 … , 91 …»),
    and written together they are no number at all."""
    found = [m[0] for m in PHONE.finditer(phone or "")] or APART.split(phone or "")
    out: List[str] = []
    for part in found:
        d = _digits(part)
        if len(d) >= 7 and d not in out:
            out.append(d)
    return out


# ------------------------------------------------------------------ the queue

def _since() -> Any:
    data = bitrix.saved()
    return (parse_datetime(str(data.get("connected_at") or "")) or timezone.now()) if data else None


def queue_form(lead: Lead) -> None:
    since = _since()
    if since and lead.created_at >= since:
        BitrixDeal.objects.get_or_create(lead=lead, defaults={"due_at": timezone.now()})


def queue_chat(contact: Contact) -> None:
    """The conversation has a phone: its deal is due once it has gone quiet."""
    if _since() is None:
        return
    now = timezone.now()
    row, new = BitrixDeal.objects.get_or_create(contact=contact, defaults={"due_at": now + QUIET})
    if not new and row.status == BitrixDeal.WAITING and not row.tries:
        BitrixDeal.objects.filter(pk=row.pk, status=BitrixDeal.WAITING).update(
            due_at=min(now + QUIET, row.created_at + LONGEST))


def direct_message(contact: Contact, text: str) -> None:
    """An Instagram customer's new message: a phone in it is kept. It makes them a lead at once only where the AI does
    not answer them; where it does, the lead card decides (tga_lead.ready: the name is asked for first)."""
    from . import seller

    phone = phone_in(text)
    if phone and not contact.phone:
        contact.phone = phone[:32]
        contact.save(update_fields=["phone"])
    if (phone or contact.phone) and (hasattr(contact, "bitrix_deal") or not seller.answers()(contact)):
        queue_chat(contact)


def late() -> int:
    """Customers who left a phone and fell silent before their name was learnt: leads all the same; how many."""
    since = _since()
    if since is None:
        return 0
    n = 0
    for c in Contact.objects.filter(bitrix_deal__isnull=True, last_inbound_at__gte=since,
                                    last_inbound_at__lt=timezone.now() - NAMELESS).exclude(phone="")[:100]:
        row = getattr(c, "tga_card", None)
        if not (((row.data or {}).get("card") or {}) if row else {}).get("lid_emas"):
            queue_chat(c)
            n += 1
    return n


def leads() -> Any:
    """The conversations that became a lead: a deal is made (or due) for them."""
    return Contact.objects.filter(bitrix_deal__isnull=False)


def shown(contacts: List[Contact]) -> Dict[int, Dict[str, Any]]:
    """For the list of conversations: of those that are a lead, {"state": the deal's, "funnel": the funnel it is (or
    will be) in, by name, "funnel_id"}."""
    conn = bitrix.saved()
    by_pk = {c.pk: c for c in contacts}
    out: Dict[int, Dict[str, Any]] = {}
    for d in BitrixDeal.objects.filter(contact__in=contacts):
        where = (d.stage or d.home).split(":")[0]
        if not where and conn:                               # not written yet: where it is to go
            where = str(bitrix.target(conn, by_pk[d.contact_id].channel == Contact.TGA)[0])
        out[d.contact_id] = {"state": d.status, "funnel": bitrix.funnel_name(conn, where) if where else "",
                             "funnel_id": where}
    return out


def retry_failed() -> None:
    BitrixDeal.objects.filter(status=BitrixDeal.FAILED).update(status=BitrixDeal.WAITING, tries=0, due_at=timezone.now())


def counts() -> Dict[str, Any]:
    rows = BitrixDeal.objects
    bad = rows.exclude(error="").exclude(status=BitrixDeal.SENT).order_by("-updated_at").first()
    return {"sent": rows.filter(status=BitrixDeal.SENT).count(), "waiting": rows.filter(status=BitrixDeal.WAITING).count(),
            "failed": rows.filter(status=BitrixDeal.FAILED).count(), "error": bad.error if bad else ""}


# ------------------------------------------------------------------ what is written

def _plain(text: Any, limit: int = 4000) -> str:
    """A customer's words as text: Bitrix24 reads <…> and […] in a comment as formatting."""
    return str(text or "").translate(str.maketrans("<>[]", "()()")).strip()[:limit]


def _lines(pairs: List[tuple]) -> str:
    return "\n".join(f"{k}: {_plain(v, 1500)}" for k, v in pairs if v)


def _from_form(lead: Lead) -> Dict[str, Any]:
    from .leads import NAME_KEYS, PHONE_KEYS

    data = lead.data
    if not isinstance(data, dict):
        raise BitrixError("lidning ma'lumoti ochilmadi")
    name = str(data.get("name") or "")
    answers = [(a.get("label"), a.get("value")) for a in data.get("answers") or []
               if isinstance(a, dict) and a.get("key") not in NAME_KEYS + PHONE_KEYS]
    return {"name": name, "phone": str(data.get("phone") or ""), "email": str(data.get("email") or ""), "im": None,
            "title": f"{name or 'Lid'} — {lead.form_name or 'lid-forma'}",
            "comments": _lines(answers + [("Forma", lead.form_name), ("Kampaniya", lead.campaign_name),
                                          ("Reklama", lead.ad_name), ("Brend", lead.brand), ("Reklama havolasi", lead.link)]),
            "campaign": lead.campaign_name or lead.ad_name, "source": "ad",
            "where": f"Meta lid-forma ({lead.platform or 'meta'})"}


def _card(card: Mapping[str, Any]) -> str:
    """The lead card as a manager reads it in the deal."""
    rows = _lines([("Xulosa", card.get("xulosa")),
                   ("Klass", f"{card.get('klass')} ({(card.get('ball') or {}).get('jami')}/10 ball)"),
                   ("Shoshilinch", card.get("shoshilinch_sababi") if card.get("shoshilinch") else ""),
                   ("Avtomobil", card.get("avtomobil")), ("Byudjet", card.get("byudjet")), ("Ijara muddati", card.get("ijara_muddati")),
                   ("Ijara sanasi", card.get("ijara_sanasi")), ("Olish joyi", card.get("olish_joyi")),
                   ("Hujjatlar", card.get("hujjatlar")), ("Qulay vaqt", card.get("qulay_vaqt"))])
    return rows


def _from_chat(c: Contact) -> Dict[str, Any]:
    tga = c.channel == Contact.TGA
    row = getattr(c, "tga_card", None)
    card = ((row.data or {}).get("card") or {}) if row else {}
    said = list(c.messages.filter(direction=Message.Direction.INBOUND, kind="dm").exclude(text="")
                .order_by("-sent_at", "-pk").values_list("text", flat=True)[:15])[::-1]
    name = str(card.get("ism") or c.name or (f"@{c.username}" if c.username else ""))
    ref = c.source_referral if isinstance(c.source_referral, dict) else {}
    ads = ref.get("ads_context_data") if isinstance(ref.get("ads_context_data"), dict) else {}
    ad = str(ads.get("ad_title") or c.source_ad_id or "")
    from_ad = not tga and bool(c.source_ad_id or str(ref.get("source") or "").upper() == "ADS")
    where = "Telegram akkaunt" if tga else "Instagram Direct"
    if card:
        comments = _card(card)
    else:
        comments = "Mijoz yozgani:\n" + _plain("\n".join(said))
    if not card.get("ism"):
        comments += "\nIsm-familiyasini o'zi aytmagan: profildagi nom yozildi."
    if c.username:
        comments += f"\n{where}: @{_plain(c.username)}"
    if ad:
        comments += f"\nReklama: {_plain(ad, 300)}"
    title = " — ".join(x for x in (name or "Mijoz", str(card.get("avtomobil") or where)) if x)
    return {"name": name, "phone": str(card.get("telefon") or c.phone), "email": "",
            "im": {"VALUE": c.username, "VALUE_TYPE": "TELEGRAM" if tga else "INSTAGRAM"} if c.username else None,
            "title": f"{'SHOSHILINCH: ' if card.get('shoshilinch') else ''}{title}", "comments": comments, "campaign": ad,
            "source": "telegram" if tga else "ad" if from_ad else "instagram",       # an ad brought them: the ads' source
            "where": f"{where} (reklamadan)" if from_ad else where}


# By name, never by id: a portal renames the sources it was made with (the firm's WEBFORM is called «Telegram»).
SOURCES = {"ad": ("target", "reklam", "реклам", "advert", "lid-forma", "crm-forma", "crm-форма"),
           "instagram": ("instagram", "инстаграм"), "telegram": ("telegram", "телеграм")}


def _source(hook: str, what: str) -> str:
    """The portal's own source that fits ("" when it has none: a deal is made without it)."""
    try:
        got = bitrix._call(hook, "crm.status.list", {"filter": {"ENTITY_ID": "SOURCE"}})
    except BitrixError as exc:
        if exc.unreachable:
            raise
        return ""
    have = [(str(x.get("STATUS_ID") or ""), str(x.get("NAME") or "").lower()) for x in got or [] if isinstance(x, dict)]
    return next((i for word in SOURCES[what] for i, name in have if word in name), "")


def _contact(hook: str, d: Mapping[str, Any]) -> int:
    """The contact with this phone (any of them, when two were left) as it is, or a new one with each number its own."""
    phones = numbers(d["phone"])
    if phones:
        values = [v for p in phones
                  for v in [f"+{p}", p] + ([p[3:]] if p.startswith("998") and len(p) == 12 else [])]
        got = bitrix._call(hook, "crm.duplicate.findbycomm", {"entity_type": "CONTACT", "type": "PHONE", "values": values})
        found = (got.get("CONTACT") if isinstance(got, dict) else None) or []
        if found:
            return min(int(x) for x in found)
    fields: Dict[str, Any] = {"NAME": _plain(d["name"], 100) or "Mijoz", "OPENED": "Y",
                              "SOURCE_DESCRIPTION": d["where"]}
    if phones:
        fields["PHONE"] = [{"VALUE": f"+{p}" if len(p) >= 10 else p, "VALUE_TYPE": "MOBILE"} for p in phones]
    if d["email"]:
        fields["EMAIL"] = [{"VALUE": d["email"], "VALUE_TYPE": "WORK"}]
    if d["im"]:
        fields["IM"] = [d["im"]]
    return int(bitrix._call(hook, "crm.contact.add", {"fields": fields}))


def _column(row: BitrixDeal, conn: Mapping[str, Any]) -> tuple:
    """(the funnel, the stage) this lead's deal is opened on."""
    return bitrix.target(conn, bool(row.contact_id) and row.contact.channel == Contact.TGA)


def send(row: BitrixDeal, conn: Mapping[str, Any]) -> int:
    """The lead's deal in Bitrix24: its id."""
    hook, origin = str(conn["webhook_url"]), f"form-{row.lead_id}" if row.lead_id else f"chat-{row.contact_id}"
    there = bitrix._call(hook, "crm.deal.list", {"filter": {"=ORIGINATOR_ID": ORIGIN, "=ORIGIN_ID": origin},
                                                 "select": ["ID", "ORIGINATOR_ID", "ORIGIN_ID"]})
    for x in there if isinstance(there, list) else []:       # looked at again here: a filter it did not know is ignored
        if x.get("ORIGINATOR_ID") == ORIGIN and x.get("ORIGIN_ID") == origin:
            return int(x["ID"])
    d = _from_form(row.lead) if row.lead_id else _from_chat(row.contact)
    category, stage = _column(row, conn)
    fields = {"TITLE": _plain(d["title"], 200), "CATEGORY_ID": category, "STAGE_ID": stage,
              "CONTACT_ID": _contact(hook, d), "COMMENTS": d["comments"], "OPENED": "Y", "SOURCE_DESCRIPTION": d["where"],
              "ORIGINATOR_ID": ORIGIN, "ORIGIN_ID": origin}
    source = _source(hook, d["source"])
    if source:
        fields["SOURCE_ID"] = source
    if d["campaign"]:
        fields["UTM_CAMPAIGN"] = _plain(d["campaign"], 200)
    deal = int(bitrix._call(hook, "crm.deal.add", {"fields": fields}))
    try:            # the same words in the deal's history, where the managers read: a funnel's card may not show Comments
        bitrix._call(hook, "crm.timeline.comment.add", {
            "fields": {"ENTITY_ID": deal, "ENTITY_TYPE": "deal", "COMMENT": d["comments"]}})
    except BitrixError as exc:                           # the deal is made all the same: its Comments field has them
        logger.warning("Bitrix24: bitim #%s tarixiga izoh yozilmadi: %s", deal, exc)
    return deal


def push(limit: int = 30) -> int:
    """Everything due, oldest first; how many were sent."""
    conn = bitrix.saved()
    if conn is None:
        return 0
    sent = 0
    for row in BitrixDeal.objects.select_related("lead", "contact").filter(
            status=BitrixDeal.WAITING, due_at__lte=timezone.now()).order_by("due_at")[:limit]:
        try:
            if row.contact_id:                               # before it is read: a later message is a note's
                row.noted_upto = _inbound(row.contact).order_by("-pk").values_list("pk", flat=True).first() or 0
                row.home = row.stage = "{}:{}".format(*_column(row, conn))
            deal: Optional[int] = send(row, conn)
            row.status, row.deal_id, row.error, row.sent_at = BitrixDeal.SENT, deal, "", timezone.now()
            sent += 1
        except Exception as exc:  # noqa: BLE001 — one lead's fault does not stop the others; kept, shown, tried again
            if not isinstance(exc, BitrixError):
                logger.exception("Bitrix24: lid #%s", row.pk)
            row.tries += 1
            row.error = (str(exc) if isinstance(exc, BitrixError) else type(exc).__name__)[:300]
            row.status = BitrixDeal.FAILED if row.tries >= TRIES else BitrixDeal.WAITING
            row.due_at = timezone.now() + timedelta(minutes=min(2 ** row.tries, 240))
            logger.warning("Bitrix24'ga yozilmadi (#%s, %s-urinish): %s", row.pk, row.tries, row.error)
        row.save()
        if row.status != BitrixDeal.SENT and "did not answer" in row.error:
            break                                            # the portal is down: the rest wait for the next minute
    return sent


# ------------------------------------------------------------------ the deal after it is made

def _inbound(c: Contact) -> Any:
    return c.messages.filter(direction=Message.Direction.INBOUND, kind="dm", is_deleted=False)


def held() -> Any:
    """The deals a manager works on: moved out of the column they were opened in, and not closed."""
    return BitrixDeal.objects.filter(status=BitrixDeal.SENT, contact__isnull=False, closed=False).exclude(
        stage="").exclude(home="").exclude(stage=F("home"))


def look(contacts: Optional[List[Contact]] = None) -> None:
    """Where the conversations' deals (or these customers' alone) stand in Bitrix24 now."""
    conn = bitrix.saved()
    if conn is None:
        return
    rows = list(BitrixDeal.objects.select_related("contact").filter(
        status=BitrixDeal.SENT, deal_id__isnull=False, contact__last_message_at__gt=timezone.now() - FOLLOWED)
        .filter(**({"contact__in": contacts} if contacts else {})).order_by("-contact__last_message_at")[:500])
    for i in range(0, len(rows), 50):
        part = {row.deal_id: row for row in rows[i:i + 50]}
        got = bitrix._call(str(conn["webhook_url"]), "crm.deal.list", {
            "filter": {"@ID": list(part)}, "select": ["ID", "CATEGORY_ID", "STAGE_ID", "CLOSED", "MOVED_TIME"]},
            **({"timeout": 5} if contacts else {}))           # the customer waits: the bridge gives the panel 15 s
        if not isinstance(got, list):
            raise BitrixError("bitimlar o'qilmadi")
        there = {int(x["ID"]): x for x in got if isinstance(x, dict) and x.get("ID")}
        for deal, row in part.items():
            x = there.get(deal)                              # not there: deleted, nobody works on it
            stage = f"{x.get('CATEGORY_ID') or 0}:{x.get('STAGE_ID')}" if x else row.stage
            closed = x is None or x.get("CLOSED") == "Y"
            if (stage, closed) == (row.stage, row.closed):
                continue
            was = held().filter(pk=row.pk).exists()
            BitrixDeal.objects.filter(pk=row.pk).update(stage=stage, closed=closed)
            now = held().filter(pk=row.pk).exists()
            if was and not now:                              # what was written to the manager is not answered afterwards;
                moved = parse_datetime(str((x or {}).get("MOVED_TIME") or "")) or timezone.now() - timedelta(seconds=90)
                last = _inbound(row.contact).filter(sent_at__lte=moved).order_by("-pk").first()
                if last and last.pk > (row.contact.bot_upto or 0):       # what came after the move is
                    Contact.objects.filter(pk=row.contact_id).update(bot_upto=last.pk)
            if was != now:
                logger.info("Bitim #%s: mijoz #%s ga %s", deal, row.contact_id, "menejer javob beradi" if now else "yana AI javob beradi")


def look_now(*contacts: Contact) -> None:
    """These customers' deals, right before they are answered. Bitrix24 silent: as last known."""
    if not contacts:
        return
    try:
        look(list(contacts))
    except BitrixError as exc:
        logger.warning("Bitrix24 (mijozlar %s): %s", [c.pk for c in contacts], exc)


def note(limit: int = 30) -> int:
    """New words of the customers whose deals are made, written into the deals' history; how many comments."""
    conn = bitrix.saved()
    if conn is None:
        return 0
    now, written = timezone.now(), 0
    rows = BitrixDeal.objects.select_related("contact").filter(
        status=BitrixDeal.SENT, deal_id__isnull=False, noted_upto__isnull=False,
        contact__last_inbound_at__gt=now - FOLLOWED).order_by("-contact__last_inbound_at")[:500]
    for row in rows:
        new = list(_inbound(row.contact).filter(pk__gt=row.noted_upto).order_by("sent_at", "pk")[:50])
        if not new or (now - new[-1].sent_at < QUIET and now - new[0].sent_at < LONGEST):
            continue
        said = [m.text.strip() or ("(rasm yoki fayl: panelda)" if _has_file(m) else "") for m in new]
        if not all(NO_NEWS.fullmatch(x) for x in said):
            text = "Mijoz yangi yozdi:\n" + _plain("\n".join(x for x in said if x), 3000)
            card = getattr(row.contact, "tga_card", None)
            data = ((card.data or {}).get("card") or {}) if card and card.updated_at >= new[-1].created_at else {}
            if data:                                         # read again since: the card as it is now
                text += "\n\nLid kartasi hozir:\n" + _card(data)
            bitrix._call(str(conn["webhook_url"]), "crm.timeline.comment.add", {
                "fields": {"ENTITY_ID": row.deal_id, "ENTITY_TYPE": "deal", "COMMENT": text}})
            written += 1
        BitrixDeal.objects.filter(pk=row.pk).update(noted_upto=max(m.pk for m in new))
        if written >= limit:
            break
    return written


def _has_file(m: Message) -> bool:
    return any(isinstance(a, dict) and a.get("type") != "template" for a in m.attachments or [])


def follow() -> int:
    """look() and note(), each on its own: one's fault is logged and does not stop the other."""
    done = 0
    for do in (look, note):
        try:
            done = do() or 0
        except BitrixError as exc:
            logger.warning("Bitrix24 (%s): %s", do.__name__, exc)
    return done
