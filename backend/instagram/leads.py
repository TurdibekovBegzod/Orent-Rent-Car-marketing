"""Marketing → Messages → Leads (desk.py's /api/seller/orders?kind=lead): the people who filled a brand's Meta lead
form, read from Meta itself, nothing made up.

A lead reaches the server two ways: Meta's webhook (the page's «leadgen» field: only the lead's id — the lead itself is
then read from Meta in the background, receive), and a pull of every form's leads (sync: in the background when the
Leads tab is opened, at most once in SYNC_EVERY), so one the webhook missed, or from before, is there too. Both read
with the brand's Facebook token (leads_retrieval) through its page's own token, and keep a lead once (its Meta id).
Who the person is and what they answered are sealed (Lead.data); the form, the ad and the status are plain.
"""

from __future__ import annotations

import logging
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta
from typing import Any, Dict, List, Mapping, Optional, Tuple

from django.conf import settings
from django.db import IntegrityError, close_old_connections, transaction
from django.utils import timezone

from marketing import graph
from marketing.checks import MAIN, brands
from marketing.graph import MetaError
from marketing.views import settings_env

from . import bitrix_leads
from .models import Lead

logger = logging.getLogger(__name__)

FIELDS = "created_time,field_data,ad_id,ad_name,adset_name,campaign_id,campaign_name,form_id,platform,is_organic"
STATUSES = ("new", "in_progress", "done", "cancelled")
SYNC_EVERY = 120                            # seconds between pulls of the forms' leads
PAGES = 10                                  # Meta's pages of 100 read at most for one form in one pull
NAME_KEYS = ("full_name", "first_name", "last_name")
PHONE_KEYS = ("phone_number", "work_phone_number")
EMAIL_KEYS = ("email", "work_email")
LABELS = {"full_name": "Ism", "first_name": "Ism", "last_name": "Familiya", "phone_number": "Telefon",
          "work_phone_number": "Ish telefoni", "email": "Email", "work_email": "Ish emaili", "city": "Shahar",
          "state": "Viloyat", "province": "Viloyat", "country": "Mamlakat", "street_address": "Manzil",
          "zip_code": "Pochta indeksi", "post_code": "Pochta indeksi", "date_of_birth": "Tug'ilgan sana",
          "gender": "Jinsi", "marital_status": "Oilaviy holati", "job_title": "Lavozim", "company_name": "Kompaniya"}


# ------------------------------------------------------------------ Meta

def _token(env: Mapping[str, str], b: Mapping[str, str]) -> str:
    """The brand's Facebook token (an Instagram-login one cannot read leads)."""
    t = str(env.get(b.get("ads_token") or b.get("ig_token") or MAIN) or "")
    return "" if t.startswith("IG") else t


def _page_token(env: Mapping[str, str], b: Mapping[str, str]) -> str:
    token, page = _token(env, b), str(b.get("page_id") or "")
    if not (token and page):
        return ""
    return str(graph.call("GET", page, token, env, fields="access_token").get("access_token") or "")


def _all(env: Mapping[str, str], token: str, path: str, pages: int = PAGES, **params: Any) -> List[Dict[str, Any]]:
    out: List[Dict[str, Any]] = []
    after = ""
    for _ in range(pages):
        got = graph.call("GET", path, token, env, limit=100, **params, **({"after": after} if after else {}))
        out += [x for x in got.get("data") or [] if isinstance(x, dict)]
        paging = got.get("paging") or {}
        after = str((paging.get("cursors") or {}).get("after") or "") if paging.get("next") else ""
        if not after:
            break
    return out


_forms: Dict[str, Dict[str, Any]] = {}       # a form's name and its questions' labels, by its id (they do not change)


def _form(env: Mapping[str, str], token: str, form_id: str) -> Dict[str, Any]:
    if form_id and form_id not in _forms:
        try:
            got = graph.call("GET", form_id, token, env, fields="name,questions{key,label}")
            _forms[form_id] = {"name": str(got.get("name") or ""),
                               "labels": {str(q.get("key")): str(q.get("label") or "") for q in got.get("questions") or []
                                          if isinstance(q, dict) and q.get("key")}}
        except MetaError as exc:
            logger.info("Lid-forma %s o'qilmadi: %s", form_id, str(exc)[:150])
            return {"name": "", "labels": {}}
    return _forms.get(form_id) or {"name": "", "labels": {}}


