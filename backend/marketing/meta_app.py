"""Marketing → Connections → Meta app: the firm's one Meta app — its App ID, App Secret (Meta signs every webhook with
it) and the webhook's verify token — kept only in the database, sealed (vault.py): none of them is in .env. And the
webhook connected from the
page: the app's Instagram webhook (callback URL, verify token, the fields Direct needs) written to Meta, and every
brand's account (or its Facebook page) subscribed to the app's messages.

The page gets the App ID (Meta shows it to anyone), whether the secret is saved (never the secret), the verify token (it
has to be typed into Meta's dashboard by hand when the webhook is set there) and what the webhook has received.
"""

from __future__ import annotations

import logging
import re
import secrets
from typing import Any, Dict, Mapping

from django.db import transaction
from django.db.models import Max

from . import graph, vault
from .brands import APP_VARS, BrandError, _say, token_of
from .checks import brands as brand_list
from .graph import MetaError
from .models import AppKey

APP_ID, APP_SECRET, VERIFY_TOKEN = APP_VARS
ID = re.compile(r"\d{5,25}")
SECRET = re.compile(r"[A-Za-z0-9]{16,128}")
VERIFY = re.compile(r"[A-Za-z0-9_\-.~]{8,128}")
WEBHOOK_FIELDS = "messages,messaging_referral,comments"  # Direct messages, a click on an ad or ig.me link, comments
DM_FIELDS = "messages,messaging_referral"

logger = logging.getLogger(__name__)


def setting(name: str) -> str:
    """One of the app's keys as saved on the page, opened; "" when it is not saved (or does not open)."""
    saved = AppKey.objects.filter(name=name).first()
    return (vault.unseal(saved.sealed, name) or "") if saved else ""


def store(values: Mapping[str, str]) -> None:
    """The app's keys given, sealed (one left empty stays as it is)."""
    with transaction.atomic():
        for name, value in values.items():
            if name in APP_VARS and value:
                AppKey.objects.update_or_create(name=name, defaults={"sealed": vault.seal(value)})


def page(env: Mapping[str, str]) -> Dict[str, Any]:
    """The app's keys as the page shows them, the webhook's address and what it has received. `env` is
    views.settings_env() (the page's keys added)."""
    from instagram.models import Contact, Message, WebhookEvent

    last = WebhookEvent.objects.aggregate(at=Max("received_at"))["at"]
    return {
        "app_id": str(env.get(APP_ID) or ""), "secret_set": bool(env.get(APP_SECRET)),
        "verify_token": str(env.get(VERIFY_TOKEN) or ""),
        "callback_url": str(env.get("META_WEBHOOK_URL") or ""), "fields": WEBHOOK_FIELDS.split(","),
        "received": {"last_at": last.isoformat(timespec="seconds") if last else None,
                     "events": WebhookEvent.objects.count(), "messages": Message.objects.count(),
                     "contacts": Contact.objects.count()},
    }


def save(env: Mapping[str, str], body: Mapping[str, Any], lang: str) -> None:
    """The app's keys as typed, sealed. A field left empty keeps what is saved; no verify token anywhere: one is made."""
    app_id = str(body.get("app_id") or "").strip()
    secret = str(body.get("app_secret") or "").strip()
    verify = str(body.get("verify_token") or "").strip()
    if app_id and not ID.fullmatch(app_id):
        raise BrandError(_say(lang, "App ID faqat raqamlardan iborat bo'ladi.", "The App ID is digits only."), "app.id")
    if secret and not SECRET.fullmatch(secret):
        raise BrandError(_say(lang, "App Secret noto'g'ri ko'rinishda (harf va raqamlar).",
                              "The App Secret does not look right (letters and digits)."), "app.secret")
    if verify and not VERIFY.fullmatch(verify):
        raise BrandError(_say(lang, "Verify token: 8 tadan ortiq harf, raqam yoki - _ . ~ belgilari.",
                              "Verify token: 8 or more letters, digits or - _ . ~."), "app.verify")
    if not app_id and not env.get(APP_ID):
        raise BrandError(_say(lang, "App ID ni kiriting.", "Fill in the App ID."), "app.id_missing")
    if not verify and not env.get(VERIFY_TOKEN):
        verify = secrets.token_urlsafe(24)
    store({APP_ID: app_id, APP_SECRET: secret, VERIFY_TOKEN: verify})


