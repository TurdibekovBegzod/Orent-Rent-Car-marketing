"""Marketing → Connections → OpenRouter: the AI the Telegram bot's agent answers with (agent.py). The API key, the model
and the agent's instructions are kept only in the database, sealed (OpenRouter, vault.py): none of it in .env, and the
key never comes back to the page — only whether it is saved, and what OpenRouter says of it (its label, its credit
limit and what it has used).

Saving a key asks OpenRouter (GET /api/v1/key, only reading) whether it is good before it is kept; the model must be one
OpenRouter lists (GET /api/v1/models). `answer` is the one call that spends credits: a chat completion.
"""

from __future__ import annotations

import json
import re
import threading
import time
import urllib.error
import urllib.request
from typing import Any, Dict, List, Mapping, Optional

from django.conf import settings
from django.utils import timezone

from .brands import BrandError, _say
from .models import OpenRouter

API = "https://openrouter.ai/api/v1"
TIMEOUT = 15
ANSWER_TIMEOUT = 90
KEY = re.compile(r"sk-or-[A-Za-z0-9_-]{20,200}")
MODEL = re.compile(r"[A-Za-z0-9._\-]+/[A-Za-z0-9._\-:]+")
MAX_INSTRUCTIONS = 8000
MAX_TOKENS = 1500
MODELS_FOR = 3600                       # seconds the model list is kept before it is asked again

DEFAULT_INSTRUCTIONS = (
    "Siz Orient Rent Car firmasining ichki yordamchisisiz. Siz bilan mijozlar emas, firma rahbari va u ruxsat bergan "
    "xodimlar yozishadi. Qisqa, aniq va ishga yarasa oladigan javob bering. Savol qaysi tilda yozilgan bo'lsa, o'sha "
    "tilda javob bering. Bilmagan narsangizni o'ylab topmang: bilmasangiz, shuni ayting."
)

_models: Dict[str, Any] = {"at": 0.0, "list": []}
_models_lock = threading.Lock()


class OpenRouterError(Exception):
    """OpenRouter refused, or did not answer: its own words, never the key."""

    def __init__(self, message: str, status: int = 0, unreachable: bool = False):
        super().__init__(message)
        self.status = status
        self.unreachable = unreachable


def _call(method: str, path: str, key: str = "", body: Optional[Mapping[str, Any]] = None,
          timeout: float = TIMEOUT) -> Dict[str, Any]:
    headers = {"Accept": "application/json"}
    if key:
        headers["Authorization"] = f"Bearer {key}"
    data = None
    if body is not None:
        data = json.dumps(body).encode()
        headers["Content-Type"] = "application/json"
        public = str(getattr(settings, "PUBLIC_URL", "") or "")
        if public:
            headers["HTTP-Referer"] = public
        headers["X-Title"] = "Orient Rent Car"
    req = urllib.request.Request(f"{API}{path}", data=data, method=method, headers=headers)
    status = 200
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:  # noqa: S310 — https OpenRouter API only
            raw = r.read()
    except urllib.error.HTTPError as exc:
        status, raw = exc.code, exc.read()
    except (urllib.error.URLError, TimeoutError, OSError) as exc:
        raise OpenRouterError(f"OpenRouter did not answer ({type(exc).__name__})", unreachable=True) from None
    try:
        got = json.loads(raw or b"{}")
    except ValueError:
        got = {}
    if not isinstance(got, dict):
        got = {}
    err = got.get("error")
    if status >= 400 or err:
        said = str(err.get("message") or "") if isinstance(err, dict) else str(err or "")
        said = (said or f"HTTP {status}")[:300]
        raise OpenRouterError(said.replace(key, "***") if key else said, status)
    return got


def _row() -> Optional[OpenRouter]:
    return OpenRouter.objects.order_by("pk").first()


def saved() -> Optional[Dict[str, Any]]:
    """The connection as kept, opened (with its key): for the server's own use, never for the page."""
    row = _row()
    data = row.data if row and row.sealed else None
    return data if isinstance(data, dict) and data.get("api_key") else None


def page() -> Dict[str, Any]:
    """The connection as the page shows it: everything but the key."""
    row = _row()
    data = saved()
    if data is None:
        return {"set": False, "locked": bool(row and row.sealed), "model": "", "instructions": "",
                "default_instructions": DEFAULT_INSTRUCTIONS, "key": None, "ok": False, "error": "", "checked_at": ""}
    return {"set": True, "locked": False, "model": str(data.get("model") or ""),
            "instructions": str(data.get("instructions") or ""), "default_instructions": DEFAULT_INSTRUCTIONS,
            "key": data.get("key_info"), "ok": bool(data.get("ok")), "error": str(data.get("error") or ""),
            "checked_at": str(data.get("checked_at") or "")}


def _key_info(key: str) -> Dict[str, Any]:
    info = _call("GET", "/key", key).get("data")
    info = info if isinstance(info, dict) else {}

    def num(name: str) -> Optional[float]:
        v = info.get(name)
        return float(v) if isinstance(v, (int, float)) else None

    return {"label": str(info.get("label") or ""), "limit": num("limit"), "limit_remaining": num("limit_remaining"),
            "usage": num("usage"), "usage_monthly": num("usage_monthly"), "free": bool(info.get("is_free_tier"))}


