"""Marketing → Messages (the panel's /api/seller/*): the Instagram Direct conversations the webhook keeps (Contact,
Message), and those of the firm's own Telegram account (channel "tga", handed over by Hermes' support bridge:
tga.py) — nothing made up. A reply to a Telegram customer waits in the bridge's outbox and is sent from the account.

Read: the overview (who waits for an answer), the conversation list, one conversation, a message's file. Written:
a reply to a customer — words, or a picture, video, audio or PDF (files.py) — sent through Meta with the brand's own
token (Marketing → Connections → Brands), only inside Instagram's 24-hour window, as Meta allows. The seller's switches — Instagram's answer, the wait, test mode and its
testers — are kept here (seller.py); its answers are Hermes' support profile's (ig_ai.py, tga.py). A conversation shows
whether the seller is silent in it — staff wrote there less than half an hour ago — and that silence can be ended at
once («Back to the seller»: release; seller.py). Orders, taking a chat for good, stages and the lead bot are not on
this server: their switches answer that plainly instead of pretending.
"""

from __future__ import annotations

import json
import logging
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta
from typing import Any, Dict, Iterable, List, Mapping, Optional, Tuple

from django.conf import settings
from django.db import close_old_connections
from django.db.models import Q
from django.http import HttpRequest, HttpResponse, HttpResponseRedirect, JsonResponse
from django.shortcuts import get_object_or_404
from django.utils import timezone
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_GET, require_POST

from marketing import graph
from marketing.checks import MAIN, brands
from marketing.meta_app import setting
from marketing.brands import BrandError
from marketing.views import _body, _lang, _refuse, settings_env, staff_only

from . import bitrix_leads, files, ig_ai, leads, seller, tga, tga_lead
from .models import Contact, Lead, Message, WebhookEvent

logger = logging.getLogger(__name__)

CHANNELS = ("tg", "tga", "ig", "amo")
WINDOW = timedelta(hours=24)                # Meta lets a business answer within a day of the customer's last message
PAGE = 50                                   # messages a conversation shows at a time
LIST = 300                                  # conversations in the list
MAX_TEXT = 1000                             # Instagram's limit for one Direct message
ASK_AGAIN = timedelta(days=1)               # a customer's @username and name are asked of Meta at most once a day
ASK_AT_ONCE = 20                            # customers the list asks Meta of at a time (in the background)


def _ms(dt: Optional[datetime]) -> Optional[int]:
    return int(dt.timestamp() * 1000) if dt else None


def _by_account(env: Mapping[str, str]) -> Dict[str, Tuple[str, Dict[str, str]]]:
    """{Instagram account id: (brand key, its settings)} of the brands saved on Connections."""
    return {b["ig_user_id"]: (k, b) for k, b in brands(env).items() if b.get("ig_user_id")}


def _brand_of(contact: Contact, last: Optional[Message], accounts: Mapping[str, Tuple[str, Dict[str, str]]],
              env: Mapping[str, str]) -> Tuple[str, Dict[str, str]]:
    """The brand a customer wrote to: by the account of their messages, else the only brand there is (a Telegram
    account customer: the firm's only brand too)."""
    account = last.account_id if last else ""
    if account in accounts:
        return accounts[account]
    every = brands(env)
    if len(every) == 1:
        return next(iter(every.items()))
    return "", {}


def _source(c: Contact) -> str:
    """Where the customer came from, as the page words it: an ad ("ad:<id> · <title>") or "organic"."""
    if not c.source_ad_id:
        return "organic"
    ref = c.source_referral or {}
    title = str((ref.get("ads_context_data") or {}).get("ad_title") or "").strip()
    return f"ad:{c.source_ad_id}" + (f" · {title}" if title else "")


def _author(m: Message) -> str:
    if m.direction == Message.Direction.INBOUND:
        return "customer"
    if (m.raw or {}).get("bot"):
        return "bot"                                 # the seller's answer (seller.py)
    return "staff" if (m.raw or {}).get("panel") else "staff_app"   # from this page, else from Instagram's own app


def _media(m: Message) -> List[Dict[str, str]]:
    return files.media(m)