def _ad_link(env: Mapping[str, str], token: str, ad_id: str) -> str:
    """The ad as people saw it: its Instagram post, else Meta's preview of it."""
    try:
        got = graph.call("GET", ad_id, token, env, fields="preview_shareable_link,creative{instagram_permalink_url}")
    except MetaError:
        return ""
    link = str((got.get("creative") or {}).get("instagram_permalink_url") or got.get("preview_shareable_link") or "")
    return link if link.startswith("https://") else ""


def _when(text: Any) -> datetime:
    try:
        return datetime.strptime(str(text), "%Y-%m-%dT%H:%M:%S%z")
    except ValueError:
        return timezone.now()


# ------------------------------------------------------------------ kept

def _floor() -> Optional[datetime]:
    """The first moment a lead is taken from (settings.LEADS_SINCE, the site's time zone). None: every lead."""
    try:
        day = datetime.strptime(str(getattr(settings, "LEADS_SINCE", "") or ""), "%Y-%m-%d")
    except ValueError:
        return None
    return timezone.make_aware(day)


def keep(env: Mapping[str, str], key: str, b: Mapping[str, str], token: str, lead: Mapping[str, Any]) -> Optional[Lead]:
    """One lead as Meta gave it, kept once (None: already kept, not a lead, or written before LEADS_SINCE)."""
    lid = str(lead.get("id") or "")
    if not lid or Lead.objects.filter(leadgen_id=lid).exists():
        return None
    floor = _floor()
    if floor and _when(lead.get("created_time")) < floor:
        return None
    form_id = str(lead.get("form_id") or "")
    form = _form(env, token, form_id)
    answers: List[Dict[str, str]] = []
    found: Dict[str, str] = {}
    for f in lead.get("field_data") or []:
        if not isinstance(f, dict):
            continue
        k = str(f.get("name") or "")
        value = ", ".join(str(v).strip() for v in f.get("values") or [] if str(v).strip())
        if not (k and value):
            continue
        found.setdefault(k, value)
        answers.append({"key": k, "label": form["labels"].get(k) or LABELS.get(k) or k.replace("_", " ").capitalize(),
                        "value": value[:1000]})
    name = found.get("full_name") or " ".join(x for x in (found.get("first_name"), found.get("last_name")) if x)
    ad_id = str(lead.get("ad_id") or "")
    row = Lead(leadgen_id=lid[:64], form_id=form_id[:64], form_name=form["name"][:200], ad_id=ad_id[:64],
               ad_name=str(lead.get("ad_name") or "")[:200], adset_name=str(lead.get("adset_name") or "")[:200],
               campaign_name=str(lead.get("campaign_name") or "")[:200], organic=bool(lead.get("is_organic")),
               platform=str(lead.get("platform") or "")[:20], page_id=str(b.get("page_id") or "")[:64],
               brand=str(b.get("name") or key)[:100], created_at=_when(lead.get("created_time")),
               link=_ad_link(env, token, ad_id) if ad_id else "")
    row.data = {"name": name[:200], "phone": next((found[k] for k in PHONE_KEYS if found.get(k)), "")[:60],
                "email": next((found[k] for k in EMAIL_KEYS if found.get(k)), "")[:200], "answers": answers}
    try:
        with transaction.atomic():
            row.save()
    except IntegrityError:                           # another worker kept it a moment ago
        return None
    bitrix_leads.queue_form(row)
    logger.info("Yangi lid #%s: %s formasi (%s)", row.pk, row.form_name or form_id, row.brand)
    return row


def _brand_of_page(env: Mapping[str, str], page_id: str) -> Optional[Tuple[str, Dict[str, str]]]:
    return next(((k, b) for k, b in brands(env).items() if str(b.get("page_id") or "") == page_id), None)


