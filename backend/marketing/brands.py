"""Marketing → Connections → Brands: each brand's ids and token as the page shows them (Agentic's services/brands.py),
a brand typed in its dialog checked with Meta before it is saved, and saved or removed.

A brand lives only in the database (SavedBrand), all of it sealed (vault.py): its name, Instagram, page, ad account and
Business IDs, competitors, the AI seller's switch and its one token — an Instagram token (IGAA…: posts, statistics,
Direct) or a Facebook system user token (EAA…: ads too). Nothing of it is in .env. The checks read every brand as
META_BRANDS (with_saved), each token under a name its entry points to: IG_TOKEN_<KEY> or META_TOKEN_<KEY>. The page
gets the ids (Meta shows them to anyone who manages the account) and whether the token is saved, never the token.
"""

from __future__ import annotations

import json
import re
import secrets
from typing import Any, Dict, Mapping, Tuple

from . import vault
from .checks import MAIN, listed, raw_brands
from .models import AppKey, SavedBrand

TOKEN_TYPES = {"instagram": "IG_TOKEN_", "system": "META_TOKEN_"}
APP_VARS = ("META_APP_ID", "META_APP_SECRET", "META_VERIFY_TOKEN")     # the Meta app's keys (meta_app.py)
IDS = ("ig_user_id", "page_id", "ad_account_id", "business_id")
FIELDS = ("name", "instagram", *IDS, "competitors", "seller_ai")
ID = re.compile(r"\d{5,25}")
AD_ACCOUNT = re.compile(r"(act_)?\d{5,25}")
USERNAME = re.compile(r"[A-Za-z0-9._]{1,30}")
TOKEN_VALUE = re.compile(r"[A-Za-z0-9_\-|.]{20,1000}")
MAX_COMPETITORS = 15            # the owner (2026-12-26): the world's ten and three of Uzbekistan beside the rest


class BrandError(Exception):
    def __init__(self, message: str, code: str, status: int = 400):
        super().__init__(message)
        self.code = code
        self.status = status


def _say(lang: str, uz: str, en: str) -> str:
    return en if lang == "en" else uz


def _entry(key: str, saved: Mapping[str, Any]) -> Tuple[Dict[str, Any], Dict[str, str]]:
    """A saved brand as the checks read it: (its META_BRANDS entry, its token by the name the entry points to)."""
    kind = saved.get("token_type") if saved.get("token_type") in TOKEN_TYPES else "system"
    var = TOKEN_TYPES[kind] + key.upper()
    entry = {f: saved[f] for f in FIELDS if saved.get(f) not in (None, "", [])}
    entry["ig_token"] = var
    if kind == "system":
        entry["ads_token"] = var                         # an Instagram token cannot run ads
    return entry, ({var: str(saved["token"])} if saved.get("token") else {})


def opened() -> Tuple[Dict[str, Dict[str, Any]], int]:
    """Every saved brand, opened: ({key: its fields}, how many did not open — sealed under another key)."""
    out: Dict[str, Dict[str, Any]] = {}
    locked = 0
    for b in SavedBrand.objects.all():
        data = b.data
        if isinstance(data, dict):
            out[b.key] = data
        else:
            locked += 1
    return out, locked


def with_saved(env: Mapping[str, str]) -> Dict[str, str]:
    """The settings the checks and the page read: `env` (the server's own settings, no Meta key among them) with the
    Meta app's keys, every brand and its token added — all opened from the database."""
    out = dict(env)
    for k in AppKey.objects.all():
        value = vault.unseal(k.sealed, k.name)
        if value:
            out[k.name] = value
    every: Dict[str, Dict[str, Any]] = {}
    for key, saved in opened()[0].items():
        entry, token = _entry(key, saved)
        every[key] = entry
        out.update(token)
    out["META_BRANDS"] = json.dumps(every, ensure_ascii=False) if every else ""
    return out


def token_of(env: Mapping[str, str], b: Mapping[str, Any]) -> Tuple[str, str]:
    """(its type, its name) of the token a brand is read with: "instagram" or "system". A saved token's own prefix
    tells its type; one not saved yet, its name."""
    var = str(b.get("ig_token") or "").strip() or MAIN
    value = str(env.get(var) or "")
    if value:
        return ("instagram" if value.startswith("IG") else "system"), var
    return ("instagram" if var.startswith(TOKEN_TYPES["instagram"]) else "system"), var


def page(env: Mapping[str, str]) -> Dict[str, Any]:
    """The brands with their ids and competitors, and their token's type and whether it is saved (never the token).
    `env` is views.settings_env(); `locked`: brands that did not open (sealed under another FIELD_ENCRYPTION_KEY)."""
    rows = []
    for key, b in raw_brands(env).items():
        kind, var = token_of(env, b)
        rows.append({"key": key, "name": str(b.get("name") or key), "instagram": str(b.get("instagram") or "").lstrip("@"),
                     **{f: str(b.get(f) or "") for f in IDS}, "competitors": listed(b.get("competitors")),
                     "seller_ai": b.get("seller_ai") is not False, "token": {"type": kind, "set": bool(env.get(var))}})
    return {"brands": rows, "locked": opened()[1]}


def _new_key(found: Mapping[str, Any]) -> str:
    """A random key: it says nothing of the brand (it is the one thing about it kept plain)."""
    while True:
        key = "b" + secrets.token_hex(4)
        if key not in found and not SavedBrand.objects.filter(key=key).exists():
            return key


