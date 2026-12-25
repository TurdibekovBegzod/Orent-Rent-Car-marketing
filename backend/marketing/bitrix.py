"""Marketing → Connections → Bitrix24: where the firm's leads are to go. Three values as typed on the page: the incoming
webhook's URL (BITRIX_WEBHOOK_URL), the funnel's ID (BITRIX_CATEGORY_ID, 0 is the first one) and the stage a new deal is
put on (BITRIX_STAGE_ID). The firm's Telegram account may have a funnel and a stage of its own: its leads go there, all
the others to the first pair. They are kept only in the database, sealed (Bitrix, vault.py): none of them in .env. The
URL is as good as a password, so it never comes back to the page: only the portal's address does.

Before anything is kept Bitrix24 is asked, only reading (crm.status.list, crm.category.list for the funnels' names), whether the URL works and whether the funnel
has that stage; a stage it does not have is refused with the ones it has. Nothing is written to
Bitrix24 here: instagram/bitrix_leads.py makes the new leads' deals.
"""

from __future__ import annotations

import json
import re
import urllib.error
import urllib.request
from typing import Any, Dict, List, Mapping, Optional

from django.utils import timezone

from .brands import BrandError, _say
from .models import Bitrix

TIMEOUT = 15
URL = re.compile(r"https://([a-z0-9-]+\.bitrix24\.[a-z]{2,3}(?:\.[a-z]{2})?)/rest/(\d{1,10})/([A-Za-z0-9]{8,64})(?:/(?:[a-z.]+(?:\.json)?/?)?)?",
                 re.I)
STAGE = re.compile(r"[A-Za-z0-9_:]{1,50}")


class BitrixError(Exception):
    """Bitrix24 refused, or did not answer: its own words, never the webhook's URL."""

    def __init__(self, message: str, unreachable: bool = False):
        super().__init__(message)
        self.unreachable = unreachable


class _Stay(urllib.request.HTTPRedirectHandler):
    """A redirect is not followed: the URL with its secret goes to the portal alone."""

    def redirect_request(self, *args: Any, **kwargs: Any) -> None:
        return None


def _post(url: str, params: Mapping[str, Any], timeout: float = TIMEOUT) -> tuple:
    """(the status, the answer's bytes)."""
    req = urllib.request.Request(url, data=json.dumps(params).encode(), method="POST",
                                 headers={"Content-Type": "application/json", "Accept": "application/json"})
    try:
        with urllib.request.build_opener(_Stay).open(req, timeout=timeout) as r:  # noqa: S310 — https, bitrix24 only
            return r.status, r.read()
    except urllib.error.HTTPError as exc:
        return exc.code, exc.read()


def _call(hook: str, method: str, params: Mapping[str, Any], **limit: float) -> Any:
    try:
        status, raw = _post(f"{hook}{method}.json", params, **limit)
    except (urllib.error.URLError, TimeoutError, OSError) as exc:
        raise BitrixError(f"Bitrix24 did not answer ({type(exc).__name__})", unreachable=True) from None
    try:
        got = json.loads(raw or b"{}")
    except ValueError:
        got = {}
    if not isinstance(got, dict) or got.get("error") or status >= 300 or "result" not in got:
        got = got if isinstance(got, dict) else {}
        said = str(got.get("error_description") or got.get("error") or f"HTTP {status}")[:300]
        raise BitrixError(said.replace(hook, "***").replace(hook.rstrip("/").rsplit("/", 1)[-1], "***"))
    return got["result"]


def _stages(hook: str, category: int) -> List[Dict[str, str]]:
    """The funnel's stages, in its order (a deal's stages are DEAL_STAGE for funnel 0, DEAL_STAGE_<id> for the rest)."""
    entity = f"DEAL_STAGE_{category}" if category else "DEAL_STAGE"
    got = _call(hook, "crm.status.list", {"order": {"SORT": "ASC"}, "filter": {"ENTITY_ID": entity}})
    return [{"id": str(x["STATUS_ID"]), "name": str(x.get("NAME") or x["STATUS_ID"])}
            for x in (got if isinstance(got, list) else []) if isinstance(x, dict) and x.get("STATUS_ID")]


def _funnels(hook: str, before: Any = None) -> Dict[str, str]:
    """The portal's deal funnels by ID, as the pages name them; as known before when Bitrix24 does not tell."""
    try:
        got = _call(hook, "crm.category.list", {"entityTypeId": 2})
    except BitrixError:
        return before if isinstance(before, dict) else {}
    rows = got.get("categories") if isinstance(got, dict) else got
    return {str(x["id"]): str(x.get("name") or "")[:100] for x in (rows if isinstance(rows, list) else [])
            if isinstance(x, dict) and x.get("id") is not None}


