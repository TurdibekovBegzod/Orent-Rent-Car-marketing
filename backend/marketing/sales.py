"""What the ads brought in money (Marketing → Analytics, "Reklama samarasi"): the rentals sold through the ads between
two days, their revenue, ROMI and what is left once the ad spend is taken off.

The rentals are the operations centre's own (orient-agent, another system on this server, never changed from here):
`deploy/sales-snapshot.py` reads its database read-only every minute and writes `ORIENT_SALES_FILE` — of a rental only
its day, its sum in so'm, its state, the channel its seller marked and which request («Murojaatlar») its customer's
phone belongs to. No name, phone, car or contract reaches the panel.

Which rental is the ads' (the owner, 2026-12-26) — only one whose source is known to be the ads, found by #target:

    #target #instagram   its customer's request began in Instagram Direct from an ad: the panel's seller writes such a
                         request with this source (instagram/orient.py, Meta's referral on the contact)
    #target #lead        its customer's request is a lead form's (the centre writes those itself, source «Target»)
    #target              its seller marked the rental's channel «Target», with no request to say more

A rental marked «Instagram» with no ad's request is not counted: nothing says its customer came from an ad. The count
starts on `ROMI_SINCE` (the day the owner set this rule; the rentals before it stay out, so the page began at zero),
and the ad spend it is set against is the spend of the same days from that day on.

    ROMI = (revenue − ad spend) ÷ ad spend × 100        net = revenue − ad spend

The ad account spends dollars and a rental is paid in so'm: the revenue is turned into the account's currency at the
Central Bank's rate of today (`USD_RATE` in the panel's settings when one is set; the centre's last own rate when the
bank does not answer).
"""

from __future__ import annotations

import json
import logging
import os
import time
import urllib.request
from datetime import date
from typing import Any, Dict, List, Mapping, Optional, Tuple

from django.conf import settings

logger = logging.getLogger(__name__)

TAGS = {"instagram": "#target #instagram", "form": "#target #lead"}
STAGES = ("new", "contacted", "offer", "booked", "won", "lost")      # a request's stages in «Murojaatlar», in its order
SELLER_TAG = "#target"
CBU_URL = "https://cbu.uz/uz/arkhiv-kursov-valyut/json/USD/"
RATE_KEEP = 12 * 3600
_file: Dict[str, Any] = {"mtime": None, "data": None}
_rate: Dict[str, Any] = {"at": 0.0, "value": None}


def _snapshot() -> Optional[Dict[str, Any]]:
    """The rentals' snapshot, read again only when the file changed. None: no snapshot on this server."""
    path = str(getattr(settings, "ORIENT_SALES_FILE", "") or "")
    if not path:
        return None
    try:
        mtime = os.path.getmtime(path)
        if _file["mtime"] != mtime:
            with open(path, encoding="utf-8") as f:
                _file["data"], _file["mtime"] = json.load(f), mtime
    except (OSError, ValueError) as exc:
        logger.warning("Ijaralar nusxasi o'qilmadi: %s", type(exc).__name__)
        return None
    data = _file["data"]
    return data if isinstance(data, dict) else None


def _fetch_rate() -> Optional[float]:
    """So'm for a dollar at the Central Bank of Uzbekistan today (its public list; nothing of ours is sent)."""
    try:
        with urllib.request.urlopen(urllib.request.Request(CBU_URL, headers={"Accept": "application/json"}),
                                    timeout=6) as r:
            rows = json.loads(r.read().decode("utf-8"))
        return float(str(rows[0]["Rate"]).replace(",", "."))
    except Exception as exc:                              # noqa: BLE001 — the bank is not ours: its failure is not the page's
        logger.warning("Markaziy bank kursi olinmadi: %s", type(exc).__name__)
        return None


def rate(snapshot: Mapping[str, Any]) -> Tuple[Optional[float], str]:
    """So'm for a dollar and where it is from: «set» (the panel's USD_RATE), «cbu» or «centre» (its last own rate)."""
    try:
        own = float(str(getattr(settings, "USD_RATE", "") or "").replace(" ", "").replace(",", "."))
    except ValueError:
        own = 0.0
    if own > 0:
        return own, "set"
    now = time.time()
    if now - _rate["at"] > RATE_KEEP or (_rate["value"] is None and now - _rate["at"] > 300):
        _rate["value"], _rate["at"] = _fetch_rate(), now
    if _rate["value"]:
        return _rate["value"], "cbu"
    centre = snapshot.get("usd_rate")
    return (float(centre), "centre") if centre else (None, "")


