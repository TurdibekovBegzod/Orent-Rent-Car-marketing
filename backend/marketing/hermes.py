"""The firm's Telegram bot run by Hermes — the agent team on this server (/srv/marketolog) — instead of this server's
own agent (agent.py).

Hermes then owns the bot: it asks Telegram for the bot's messages itself, so there is no webhook here. Who may talk to
the bot is still decided on Bot users, and nothing is restarted for it: Hermes' plugin (panel_gate.py in its repo)
calls this server for every message, before anything is answered.

    POST /api/hermes/message   what someone wrote to the bot: kept as the webhook would keep it (the sender waits on
                               Bot users if new). The answer says whether that person has access right now — Hermes
                               answers only then, and never the others.
    POST /api/hermes/answer    what Hermes answered: kept in that person's conversation, with the model, its tokens
                               and how long it took, and shown on Bot users.
    POST /api/hermes/bot       the bot saved on Marketing → Connections now (its token, id and @username): Hermes' side
                               asks every half a minute (sync-bot.sh in its repo) and moves to a bot changed here by
                               itself, so nobody has to edit its .env and restart it by hand.
    POST /api/hermes/competitors   the competitors listed on the brand: the analyst studies those first, so the list
                               is kept in one place (here) and not asked for again in the chat.

    POST /api/hermes/compare/next, …/save   the analytics page's "we and them", which the agent team makes (compare.py).

All take only a call with the key in `Authorization: Bearer …` — HERMES_KEY in this server's .env, the same value as
PANEL_KEY in Hermes' data/.env. Without HERMES_KEY nothing here is on: the calls are refused and the bot is this
server's own (webhook, agent.py).
"""

from __future__ import annotations

import hmac
from datetime import datetime, timezone as dt_timezone
from typing import Any, Dict, Mapping, Optional

from django.conf import settings
from django.utils import timezone

from . import agent, telegram
from .models import BotUser

MAX_TEXT = 20000                         # an answer's words kept (Telegram itself takes 4096 a message)
PRIVATE = ("dm", "private")
SENDER = ("username", "first_name", "last_name", "language")


def authorized(header: str) -> bool:
    """Whether the call carries this server's Hermes key."""
    key = str(getattr(settings, "HERMES_KEY", "") or "")
    scheme, _, given = str(header or "").partition(" ")
    return bool(key) and scheme.lower() == "bearer" and hmac.compare_digest(key.encode(), given.strip().encode())


def _id(value: Any) -> Optional[int]:
    try:
        tid = int(str(value))
    except (TypeError, ValueError):
        return None
    return tid if tid > 0 else None


def _count(value: Any) -> Optional[int]:
    return int(value) if isinstance(value, (int, float)) and not isinstance(value, bool) and 0 <= value < 2**31 else None


def _amount(value: Any) -> Optional[float]:
    return float(value) if isinstance(value, (int, float)) and not isinstance(value, bool) and 0 <= value < 10**4 else None


def message(body: Mapping[str, Any]) -> Dict[str, Any]:
    """A message Hermes got for the bot. In a private chat it is kept with its sender (new ones wait on Bot users); in
    a group only the sender's access is looked up. {"allowed"}: whether Hermes may answer this person now."""
    tid = _id(body.get("telegram_id"))
    if tid is None:
        return {"allowed": False}
    if str(body.get("chat_type") or "dm") in PRIVATE:
        known = BotUser.objects.filter(telegram_id=tid).first()
        info = (known.data or {}) if known else {}
        # what Hermes could not tell of the sender stays as it was known
        said = {k: str(body.get(k) or info.get(k) or "")[: telegram.MAX_NAME] for k in SENDER}
        sender = {"id": tid, "username": said["username"], "first_name": said["first_name"],
                  "last_name": said["last_name"], "language_code": said["language"]}
        when = body.get("date")
        at = datetime.fromtimestamp(when, tz=dt_timezone.utc) if isinstance(when, int) and when > 0 else timezone.now()
        kind = str(body.get("kind") or "text")
        text = str(body.get("text") or "")[:MAX_TEXT]
        mid = _id(body.get("message_id"))
        msg: Dict[str, Any] = {"message_id": mid, "text": text} if kind == "text" else \
            {"message_id": mid, "caption": text, **({kind: True} if kind in telegram.KINDS else {})}
        telegram._seen(sender, at, msg)
    return {"allowed": telegram.allowed(tid)}


def bot(body: Mapping[str, Any]) -> Dict[str, Any]:
    """The bot Hermes is to run: the one saved on Marketing → Connections ({"token": ""} when none is)."""
    kept = telegram.saved() or {}
    return {"token": str(kept.get("token") or ""), "id": kept.get("id"), "username": str(kept.get("username") or "")}