def funnel_name(conn: Optional[Mapping[str, Any]], category: Any) -> str:
    """The funnel's name in Bitrix24 ("" when it is not known)."""
    names = (conn or {}).get("funnels")
    return str(names.get(str(category)) or "") if isinstance(names, dict) else ""


def _row() -> Optional[Bitrix]:
    return Bitrix.objects.order_by("pk").first()


def saved() -> Optional[Dict[str, Any]]:
    """The connection as kept, opened (with the webhook's URL): for the server's own use, never for the page."""
    row = _row()
    data = row.data if row and row.sealed else None
    return data if isinstance(data, dict) and data.get("webhook_url") else None


def target(conn: Mapping[str, Any], telegram: bool = False) -> tuple:
    """(the funnel, the stage) a new deal is put on: the Telegram account's own pair when one is saved for it."""
    if telegram and conn.get("tga_stage_id"):
        return int(conn["tga_category_id"]), str(conn["tga_stage_id"])
    return int(conn["category_id"]), str(conn["stage_id"])


def page() -> Dict[str, Any]:
    """The connection as the page shows it: everything but the webhook's URL."""
    from instagram import bitrix_leads

    row, data = _row(), saved()
    if data is None:
        return {"set": False, "locked": bool(row and row.sealed), "portal": "", "category_id": "0", "stage_id": "NEW",
                "stage_name": "", "tga_category_id": "", "tga_stage_id": "", "tga_stage_name": "", "ok": False,
                "error": "", "checked_at": "", "leads": None}
    own = bool(data.get("tga_stage_id"))
    return {"set": True, "locked": False, "portal": str(data.get("portal") or ""),
            "category_id": str(data.get("category_id", 0)), "stage_id": str(data.get("stage_id") or ""),
            "stage_name": str(data.get("stage_name") or ""),
            "tga_category_id": str(data.get("tga_category_id", "")) if own else "",
            "tga_stage_id": str(data.get("tga_stage_id") or ""), "tga_stage_name": str(data.get("tga_stage_name") or ""),
            "ok": bool(data.get("ok")),
            "error": str(data.get("error") or ""), "checked_at": str(data.get("checked_at") or ""),
            "leads": bitrix_leads.counts()}


def _now() -> str:
    return timezone.now().isoformat(timespec="seconds")


def _stage_name(stages: List[Dict[str, str]], stage: str, category: int, lang: str) -> str:
    """The stage's name in the funnel, or why it cannot be used (with the stages the funnel has)."""
    if not stages:
        raise BrandError(_say(lang, f"Bitrix24'da ID'si {category} bo'lgan voronka topilmadi.",
                              f"Bitrix24 has no funnel with the ID {category}."), "bx.no_category")
    found = next((s["name"] for s in stages if s["id"] == stage), None)
    if found is None:
        have = ", ".join(f"{s['id']} ({s['name']})" for s in stages[:20])
        raise BrandError(_say(lang, f"Bu voronkada «{stage}» bosqichi yo'q. Borlari: {have}",
                              f"This funnel has no stage «{stage}». It has: {have}"), "bx.no_stage")
    return found