def _money(revenue: float, currency: str, usd: Optional[float]) -> Optional[float]:
    """A sum of so'm in the ad account's currency. None when it cannot be told (no rate, another currency)."""
    if currency == "UZS":
        return round(revenue, 2)
    if currency == "USD" and usd:
        return round(revenue / usd, 2)
    return None


def since_day() -> str:
    """The first day counted (YYYY-MM-DD)."""
    return str(getattr(settings, "ROMI_SINCE", "") or "2026-12-26")


def tag(r: Mapping[str, Any]) -> str:
    """A rental's tags when it is the ads', else «»."""
    lead = r.get("lead")
    lead = "form" if lead is True or lead == "ad" else str(lead or "")
    if lead in TAGS:
        return TAGS[lead]
    return SELLER_TAG if str(r.get("channel") or "").strip().lower() == "target" else ""


def _count(rows: List[Mapping[str, Any]], since: str, until: str, currency: str, usd: Optional[float],
           spend: Optional[float]) -> Dict[str, Any]:
    mine = [r for r in rows if since <= str(r.get("day") or "") <= until and r.get("status") != "cancelled" and tag(r)]
    revenue = float(sum(r.get("total") or 0 for r in mine))
    worth = _money(revenue, currency, usd)
    out: Dict[str, Any] = {"sales": len(mine), "revenue": round(revenue), "revenue_money": worth, "romi_pct": None,
                           "net": None, "cost_per_sale": None, "avg_check": round(worth / len(mine), 2) if mine and worth
                           is not None else None}
    if worth is not None and spend is not None:
        out["net"] = round(worth - spend, 2)
        if spend > 0:
            out["romi_pct"] = round((worth - spend) / spend * 100)
            out["cost_per_sale"] = round(spend / len(mine), 2) if mine else None
    by: Dict[str, List[float]] = {}
    for r in mine:
        got = by.setdefault(tag(r), [0, 0.0])
        got[0] += 1
        got[1] += float(r.get("total") or 0)
    out["channels"] = [{"channel": k, "sales": int(n), "revenue": round(v), "revenue_money": _money(v, currency, usd)}
                       for k, (n, v) in sorted(by.items(), key=lambda kv: -kv[1][1])]
    return out


def block(since: date, until: date, before: Tuple[date, date], ads: Optional[Mapping[str, Any]]) -> Optional[Dict[str, Any]]:
    """The ads' sales between two days, with the days before them. `ads`: analytics._ads of the same days (its spend
    and the people it brought each day, its currency). None: this server has no rentals' snapshot."""
    snapshot = _snapshot()
    if snapshot is None:
        return None
    first = since_day()
    rows = [r for r in snapshot.get("sales") or [] if isinstance(r, dict) and str(r.get("day") or "") >= first]
    usd, source = rate(snapshot)
    currency = str((ads or {}).get("currency") or "USD")
    a, b = max(since.isoformat(), first), until.isoformat()
    counted = [d for d in (ads or {}).get("days") or [] if a <= str(d.get("day") or "") <= b]   # the days from `first` on
    spend = round(sum(float(d.get("spend") or 0) for d in counted), 2) if ads and a <= b else None
    people = sum(int(d.get("leads") or 0) + int(d.get("conversations") or 0) for d in counted)
    now = _count(rows, a, b, currency, usd, spend)
    now["share_pct"] = round(now["sales"] / people * 100, 1) if people else None
    earlier = (ads or {}).get("previous") or {}
    was = _count(rows, before[0].isoformat(), before[1].isoformat(), currency, usd,
                 earlier.get("spend") if earlier and before[0].isoformat() >= first else None)
    was.pop("channels")
    inside = [r for r in rows if a <= str(r.get("day") or "") <= b and r.get("status") != "cancelled"]
    # the funnel of the ads' own requests in those days: how many were written, where each stands, what was sold and
    # what was called off
    asked = [q for q in snapshot.get("requests") or [] if isinstance(q, dict) and a <= str(q.get("day") or "") <= b]
    off = [r for r in rows if a <= str(r.get("day") or "") <= b and r.get("status") == "cancelled" and tag(r)]
    funnel = {"requests": len(asked),
              "kinds": {TAGS[k]: sum(1 for q in asked if q.get("kind") == k) for k in ("form", "instagram")},
              "stages": [{"key": k, "count": sum(1 for q in asked if q.get("stage") == k)} for k in STAGES],
              "sales": now["sales"], "cancelled": len(off),
              "cancelled_sum": round(float(sum(r.get("total") or 0 for r in off)))}
    return {"funnel": funnel, "currency": currency, "usd_rate": usd, "rate_source": source, "since": first, "spend": spend,
            "people": people, "all": len(inside), "unmarked": sum(1 for r in inside if not tag(r)),
            "read_at": snapshot.get("at"), "ways": {"target": {**now, "previous": was}}}