def competitors(body: Mapping[str, Any]) -> Dict[str, Any]:
    """The competitors listed on the brand (Marketing → Connections → Brands), for the analyst's competitor work: the
    brand whose Instagram is `instagram`, else the first one. Usernames only — nothing of the brand's ids or token."""
    from . import brands                                     # brands imports checks, which reads the settings
    found, _ = brands.opened()
    want = str(body.get("instagram") or "").strip().lstrip("@").lower()
    chosen = next((b for b in found.values() if want and str(b.get("instagram") or "").lstrip("@").lower() == want),
                  next(iter(found.values()), {}))
    return {"competitors": brands.listed(chosen.get("competitors"))[: brands.MAX_COMPETITORS],
            "brand": str(chosen.get("name") or "")}


def funnel(body: Mapping[str, Any]) -> Dict[str, Any]:
    """What the ads brought between two days, for Hermes' analyst (its sales_funnel tool): the #target funnel — the
    requests written, where each stands, the rentals sold and called off — their revenue, ROMI and what is left once
    the ad spend is taken off (sales.py), with the ad account's own totals of those days. {"since", "until"}
    YYYY-MM-DD, or {"days"} (the last N days up to today; 30 when nothing is given). Numbers only: no customer."""
    from datetime import timedelta

    from django.utils import timezone

    from . import analytics
    from .views import settings_env

    today = timezone.localdate()
    try:
        if body.get("since") or body.get("until"):
            since, until = analytics.span_of(str(body.get("since") or ""), str(body.get("until") or today.isoformat()))
        else:
            days = max(1, min(int(body.get("days") or 30), analytics.MAX_SPAN))
            since, until = today - timedelta(days=days - 1), today
    except (analytics.SpanError, TypeError, ValueError) as exc:
        return {"found": False, "error": f"bad days: {exc}"}
    got = analytics.period(settings_env(), str(body.get("brand") or "")[:120], since, until)
    sales, ads = got.get("sales"), got.get("ads") or {}
    if sales is None:
        return {"found": False, "error": "no rentals' snapshot or no ad account on the panel", "errors": got.get("errors")}
    way = sales["ways"]["target"]
    return {"found": True, "brand": got.get("brand"), "since": got["since"], "until": got["until"], "days": got["days"],
            "counted_from": sales.get("since"), "currency": sales.get("currency"), "usd_rate": sales.get("usd_rate"),
            "rate_source": sales.get("rate_source"),
            "ad_spend_counted": sales.get("spend"), "people_from_ads_counted": sales.get("people"),
            "ad_account_whole_span": {k: (ads.get("totals") or {}).get(k) for k in
                                      ("spend", "people", "leads", "conversations", "clicks", "reach", "active")},
            "funnel": sales.get("funnel"),
            "sales": {k: way.get(k) for k in ("sales", "revenue", "revenue_money", "romi_pct", "net", "cost_per_sale",
                                             "avg_check", "share_pct")},
            "by_tag": way.get("channels"), "previous": way.get("previous"),
            "rentals_in_span": sales.get("all"), "rentals_without_target": sales.get("unmarked")}


def idle(body: Mapping[str, Any]) -> Dict[str, Any]:
    """The cars of the working fleet that stand idle, for Hermes' analyst (its idle_cars tool): each model with how
    many of its cars are not rented and for how long. {"min_days"}: idle that long or more (7). No plate, no owner."""
    from . import sales

    try:
        least = max(1, min(int(body.get("min_days") or 7), 365))
    except (TypeError, ValueError):
        least = 7
    got = sales.idle(least)
    return {"found": True, **got} if got else {"found": False, "error": "no fleet snapshot on the panel"}


def answer(body: Mapping[str, Any]) -> Dict[str, Any]:
    """What Hermes answered someone, kept in their conversation. {"kept"}: false for someone who never wrote to the bot
    in a private chat, or an answer without words."""
    tid = _id(body.get("telegram_id"))
    text = str(body.get("text") or "").strip()[:MAX_TEXT]
    error = str(body.get("error") or "")[:300]
    user = BotUser.objects.filter(telegram_id=tid).first() if tid else None
    if user is None or not (text or error):
        return {"kept": False}
    agent._keep(user, text, kind="text" if text else "failed", ok=not error, error=error,
                message_id=_id(body.get("message_id")),
                got={"model": str(body.get("model") or "")[:120], "prompt_tokens": _count(body.get("prompt_tokens")),
                     "completion_tokens": _count(body.get("completion_tokens")), "cost": _amount(body.get("cost")),
                     "seconds": _amount(body.get("seconds"))})
    return {"kept": True}