def receive(leadgen_id: str, page_id: str) -> Optional[Lead]:
    """A lead the webhook named: read from Meta with its page's brand's token, and kept."""
    env = settings_env()
    found = _brand_of_page(env, page_id)
    if not found:
        logger.warning("Lid %s: %s sahifasi hech bir brendniki emas", leadgen_id, page_id)
        return None
    key, b = found
    token = _page_token(env, b)
    if not token:
        logger.warning("Lid %s: %s brendining sahifa tokeni yo'q", leadgen_id, b.get("name") or key)
        return None
    return keep(env, key, b, token, graph.call("GET", leadgen_id, token, env, fields=FIELDS))


def sync() -> int:
    """Every brand's forms' leads newer than the newest kept of each form: how many new were kept."""
    env = settings_env()
    new = 0
    for key, b in brands(env).items():
        if not b.get("page_id"):
            continue
        try:
            token = _page_token(env, b)
            if not token:
                continue
            for form in _all(env, token, f"{b['page_id']}/leadgen_forms", pages=5, fields="id,name"):
                fid = str(form.get("id") or "")
                if not fid:
                    continue
                last = Lead.objects.filter(form_id=fid).order_by("-created_at").values_list("created_at", flat=True).first()
                floor = _floor()
                start = max([int(t.timestamp()) - 60 for t in (last, floor) if t], default=0)
                since = {"filtering": [{"field": "time_created", "operator": "GREATER_THAN", "value": start}]} if start else {}
                for lead in _all(env, token, f"{fid}/leads", fields=FIELDS, **since):
                    new += keep(env, key, b, token, lead) is not None
        except MetaError as exc:
            logger.warning("%s brendining lidlari o'qilmadi: %s", b.get("name") or key, str(exc)[:200])
    return new


# ------------------------------------------------------------------ in the background

_pool = ThreadPoolExecutor(max_workers=2, thread_name_prefix="ig-leads")
_last_sync = 0.0
_sync_lock = threading.Lock()


def _quietly(fn, *args: Any) -> None:
    close_old_connections()
    try:
        fn(*args)
    except Exception:  # noqa: BLE001 — logged; the page and the webhook have already answered
        logger.exception("Lidlarni o'qishda xato")
    finally:
        close_old_connections()


def receive_later(leadgen_id: str, page_id: str) -> None:
    if getattr(settings, "IG_BACKGROUND", True) and leadgen_id:
        _pool.submit(_quietly, receive, leadgen_id, page_id)


def sync_later() -> None:
    """A pull, unless one ran in this worker lately (the Leads tab asks every time it is opened)."""
    global _last_sync
    if not getattr(settings, "IG_BACKGROUND", True):
        return
    with _sync_lock:
        if time.monotonic() - _last_sync < SYNC_EVERY:
            return
        _last_sync = time.monotonic()
    _pool.submit(_quietly, sync)


# ------------------------------------------------------------------ as the page lists them

def _ms(dt: Optional[datetime]) -> Optional[int]:
    return int(dt.timestamp() * 1000) if dt else None


def row(lead: Lead) -> Dict[str, Any]:
    """A lead as the Leads tab's sheet shows it (an OrderRow of channel «form»): its form's own questions are the
    summary's «question: answer» lines (name and phone have their own columns)."""
    data = lead.data if lead.sealed else None
    data = data if isinstance(data, dict) else {}
    answers = [a for a in data.get("answers") or [] if isinstance(a, dict)]
    summary = "\n".join(f"{a.get('label')}: {a.get('value')}" for a in answers
                        if a.get("key") not in NAME_KEYS + PHONE_KEYS and a.get("value"))
    source = " · ".join([lead.form_name or "Lid-forma", "organic" if lead.organic or not lead.campaign_name
                         else lead.campaign_name, lead.ad_name] + ([f"#{lead.ad_id}"] if lead.ad_id else []))
    return {"id": lead.pk, "kind": "lead", "summary": summary, "status": lead.status, "name": str(data.get("name") or ""),
            "phone": str(data.get("phone") or ""), "delivery": "", "address": "", "items": [],
            "at": _ms(lead.created_at), "customer_id": 0, "channel": "form", "brand": lead.brand,
            "customer": str(data.get("name") or ""), "source": f"form:{source}", "link": lead.link,
            "handled_by": lead.handled_by or None, "handled_at": _ms(lead.handled_at)}