def _subscribe_brand(env: Mapping[str, str], key: str, b: Mapping[str, str]) -> Dict[str, Any]:
    """One brand's Instagram account (Instagram token) or its Facebook page (system user token) subscribed to the
    app's messages: what Direct needs for its messages to reach the webhook."""
    kind, var = token_of(env, b)
    token = str(env.get(var) or "")
    name = str(b.get("name") or key)
    out: Dict[str, Any] = {"key": key, "brand": name}
    try:
        if not token:
            raise MetaError("no token")
        if kind == "instagram":
            ig = str(b.get("ig_user_id") or "") or "me"
            graph.call("POST", f"{ig}/subscribed_apps", token, env, subscribed_fields="messages")
            try:                                     # comments too, if the token may (Direct stays subscribed if not)
                graph.call("POST", f"{ig}/subscribed_apps", token, env, subscribed_fields="messages,comments")
                out["comments"] = True
            except MetaError as exc:
                out.update(comments=False, comments_error=str(exc))
        else:
            page_id = str(b.get("page_id") or "")
            if not page_id:
                raise MetaError("no Facebook page ID")
            page_token = str(graph.call("GET", page_id, token, env, fields="access_token").get("access_token") or "")
            if not page_token:
                raise MetaError("the token does not manage the brand's Facebook page (no page token)")
            graph.call("POST", f"{page_id}/subscribed_apps", page_token, env, subscribed_fields="messages")
            try:                                     # lead forms' entries too (Direct stays subscribed if not)
                graph.call("POST", f"{page_id}/subscribed_apps", page_token, env, subscribed_fields="messages,leadgen")
                out["leads"] = True
            except MetaError as exc:
                out.update(leads=False, leads_error=str(exc))
        out["ok"] = True
    except MetaError as exc:
        out.update(ok=False, error=str(exc))
    return out


def connect(env: Mapping[str, str], lang: str) -> Dict[str, Any]:
    """The webhook written to Meta: the app's Instagram webhook (callback URL, verify token, fields) — Meta asks the
    callback URL with the verify token at once, so the site must answer it — and every brand subscribed to the app's
    messages. The app's own token is made for these calls and never kept."""
    app_id, secret = str(env.get(APP_ID) or ""), str(env.get(APP_SECRET) or "")
    verify, url = str(env.get(VERIFY_TOKEN) or ""), str(env.get("META_WEBHOOK_URL") or "")
    if not (app_id and secret and verify):
        raise BrandError(_say(lang, "Avval App ID, App Secret va Verify token'ni saqlang.",
                              "Save the App ID, the App Secret and the verify token first."), "app.not_set", 409)
    if not url.startswith("https://"):
        raise BrandError(_say(lang, "Webhook manzili https:// bilan boshlanishi kerak (PUBLIC_URL).",
                              "The webhook's address must start with https:// (PUBLIC_URL)."), "app.url", 409)
    out: Dict[str, Any] = {"callback_url": url, "fields": WEBHOOK_FIELDS.split(",")}
    try:
        app_token = str(graph.call("GET", "oauth/access_token", None, env, host=graph.base("", env), client_id=app_id,
                                   client_secret=secret, grant_type="client_credentials").get("access_token") or "")
        if not app_token:
            raise MetaError("Meta gave no app token: check the App ID and the App Secret")
        try:
            graph.call("POST", f"{app_id}/subscriptions", app_token, env, host=graph.base("", env), object="instagram",
                       callback_url=url, verify_token=verify, fields=WEBHOOK_FIELDS)
            out["app"] = {"ok": True}
        except MetaError as exc:                     # Meta does not give the app comments: Direct alone, as before
            graph.call("POST", f"{app_id}/subscriptions", app_token, env, host=graph.base("", env), object="instagram",
                       callback_url=url, verify_token=verify, fields=DM_FIELDS)
            out["app"] = {"ok": True, "comments": False, "comments_error": str(exc)}
            out["fields"] = DM_FIELDS.split(",")
    except MetaError as exc:
        out["app"] = {"ok": False, "error": str(exc)}
    if out["app"].get("ok"):                         # the page's lead forms, to the same address
        try:
            graph.call("POST", f"{app_id}/subscriptions", app_token, env, host=graph.base("", env), object="page",
                       callback_url=url, verify_token=verify, fields="leadgen")
            out["app"]["leads"] = True
        except MetaError as exc:
            out["app"].update(leads=False, leads_error=str(exc))
    out["brands"] = [_subscribe_brand(env, key, b) for key, b in brand_list(env).items()]
    logger.info("Webhook Meta'ga ulandi: ilova %s, brendlar %s", out["app"].get("ok"),
                [(b["key"], b["ok"]) for b in out["brands"]])
    return out