ATTACHED = {"uz": {"photo": "🖼 Rasm", "sticker": "🖼 Stiker", "video": "🎥 Video", "audio": "🎤 Ovozli xabar",
                   "file": "📎 Fayl"},
            "en": {"photo": "🖼 Picture", "sticker": "🖼 Sticker", "video": "🎥 Video", "audio": "🎤 Voice message",
                   "file": "📎 File"}}


def _attached(m: Message, lang: str) -> str:
    """A message with no words as the list shows it: what it carries."""
    kinds = _media(m)
    if not kinds:
        return ""
    names = ATTACHED["en" if lang == "en" else "uz"]
    return names.get(kinds[0]["kind"], names["file"]) + (f" ×{len(kinds)}" if len(kinds) > 1 else "")


def _removed(lang: str) -> str:
    return "The customer removed this message" if lang == "en" else "Mijoz bu xabarni o'chirib yubordi"


def _line(m: Message, lang: str) -> Dict[str, Any]:
    return {"id": m.pk, "dir": "in" if m.direction == Message.Direction.INBOUND else "out", "author": _author(m),
            "kind": m.kind or "dm", "text": _removed(lang) if m.is_deleted else m.text, "staff": (m.raw or {}).get("panel"),
            "error": m.error or None, "at": _ms(m.sent_at), "media": [] if m.is_deleted else _media(m)}


def _waiting(c: Contact, last: Optional[Message]) -> Optional[int]:
    return _ms(last.sent_at) if last and last.direction == Message.Direction.INBOUND else None


def _shown(c: Contact) -> Tuple[str, str]:
    """(name, handle) as the page shows a customer: their Instagram name and under it @username; with no name, the
    @username alone as the name. Neither known yet: the page says «Instagram customer»."""
    handle = f"@{c.username}" if c.username else ""
    return (c.name or handle, handle if c.name else "")