# ------------------------------------------------------------------ the cars that stand idle

DRIVEN_DAYS = 10            # a car with no rental that moved on this many of the last 30 days is in use, not standing
DRIVEN_KM = 500             # … or drove this far in them


def _driven(c: Mapping[str, Any]) -> bool:
    """No rental is written for it, but its GPS tracker shows it driving: used without a rental (a staff car, a long
    rental kept elsewhere, a rental not entered) — not a car to advertise."""
    return int(c.get("moved_days_30d") or 0) >= DRIVEN_DAYS or int(c.get("km_30d") or 0) >= DRIVEN_KM


def idle(min_days: int = 7) -> Optional[Dict[str, Any]]:
    """The working fleet's cars that are not out on a rental and whose last one ended `min_days` ago or more (or never
    was), a row for each model, the longest-standing first — for "which car to advertise". None: no snapshot here.
    A car is one of a model's; the centre's rentals are all that is known of it (a car lent out another way, kept
    back or under repair without its status changed still reads as idle)."""
    snapshot = _snapshot()
    if snapshot is None or "fleet" not in snapshot:
        return None
    fleet = [c for c in snapshot.get("fleet") or [] if isinstance(c, dict)]
    models: Dict[Tuple[str, str], Dict[str, Any]] = {}
    for c in fleet:
        key = (str(c.get("make") or "").strip().lower(), str(c.get("model") or "").strip().lower())
        m = models.setdefault(key, {"make": c.get("make"), "model": c.get("model"), "class": c.get("class"),
                                    "daily_rate": c.get("daily_rate"), "cars": 0, "rented_now": 0, "idle": 0,
                                    "never_rented": 0, "longest_idle_days": 0, "idle_days": [], "booked_ahead": 0,
                                    "rentals_30d": 0, "colors": [], "driven_without_rental": [], "no_tracker": 0})
        m["cars"] += 1
        m["rentals_30d"] += int(c.get("rentals_30d") or 0)
        if c.get("rented"):
            m["rented_now"] += 1
            continue
        days = c.get("idle_days")
        if days is not None and days < min_days:
            continue
        if _driven(c):                               # no rental written, yet it drives: not standing
            m["driven_without_rental"].append({"no_rental_days": days, "km_30d": c.get("km_30d"),
                                               "moved_days_30d": c.get("moved_days_30d")})
            continue
        m["idle"] += 1
        m["no_tracker"] += 1 if c.get("km_30d") is None else 0
        m["booked_ahead"] += 1 if c.get("booked_ahead") else 0
        if days is None:
            m["never_rented"] += 1
        else:
            m["idle_days"].append(int(days))
            m["longest_idle_days"] = max(m["longest_idle_days"], int(days))
        if c.get("color") and c["color"] not in m["colors"]:
            m["colors"].append(c["color"])
    used = [{"make": m["make"], "model": m["model"], "class": m["class"], "cars": m["driven_without_rental"]}
            for m in models.values() if m["driven_without_rental"]]
    rows = [m for m in models.values() if m["idle"]]
    for m in rows:
        m["idle_days"] = sorted(m["idle_days"], reverse=True)[:8]
        m["all_idle"] = m["idle"] == m["cars"]
        m["driven_without_rental"] = len(m["driven_without_rental"])
    rows.sort(key=lambda m: (-m["longest_idle_days"], -m["idle"]))
    out_now = sum(1 for c in fleet if c.get("rented"))
    return {"min_days": min_days, "fleet": len(fleet), "rented_now": out_now,
            "idle_cars": sum(m["idle"] for m in rows), "models": rows[:40],
            "driven_without_rental": {"cars": sum(len(u["cars"]) for u in used), "models": used},
            "read_at": snapshot.get("at")}