def save(body: Mapping[str, Any], lang: str) -> Dict[str, Any]:
    from instagram import bitrix_leads

    """The webhook's URL (left empty: the saved one stays), the funnel's ID and the stage's ID, as typed; and the
    Telegram account's own two (both empty: its leads go with the others; not sent at all: what is saved stays)."""
    typed = str(body.get("webhook_url") or "").strip()
    category = str(body.get("category_id") if body.get("category_id") is not None else "").strip()
    stage = str(body.get("stage_id") or "").strip()
    before = saved() or {}
    if "tga_category_id" in body or "tga_stage_id" in body:
        tga_category = str(body.get("tga_category_id") if body.get("tga_category_id") is not None else "").strip()
        tga_stage = str(body.get("tga_stage_id") or "").strip()
    else:
        tga_stage = str(before.get("tga_stage_id") or "")
        tga_category = str(before.get("tga_category_id", "")) if tga_stage else ""
    hook, portal = str(before.get("webhook_url") or ""), str(before.get("portal") or "")
    if typed:
        m = URL.fullmatch(typed)
        if not m:
            raise BrandError(_say(lang, "Webhook havolasi https://firma.bitrix24.kz/rest/1/kod/ ko'rinishida bo'ladi: "
                                        "Bitrix24'dan to'liq nusxalang.",
                                  "A webhook URL looks like https://firm.bitrix24.com/rest/1/code/: copy the whole of "
                                  "it from Bitrix24."), "bx.url")
        portal = m[1].lower()
        hook = f"https://{portal}/rest/{m[2]}/{m[3]}/"
    if not hook:
        raise BrandError(_say(lang, "Bitrix24 webhook havolasini kiriting.", "Paste the Bitrix24 webhook URL."),
                         "bx.url_missing")
    if not re.fullmatch(r"[0-9]{1,9}", category):
        raise BrandError(_say(lang, "Voronka ID'si raqam bo'ladi (birinchi voronka — 0).",
                              "The funnel's ID is a number (the first funnel is 0)."), "bx.category")
    if not STAGE.fullmatch(stage):
        raise BrandError(_say(lang, "Bosqich ID'sini kiriting (masalan, NEW yoki C5:NEW).",
                              "Enter the stage's ID (NEW or C5:NEW, for example)."), "bx.stage")
    own = bool(tga_category or tga_stage)
    if own and not (re.fullmatch(r"[0-9]{1,9}", tga_category) and STAGE.fullmatch(tga_stage)):
        raise BrandError(_say(lang, "Telegram uchun voronka ID'si (raqam) va bosqich ID'si birga kiritiladi (masalan, 15 va "
                                    "C15:NEW), yoki ikkalasi ham bo'sh qoladi.",
                              "For Telegram the funnel's ID (a number) and the stage's ID are entered together (15 and "
                              "C15:NEW, for example), or both are left empty."), "bx.tga")
    try:
        stages = _stages(hook, int(category))
        tga_stages = (stages if int(tga_category) == int(category) else _stages(hook, int(tga_category))) if own else []
    except BitrixError as exc:
        if exc.unreachable:
            raise BrandError(_say(lang, f"Bitrix24 javob bermadi: {exc}. Birozdan keyin qayta urinib ko'ring.",
                                  f"Bitrix24 did not answer: {exc}. Try again in a while."), "bx.unreachable", 502) from None
        raise BrandError(_say(lang, f"Bitrix24 havolani qabul qilmadi: {exc}. Webhook'da CRM (crm) ruxsati borligini "
                                    "tekshiring.",
                              f"Bitrix24 refused the URL: {exc}. Check that the webhook has the CRM (crm) permission."),
                         "bx.refused") from None
    name = _stage_name(stages, stage, int(category), lang)
    tga_name = _stage_name(tga_stages, tga_stage, int(tga_category), lang) if own else ""
    row = _row() or Bitrix()
    row.data = {"webhook_url": hook, "portal": portal, "category_id": int(category), "stage_id": stage,
                "stage_name": name, "tga_category_id": int(tga_category) if own else None, "tga_stage_id": tga_stage,
                "tga_stage_name": tga_name, "funnels": _funnels(hook, before.get("funnels")), "ok": True, "error": "",
                "checked_at": _now(),
                "connected_at": before.get("connected_at") or _now()}          # leads from before it are not sent
    row.save()
    bitrix_leads.retry_failed()
    return page()


def check(lang: str) -> Dict[str, Any]:
    from instagram import bitrix_leads

    """Bitrix24 asked again, only reading, whether what is saved still works."""
    data = saved()
    if data is None:
        raise BrandError(_say(lang, "Avval Bitrix24 havolasini saqlang.", "Save the Bitrix24 URL first."), "bx.none")
    try:
        category = int(data["category_id"])
        data.update(stage_name=_stage_name(_stages(data["webhook_url"], category), data["stage_id"], category, lang),
                    ok=True, error="")
        if data.get("tga_stage_id"):
            own = int(data["tga_category_id"])
            data.update(tga_stage_name=_stage_name(_stages(data["webhook_url"], own), data["tga_stage_id"], own, lang))
        data["funnels"] = _funnels(data["webhook_url"], data.get("funnels"))
    except (BitrixError, BrandError) as exc:
        data.update(ok=False, error=str(exc)[:400])
    data["checked_at"] = _now()
    row = _row()
    row.data = data
    row.save()
    if data["ok"]:
        bitrix_leads.retry_failed()
    return page()


def remove() -> None:
    Bitrix.objects.all().delete()