def _item(c: Contact, last: Optional[Message], brand: str, lang: str, ai_on: bool = False,
          lead: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
    name, handle = _shown(c)
    text = "" if not last else _removed(lang) if last.is_deleted else (last.text or _attached(last, lang))
    return {"id": c.pk, "channel": c.channel or "ig", "brand": brand, "name": name,
            "handle": handle, "source": _source(c), "last_text": text[:300],
            "last_author": _author(last) if last else "customer", "last_dir": "in" if not last or
            last.direction == Message.Direction.INBOUND else "out", "last_error": None,
            "last_kind": (last.kind or "dm") if last else "dm",
            "last_at": _ms(last.sent_at if last else c.first_seen_at), "waiting_since": _waiting(c, last),
            **seller.pause(c), "orders": 0, "leads": int(bool(lead)),
            "lead": lead, "handoffs": 0, "stage": None, "heat": c.heat or None, "ai_on": ai_on}


def _last(c: Contact) -> Optional[Message]:
    """The conversation's last message that reached it (one Meta refused is not)."""
    return c.messages.filter(error="").order_by("-sent_at", "-pk").first()


def _waiting_count(channel: str = Contact.IG) -> int:
    """Customers of a channel whose last message is theirs: they wait for an answer."""
    n = 0
    for c in Contact.objects.filter(last_message_at__isnull=False, channel=channel).only("pk"):
        last = c.messages.filter(error="").order_by("-sent_at", "-pk").only("direction").first()
        n += bool(last and last.direction == Message.Direction.INBOUND)
    return n


def _health(env: Mapping[str, str]) -> Dict[str, Any]:
    every = brands(env)
    ig = [b for b in every.values() if b.get("ig_user_id")]
    keys = [k for k in ("META_APP_SECRET", "META_VERIFY_TOKEN") if not setting(k)]
    last = WebhookEvent.objects.order_by("-received_at").values_list("received_at", flat=True).first()
    if keys:
        instagram = {"state": "bad", "code": "ig_keys_missing", "detail": ", ".join(keys), "keys": keys}
    elif not ig:
        instagram = {"state": "bad", "code": "ig_no_account"}
    elif not last:
        instagram = {"state": "warn", "code": "ig_waiting", "account": ig[0].get("instagram", "")}
    else:
        instagram = ig_ai.health() or {"state": "ok", "code": "ig_ok", "account": ig[0].get("instagram", "")}
    return {"telegram": {"state": "off", "code": "tg_off"}, "telegram_account": tga.health(), "instagram": instagram}


# ------------------------------------------------------------------ read

@never_cache
@require_GET
@staff_only
def overview(request: HttpRequest) -> JsonResponse:
    env = settings_env()
    every = brands(env)
    company = next((b.get("name") for b in every.values() if b.get("name")), "") or "Orient Rent Car"
    st = seller.state()
    return JsonResponse({"now": _ms(timezone.now()), "tz": settings.TIME_ZONE, "company": company, "live": not st.testing,
                         "testing": seller.testing(st), "pause_minutes": int(seller.PAUSE.total_seconds() // 60),
                         "health": _health(env), "ai": seller.ai(st),
                         "orders_open": {"lead": Lead.objects.filter(status=Lead.Status.NEW).count()},
                         "waiting": {"ig": _waiting_count(), "tga": _waiting_count(Contact.TGA)}, "kinds": []})


@never_cache
@require_GET
@staff_only
def conversations(request: HttpRequest) -> JsonResponse:
    env = settings_env()
    accounts = _by_account(env)
    found = Contact.objects.filter(messages__isnull=False)
    q = str(request.GET.get("q") or "").strip()[:80]
    if len(q) >= 2:
        found = found.filter(Q(username__icontains=q.lstrip("@")) | Q(name__icontains=q) | Q(phone__icontains=q)
                             | Q(messages__text__icontains=q))
    items = []
    unknown = []                                    # no @username yet: asked of Meta in the background
    stale = timezone.now() - ASK_AGAIN
    gets = seller.answers()                         # whom the seller answers: the page shows «the seller is writing»
    rows = list(found.distinct().order_by("-last_message_at", "-pk")[:LIST])
    lead_of = bitrix_leads.shown(rows)              # which of them became a lead, and the funnel its deal is in
    for c in rows:
        last = _last(c)
        _, b = _brand_of(c, last, accounts, env)
        items.append(_item(c, last, b.get("name", ""), _lang(request), gets(c), lead_of.get(c.pk)))
        if c.channel == Contact.IG and not c.username and (c.profile_at is None or c.profile_at < stale):
            unknown.append(c.pk)
    fill_later(unknown[:ASK_AT_ONCE])
    listed = [{"key": f"ig:{b.get('name') or k}", "channel": "ig", "brand": b.get("name") or k,
               "username": b.get("instagram", "")} for k, b in brands(env).items() if b.get("ig_user_id")]
    if tga.health()["state"] != "off":
        account = seller.state().tga_account or {}
        listed.append({"key": "tga", "channel": "tga", "brand": account.get("name") or "Telegram",
                       "username": account.get("username") or ""})
    return JsonResponse({"items": items, "ai": seller.ai(), "now": _ms(timezone.now()), "accounts": listed})


@never_cache
@require_GET
@staff_only
def conversation(request: HttpRequest, pk: int) -> JsonResponse:
    env = settings_env()
    c = get_object_or_404(Contact, pk=pk)
    try:
        pages = max(1, min(int(request.GET.get("pages") or 1), 40))
    except ValueError:
        pages = 1
    total = c.messages.count()
    lines = list(c.messages.order_by("-sent_at", "-pk")[:PAGE * pages])[::-1]
    last = lines[-1] if lines else None
    _, b = _brand_of(c, last, _by_account(env), env)
    now = timezone.now()
    if c.channel == Contact.IG and not c.username:
        fill_later([c.pk])
    files.learn_later(lines)                        # a forwarded video, a post …: its kind learnt from its link
    st = seller.state()
    name, handle = _shown(c)
    on_tg = c.channel == Contact.TGA
    customer = {"id": c.pk, "channel": c.channel or "ig", "brand": b.get("name", ""),
                "ref": c.igsid.split(":", 1)[1] if on_tg else c.igsid, "name": name,
                "username": c.username, "handle": handle, "source": _source(c),
                "created_at": _ms(c.first_seen_at), "phone": c.phone, **seller.pause(c, now),
                "missed": 0, "last_in": _ms(c.last_inbound_at),
                "window_open": on_tg or bool(c.last_inbound_at and now - c.last_inbound_at < WINDOW), "stage": None,
                "heat": c.heat or None, "stage_by": None, "stage_at": None, "orders": [], "demand": [],
                "ai_on": seller.answers(st)(c), "ai_writing": ig_ai.writing(c, last), "ai_deal": bitrix_leads.held().filter(contact=c).exists(),
                "ai_test": seller.in_test(c, st), "ai_skip": seller.skipped(c), "ai_wait": st.wait_seconds}
    return JsonResponse({"customer": customer, "messages": [_line(m, _lang(request)) for m in lines], "events": [], "total": total,
                         "more": total > len(lines), "now": _ms(now)})


@never_cache
@require_GET
@staff_only
def media(request: HttpRequest, pk: int, n: int) -> HttpResponse:
    """A message's picture: Instagram keeps it, the page is sent on to Instagram's own address for it."""
    m = get_object_or_404(Message, pk=pk, is_deleted=False)
    items = [a for a in (m.attachments or []) if isinstance(a, dict)]
    if n < 0 or n >= len(items):
        return HttpResponse(status=404)
    url = str((items[n].get("payload") or {}).get("url") or "")
    if not url.startswith("https://"):
        return HttpResponse(status=404)
    return HttpResponseRedirect(url)


@never_cache
@require_GET
@staff_only
def post(request: HttpRequest, pk: int) -> HttpResponse:
    """The post a comment is under, on Instagram: its address asked of Meta once (with the brand's token) and kept."""
    m = get_object_or_404(Message, pk=pk, kind__in=("comment", "comment_reply"))
    raw = dict(m.raw or {})
    link = str(raw.get("permalink") or "")
    if not link:
        media_id = str(((raw.get("comment") or {}).get("media") or {}).get("id") or "")
        env = settings_env()
        _, b = _brand_of(m.contact, m, _by_account(env), env)
        token = str(env.get((b or {}).get("ig_token") or MAIN) or "")
        if not (media_id and token):
            return HttpResponse(status=404)
        try:
            link = str(graph.call("GET", media_id, token, env, fields="permalink").get("permalink") or "")
        except graph.MetaError as exc:
            logger.info("Izoh #%s posti topilmadi: %s", m.pk, str(exc)[:200])
            return HttpResponse(status=404)
        if link.startswith("https://"):
            raw["permalink"] = link
            Message.objects.filter(pk=m.pk).update(raw=raw)
    if not link.startswith("https://www.instagram.com/"):
        return HttpResponse(status=404)
    return HttpResponseRedirect(link)


@never_cache
@require_GET
@staff_only
def orders(request: HttpRequest) -> JsonResponse:
    """The Leads tab: Meta lead forms' entries (leads.py; orders are not on this server). Opening it pulls the forms'
    newest leads from Meta in the background, for its next look."""
    kind = str(request.GET.get("kind") or "lead")
    status, brand = str(request.GET.get("status") or "all"), str(request.GET.get("brand") or "")
    if kind != "lead":
        return JsonResponse({"kind": kind, "status": status, "counts": {}, "items": [], "by_status": {}, "brand": "",
                             "brands": []})
    leads.sync_later()
    every = list(Lead.objects.order_by("-created_at", "-pk")[:2000])
    by_brand: Dict[str, int] = {}
    for x in every:
        by_brand[x.brand or "-"] = by_brand.get(x.brand or "-", 0) + 1
    shown = [x for x in every if not brand or (x.brand or "-") == brand]
    by_status: Dict[str, int] = {}
    for x in shown:
        by_status[x.status] = by_status.get(x.status, 0) + 1
    if status in leads.STATUSES:
        shown = [x for x in shown if x.status == status]
    return JsonResponse({"kind": "lead", "status": status, "counts": {"lead": len(every)},
                         "items": [leads.row(x) for x in shown], "by_status": by_status, "brand": brand,
                         "brands": [{"brand": k, "n": n} for k, n in sorted(by_brand.items())]})


@never_cache
@require_POST
@staff_only
def order_status(request: HttpRequest, pk: int) -> JsonResponse:
    """A lead's status, as staff work on it: new, in_progress, done or cancelled."""
    lead = get_object_or_404(Lead, pk=pk)
    status = str(_body(request).get("status") or "")
    if status not in leads.STATUSES:
        return _refuse(request, 400, "status", "Holat noto'g'ri.", "Unknown status.")
    lead.status, lead.handled_by, lead.handled_at = status, request.user.get_username(), timezone.now()
    lead.save(update_fields=["status", "handled_by", "handled_at"])
    return JsonResponse({"ok": True, "status": status})


@never_cache
@require_GET
@staff_only
def lead_notify(request: HttpRequest) -> JsonResponse:
    """The Telegram account the firm's bot tells of new leads and urgent customers (tga_lead.notify_*)."""
    return JsonResponse(tga_lead.notify_page())


# ------------------------------------------------------------------ write

def _done(code: str, detail: str = "", status: int = 200) -> JsonResponse:
    return JsonResponse({"ok": False, "code": code, "detail": detail[:300]}, status=status)


def _page_token(env: Mapping[str, str], b: Mapping[str, str], token: str) -> Tuple[str, str]:
    """(the brand's page id, the page's own token) for a Facebook token. LookupError ig_no_page: none."""
    page_id = b.get("page_id") or ""
    if not page_id:
        raise LookupError("ig_no_page")
    page_token = str(graph.call("GET", page_id, token, env, fields="access_token").get("access_token") or "")
    if not page_token:
        raise LookupError("ig_no_page")
    return page_id, page_token


def deliver(env: Mapping[str, str], b: Mapping[str, str], igsid: str, text: str = "",
            attachment: Optional[Mapping[str, Any]] = None) -> str:
    """Send `text` (or a file: {type, payload: {url}}) to the customer through Meta; Meta's message id. Raises
    graph.MetaError (Meta's words) or LookupError (what the brand lacks: ig_no_token, ig_no_page)."""
    token = str(env.get(b.get("ig_token") or MAIN) or "")
    if not token:
        raise LookupError("ig_no_token")
    recipient, message = {"id": igsid}, ({"attachment": dict(attachment)} if attachment else {"text": text})
    if token.startswith("IG"):                       # an Instagram-login token: Instagram's own address
        got = graph.call("POST", f"{b['ig_user_id']}/messages", token, env, recipient=recipient, message=message)
    else:                                            # a Facebook one: through the brand's page, with the page's token
        page_id, page_token = _page_token(env, b, token)
        got = graph.call("POST", f"{page_id}/messages", page_token, env, recipient=recipient, message=message,
                         messaging_type="RESPONSE")
    return str(got.get("message_id") or "")


# ------------------------------------------------------------------ who the customer is

_profiles = ThreadPoolExecutor(max_workers=2, thread_name_prefix="ig-profile")


def _claim(pk: int) -> bool:
    """This customer's profile is to be asked now (by this worker alone): no @username yet, not asked in a day."""
    now = timezone.now()
    return bool(Contact.objects.filter(pk=pk, username="")
                .filter(Q(profile_at__isnull=True) | Q(profile_at__lt=now - ASK_AGAIN)).update(profile_at=now))


def fill_profile(pk: int) -> bool:
    """The customer's @username and name asked of Meta (the User Profile API, only reading) with the token of the
    brand they wrote to, and kept. False: not asked (has one, asked lately, no brand or token) or Meta refused."""
    if not _claim(pk):
        return False
    c = Contact.objects.get(pk=pk)
    env = settings_env()
    _, b = _brand_of(c, _last(c), _by_account(env), env)
    token = str(env.get(b.get("ig_token") or MAIN) or "") if b else ""
    if not token:
        return False
    try:
        if not token.startswith("IG"):               # a Facebook token: the profile is read with the page's token
            token = _page_token(env, b, token)[1]
        got = graph.call("GET", c.igsid, token, env, fields="name,username")
    except (graph.MetaError, LookupError) as exc:
        logger.warning("Instagram mijoz #%s profili olinmadi: %s", pk, str(exc)[:200])
        return False
    username = str(got.get("username") or "").strip().lstrip("@")[:64]
    name = str(got.get("name") or "").strip()[:128]
    if not username and not name:
        return False
    fields = {"username": username} if username else {}
    if name and not c.name:
        fields["name"] = name
    Contact.objects.filter(pk=pk).update(**fields)
    return True


def _fill_quietly(pk: int) -> None:
    close_old_connections()
    try:
        fill_profile(pk)
    except Exception:  # noqa: BLE001 — a background lookup's failure is logged only
        logger.exception("Instagram mijoz #%s profili olinmadi", pk)
    finally:
        close_old_connections()


def fill_later(pks: Iterable[int]) -> None:
    """These customers' profiles asked of Meta in the background (the page and the webhook do not wait). Never in the
    tests (settings.IG_BACKGROUND)."""
    if not getattr(settings, "IG_BACKGROUND", True):
        return
    for pk in pks:
        _profiles.submit(_fill_quietly, pk)


@never_cache
@require_POST
@staff_only
def send(request: HttpRequest, pk: int) -> JsonResponse:
    c = get_object_or_404(Contact, pk=pk)
    try:
        body = json.loads(request.body or b"{}")
    except ValueError:
        body = {}
    text = str((body or {}).get("text") or "").strip()
    if not text:
        return _done("empty", status=400)
    if c.channel == Contact.TGA:                    # sent from the firm's Telegram account by its bridge (tga.py)
        if len(text) > tga.MAX_TEXT:
            return _done("tga_too_long", status=400)
        if tga.health()["state"] != "ok":
            return _done("tga_unreachable", tga.health().get("detail", ""))
        tga.queue(c, text, request.user.get_username())
        logger.info("Telegram akkaunt javobi navbatga qo'yildi: mijoz #%s (%s)", c.pk, request.user.get_username())
        return JsonResponse({"ok": True})
    if len(text) > MAX_TEXT:
        return _done("ig_too_long", status=400)
    ready = _ready(c)
    if isinstance(ready, JsonResponse):
        return ready
    env, b = ready
    try:
        mid = deliver(env, b, c.igsid, text)
    except (LookupError, graph.MetaError) as exc:
        return _failed(c, exc)
    _sent(c, b, mid, request.user.get_username(), text=text)
    logger.info("Direct javobi yuborildi: mijoz #%s (%s)", c.pk, request.user.get_username())
    return JsonResponse({"ok": True})


def _ready(c: Contact):
    """(settings, the brand) to answer this customer with now, or why not (the page's answer)."""
    if not c.last_inbound_at or timezone.now() - c.last_inbound_at >= WINDOW:
        return _done("ig_window")
    env = settings_env()
    _, b = _brand_of(c, _last(c), _by_account(env), env)
    if not b or not b.get("ig_user_id"):
        return _done("ig_no_account")
    return env, b


def _failed(c: Contact, exc: Exception) -> JsonResponse:
    if isinstance(exc, LookupError):
        return _done(str(exc))
    said = str(exc)
    logger.warning("Direct javobi yuborilmadi (mijoz #%s): %s", c.pk, said[:200])
    return _done("ig_unreachable" if "did not answer" in said else "ig_refused", said)


def _sent(c: Contact, b: Mapping[str, str], mid: str, by: str, text: str = "",
          attachments: Optional[List[Dict[str, Any]]] = None) -> None:
    """What staff sent, kept in the conversation (Meta's echo of it may have come first: then it is marked theirs)."""
    now = timezone.now()
    fields = {"contact": c, "account_id": str(b["ig_user_id"])[:64], "direction": Message.Direction.OUTBOUND,
              "text": text, "attachments": attachments or [], "sent_at": now, "raw": {"panel": by}}
    if mid:
        m, made = Message.objects.get_or_create(mid=mid, defaults=fields)
        if not made:
            m.raw = {**(m.raw or {}), "panel": by}
            if attachments and not m.attachments:
                m.attachments = attachments
            m.save(update_fields=["raw", "attachments"])
    else:
        Message.objects.create(mid=None, **fields)
    if not c.last_message_at or now > c.last_message_at:
        Contact.objects.filter(pk=c.pk).update(last_message_at=now)


@never_cache
@require_POST
@staff_only
def send_file(request: HttpRequest, pk: int) -> JsonResponse:
    """A picture, video, audio or PDF to the customer: the file's bytes are the request's body (?name=&type=)."""
    c = get_object_or_404(Contact, pk=pk)
    if c.channel == Contact.TGA:
        return _done("tga_file", status=409)        # files from this page to Telegram: not yet — words only
    data = request.read(files.MAX_FILE + 1)
    if not data:
        return _done("empty", status=400)
    if len(data) > files.MAX_FILE:
        return _done("file_big", status=400)
    name = str(request.GET.get("name") or "")
    found = files.sniff(data, name, str(request.GET.get("type") or ""))
    if not found:
        return _done("file_type", status=400)
    kind, mime = found
    if kind == "image" and len(data) > files.MAX_PICTURE:
        return _done("file_big", status=400)
    ready = _ready(c)
    if isinstance(ready, JsonResponse):
        return ready
    env, b = ready
    f = files.keep(data, name, kind, mime)
    url = files.address(f)
    try:
        mid = deliver(env, b, c.igsid, attachment=files.attachment(kind, url))
    except (LookupError, graph.MetaError) as exc:
        f.delete()
        return _failed(c, exc)
    _sent(c, b, mid, request.user.get_username(),
          attachments=[{**files.attachment(kind, url), "name": f.name, "mime": mime}])
    logger.info("Direct'ga fayl yuborildi (%s, %s KB): mijoz #%s (%s)", kind, len(data) // 1024, c.pk,
                request.user.get_username())
    return JsonResponse({"ok": True})


def _seller(request: HttpRequest, do) -> JsonResponse:
    try:
        return JsonResponse(do(_body(request), request.user.get_username(), _lang(request)))
    except BrandError as exc:
        return JsonResponse({"error": str(exc), "code": exc.code}, status=exc.status)


@never_cache
@require_POST
@staff_only
def ai_switch(request: HttpRequest) -> JsonResponse:
    """A channel's answer switched on or off: Instagram's only."""
    return _seller(request, lambda b, by, lang: seller.switch_ai(str(b.get("channel") or ""), b.get("on") is True, by, lang))


@never_cache
@require_POST
@staff_only
def testing_switch(request: HttpRequest) -> JsonResponse:
    return _seller(request, lambda b, by, lang: seller.switch_testing(
        b.get("on") is True, by, b["channel"] if b.get("channel") in ("ig", "tga") else ""))


@never_cache
@require_POST
@staff_only
def tester_add(request: HttpRequest) -> JsonResponse:
    return _seller(request, lambda b, by, lang: seller.add_tester(str(b.get("scope") or ""), str(b.get("who") or ""),
                                                                 by, lang))


@never_cache
@require_POST
@staff_only
def tester_remove(request: HttpRequest, pk: int) -> JsonResponse:
    return _seller(request, lambda b, by, lang: seller.remove_tester(pk))


@never_cache
@require_POST
@staff_only
def skipped_add(request: HttpRequest) -> JsonResponse:
    """Someone the seller is not to answer (a colleague's own account, say): by @username or id."""
    return _seller(request, lambda b, by, lang: seller.add_skipped(str(b.get("scope") or ""), str(b.get("who") or ""),
                                                                  by, lang))


@never_cache
@require_POST
@staff_only
def skipped_remove(request: HttpRequest, pk: int) -> JsonResponse:
    return _seller(request, lambda b, by, lang: seller.remove_skipped(pk))


@never_cache
@require_POST
@staff_only
def reply_delay(request: HttpRequest) -> JsonResponse:
    return _seller(request, lambda b, by, lang: seller.set_wait(b.get("seconds"), lang))


@never_cache
@require_POST
@staff_only
@never_cache
@require_POST
@staff_only
def lead_notify_set(request: HttpRequest) -> JsonResponse:
    return _seller(request, tga_lead.notify_set)


@never_cache
@require_POST
@staff_only
def lead_notify_test(request: HttpRequest) -> JsonResponse:
    return _seller(request, lambda body, by, lang: tga_lead.notify_test(lang))


@never_cache
@require_POST
@staff_only
def release(request: HttpRequest, pk: int) -> JsonResponse:
    """«Back to the seller»: the pause after staff's message ends now, it answers the customer's next message."""
    seller.release(get_object_or_404(Contact, pk=pk), request.user.get_username())
    return JsonResponse({"ok": True})


def not_here(request: HttpRequest, *args: Any, **kw: Any) -> JsonResponse:
    """Orders, taking a chat for good, stages and the lead bot: not on this server."""
    return _refuse(request, 409, "not_here", "Bu imkoniyat hali shu serverda yo'q: hozircha Instagram xabarlarini "
                   "o'qish, ularga javob yozish va sotuvchining salom-javobi ishlaydi.",
                   "Not on this server yet: for now Instagram messages can be read and answered, and the seller "
                   "greets.")