def _typed(env: Mapping[str, str], body: Mapping[str, Any], lang: str,
           new_key: bool = True) -> Tuple[str, Dict[str, Any], Dict[str, Dict[str, Any]]]:
    """A brand as typed in its dialog, checked: (its key, everything kept of it — its token too —, every brand before
    it as META_BRANDS entries). `env` is views.settings_env(). A token left empty keeps the saved one of its type."""
    found = raw_brands(env)
    was = str(body.get("was") or "").strip().lower()
    if was and was not in found:
        raise BrandError(_say(lang, f"«{was}» brendi topilmadi.", f"No brand «{was}»."), "brands.no_brand", 404)
    name = " ".join(str(body.get("name") or "").split())[:60]
    if not name:
        raise BrandError(_say(lang, "Brend nomini yozing.", "Type the brand's name."), "brands.name")
    key = was or (_new_key(found) if new_key else "typed")
    saved: Dict[str, Any] = {"name": name}
    handle = str(body.get("instagram") or "").strip().lstrip("@")
    if handle and not USERNAME.fullmatch(handle):
        raise BrandError(_say(lang, "Instagram username noto'g'ri.", "The Instagram username is not valid."),
                         "brands.instagram")
    saved["instagram"] = handle
    for field in IDS:
        value = str(body.get(field) or "").strip()
        if value and not (AD_ACCOUNT if field == "ad_account_id" else ID).fullmatch(value):
            raise BrandError(_say(lang, f"{field} faqat raqamlardan iborat bo'lishi kerak.",
                                  f"{field} must be digits only."), "brands.id")
        saved[field] = value
    if not saved.get("ig_user_id") and not saved.get("ad_account_id"):
        raise BrandError(_say(lang, "Instagram akkaunt ID yoki reklama kabineti ID'sidan kamida bittasi kerak.",
                              "An Instagram account ID or an ad account ID is needed."), "brands.need_account")
    rivals = listed(body.get("competitors"))
    if len(rivals) > MAX_COMPETITORS or any(not USERNAME.fullmatch(r) for r in rivals):
        raise BrandError(_say(lang, f"Raqobatchilar: {MAX_COMPETITORS} tagacha to'g'ri Instagram username.",
                              f"Competitors: up to {MAX_COMPETITORS} valid Instagram usernames."), "brands.competitors")
    saved["competitors"] = rivals
    saved["seller_ai"] = body.get("seller_ai") is not False
    choice = body.get("token") if isinstance(body.get("token"), Mapping) else {}
    kind = str(choice.get("type") or "").strip()
    value = str(choice.get("value") or "").strip()
    if kind not in TOKEN_TYPES:
        raise BrandError(_say(lang, "Token turini tanlang: Instagram tokeni yoki System user tokeni.",
                              "Choose the token's type: an Instagram token or a system user token."), "brands.token_type")
    if value and not TOKEN_VALUE.fullmatch(value):
        raise BrandError(_say(lang, "Token noto'g'ri ko'rinishda.", "The token does not look right."), "brands.token")
    if value and kind == "instagram" and not value.startswith("IG"):
        raise BrandError(_say(lang, "Bu Instagram tokeni emas: u IGAA… bilan boshlanadi. EAA… bo'lsa, «System user tokeni»ni "
                                    "tanlang.", "This is not an Instagram token: one starts with IGAA…. For EAA… choose "
                                    "«System user token»."), "brands.token_kind")
    if value and kind == "system" and value.startswith("IG"):
        raise BrandError(_say(lang, "Bu System user tokeni emas: u EAA… bilan boshlanadi. IGAA… bo'lsa, «Instagram tokeni»ni "
                                    "tanlang.", "This is not a system user token: one starts with EAA…. For IGAA… choose "
                                    "«Instagram token»."), "brands.token_kind")
    saved["token_type"] = kind
    if value:
        saved["token"] = value
    elif was:
        was_kind, was_var = token_of(env, found[was])
        if was_kind == kind and env.get(was_var):
            saved["token"] = env[was_var]                # left empty: the saved one stays
    clean = {k: v for k, v in saved.items() if v not in (None, "", [])}
    return key, clean, found


def tried(env: Mapping[str, str], body: Mapping[str, Any], lang: str) -> Tuple[str, Dict[str, str]]:
    """A brand as typed in its dialog, as the settings the checks read: (its key, `env` with it as if saved). Nothing
    is written: the token typed lives only in this answer's settings."""
    key, saved, found = _typed(env, body, lang, new_key=False)
    entry, token = _entry(key, saved)
    every = dict(found)
    every[key] = entry
    out = dict(env)
    out.update(token)
    out["META_BRANDS"] = json.dumps(every, ensure_ascii=False)
    return key, out


def save(env: Mapping[str, str], body: Mapping[str, Any], lang: str) -> Dict[str, Any]:
    """The brand as typed, kept sealed. `env` is views.settings_env()."""
    key, saved, found = _typed(env, body, lang)
    row = SavedBrand.objects.filter(key=key).first() or SavedBrand(key=key)
    row.data = saved
    row.save()
    return {"ok": True, "key": key, "name": saved["name"], "added": key not in found, "restarted": True}


def remove(key: str, lang: str) -> Dict[str, Any]:
    """A brand removed, its token with it."""
    row = SavedBrand.objects.filter(key=key.strip().lower()).first()
    if not row:
        raise BrandError(_say(lang, f"«{key}» brendi topilmadi.", f"No brand «{key}»."), "brands.no_brand", 404)
    data = row.data
    name = str(data.get("name") or row.key) if isinstance(data, dict) else row.key
    row.delete()
    return {"ok": True, "key": row.key, "name": name, "restarted": True}