def models() -> List[Dict[str, Any]]:
    """The models OpenRouter offers for chat, for the page's list (kept for an hour)."""
    with _models_lock:
        if _models["list"] and time.monotonic() - _models["at"] < MODELS_FOR:
            return _models["list"]
    got = _call("GET", "/models").get("data")
    out = []
    for m in got if isinstance(got, list) else []:
        if isinstance(m, dict) and isinstance(m.get("id"), str):
            price = m.get("pricing") if isinstance(m.get("pricing"), dict) else {}
            out.append({"id": m["id"], "name": str(m.get("name") or m["id"]),
                        "prompt": str(price.get("prompt") or ""), "completion": str(price.get("completion") or "")})
    out.sort(key=lambda m: m["id"])
    with _models_lock:
        _models.update(at=time.monotonic(), list=out)
    return out


def _refused(exc: OpenRouterError, lang: str, what: str) -> BrandError:
    if exc.unreachable:
        return BrandError(_say(lang, f"OpenRouter javob bermadi: {exc}. Birozdan keyin qayta urinib ko'ring.",
                               f"OpenRouter did not answer: {exc}. Try again in a while."), "or.unreachable", 502)
    return BrandError(_say(lang, f"OpenRouter {what}ni qabul qilmadi: {exc}", f"OpenRouter refused the {what}: {exc}"),
                      "or.refused", 400)


def save(body: Mapping[str, Any], lang: str) -> Dict[str, Any]:
    """The key (left empty: the saved one stays), the model and the instructions, as typed."""
    typed = str(body.get("api_key") or "").strip()
    model = str(body.get("model") or "").strip()
    instructions = str(body.get("instructions") or "").replace("\r\n", "\n").strip()
    before = saved() or {}
    if typed and not KEY.fullmatch(typed):
        raise BrandError(_say(lang, "Kalit sk-or-… ko'rinishida bo'ladi: OpenRouter → Keys'dan to'liq nusxalang.",
                              "A key looks like sk-or-…: copy the whole key from OpenRouter → Keys."), "or.key")
    key = typed or str(before.get("api_key") or "")
    if not key:
        raise BrandError(_say(lang, "OpenRouter API kalitini kiriting.", "Paste the OpenRouter API key."), "or.key_missing")
    if not MODEL.fullmatch(model):
        raise BrandError(_say(lang, "Modelni ro'yxatdan tanlang (masalan, provayder/model-nomi).",
                              "Pick a model from the list (provider/model-name)."), "or.model")
    if len(instructions) > MAX_INSTRUCTIONS:
        raise BrandError(_say(lang, f"Ko'rsatma {MAX_INSTRUCTIONS} belgigacha bo'lishi mumkin.",
                              f"The instructions are up to {MAX_INSTRUCTIONS} characters."), "or.instructions")
    try:
        known = {m["id"] for m in models()}
    except OpenRouterError as exc:
        raise _refused(exc, lang, "model") from None
    if known and model not in known:
        raise BrandError(_say(lang, f"OpenRouter'da «{model}» degan model yo'q: ro'yxatdan tanlang.",
                              f"OpenRouter has no model «{model}»: pick one from the list."), "or.model")
    try:
        info = _key_info(key) if typed or not before.get("key_info") else before["key_info"]
    except OpenRouterError as exc:
        raise _refused(exc, lang, "kalit") from None
    row = _row() or OpenRouter()
    row.data = {"api_key": key, "model": model, "instructions": instructions, "key_info": info, "ok": True, "error": "",
                "checked_at": timezone.now().isoformat(timespec="seconds")}
    row.save()
    return page()


def check(lang: str) -> Dict[str, Any]:
    data = saved()
    if data is None:
        raise BrandError(_say(lang, "Avval OpenRouter kalitini saqlang.", "Save the OpenRouter key first."), "or.none")
    now = timezone.now().isoformat(timespec="seconds")
    try:
        data.update(key_info=_key_info(data["api_key"]), ok=True, error="", checked_at=now)
    except OpenRouterError as exc:
        data.update(ok=False, error=str(exc)[:200], checked_at=now)
    row = _row()
    row.data = data
    row.save()
    return page()


def remove() -> None:
    OpenRouter.objects.all().delete()


def answer(messages: List[Dict[str, str]], quick: bool = False) -> Dict[str, Any]:
    """The agent's reply to a conversation (system, then user/assistant turns): its text, the model that wrote it, its
    tokens, its cost (USD) and how long it took. `quick`: little thinking first, for reading a text into fields.
    OpenRouterError when it is not connected or refuses."""
    data = saved()
    if data is None or not data.get("model"):
        raise OpenRouterError("OpenRouter is not connected")
    started = time.monotonic()
    got = _call("POST", "/chat/completions", data["api_key"],
                {"model": data["model"], "messages": messages, "max_tokens": MAX_TOKENS,
                 **({"reasoning": {"effort": "low"}} if quick else {})}, timeout=ANSWER_TIMEOUT)
    choices = got.get("choices") if isinstance(got.get("choices"), list) else []
    message = choices[0].get("message") if choices and isinstance(choices[0], dict) else None
    text = str((message or {}).get("content") or "").strip() if isinstance(message, dict) else ""
    if not text:
        raise OpenRouterError("the model gave an empty answer")
    usage = got.get("usage") if isinstance(got.get("usage"), dict) else {}

    def whole(name: str) -> Optional[int]:
        v = usage.get(name)
        return int(v) if isinstance(v, (int, float)) else None

    cost = usage.get("cost")
    return {"text": text, "model": str(got.get("model") or data["model"])[:120],
            "prompt_tokens": whole("prompt_tokens"), "completion_tokens": whole("completion_tokens"),
            "cost": float(cost) if isinstance(cost, (int, float)) else None,
            "seconds": round(time.monotonic() - started, 2)}


def instructions() -> str:
    """The agent's instructions: as written on the page, or the default."""
    return str((saved() or {}).get("instructions") or "") or DEFAULT_INSTRUCTIONS
