#!/usr/bin/env python3
"""The rentals the company's operations centre (orient-agent) wrote itself, as a small JSON file the marketing panel
reads to say what the ads brought (backend/marketing/sales.py: sales, revenue, ROMI). Run every minute by
rentcar-fleet.timer, after the fleet's snapshot:

    python3 sales-snapshot.py /home/orient-agent/data/orient-agent.db /var/lib/rentcar-fleet/sales.json

That system is a working one and nothing of it is changed: its database is opened READ-ONLY (SQLite `mode=ro`), two
SELECTs are run and the connection is closed. Of a rental only this leaves it: the day it was written (Tashkent), its
sum in so'm, its state, the channel its seller marked ("Target", "Instagram" …) and whether its customer's phone is
the phone of a request written before it — "instagram" when that request's source carries #target and #instagram (a
Direct conversation that began from an ad), "form" when it is an ad's otherwise («Target», the centre's own lead-form
requests, or #target), "other" when it is not an ad's (wrote by themselves), "" when there is none. Never a name, a phone, a car, a contract or
a seller: the phones are compared here and only that word is written. And of the ads' requests themselves, for the
funnel: the day each was written, its kind ("form" / "instagram") and its stage there (new, contacted, offer, booked,
won, lost) — again no name, phone or note. And the working fleet for "which car stands idle": of each car in work its
make, model, class, colour, year and daily price, whether it is out on a rental now, whether one is booked ahead, how
many days ago its last rental ended, how many rentals it had in the last 30 days, and what its GPS tracker says of
those 30 days — the kilometres driven and on how many days it moved (a car with no rental that drives every day is not
standing: it is used without a rental written) — never a plate, an id, an owner or where it stands. Rentals brought in from the old sheet carry no channel and are left
out. The file is written whole and then moved into place. Standard library only.
"""

import json
import os
import re
import sqlite3
import sys
import time
from datetime import datetime, timedelta, timezone

DAYS = 800                                   # how far back rentals are taken
TASHKENT = timezone(timedelta(hours=5))


def _phone(text) -> str:
    digits = re.sub(r"\D", "", str(text or ""))
    return digits[-9:] if len(digits) >= 9 else ""


def _local(days: int) -> str:
    """A moment `days` from now as the centre writes a rental's times: Tashkent, "2026-12-25 22:51"."""
    return (datetime.now(TASHKENT) + timedelta(days=days)).strftime("%Y-%m-%d %H:%M")


def _since(stamp):
    """Whole days since a Tashkent moment ("2026-12-25 22:51"); None: never, or not a time."""
    try:
        at = datetime.strptime(str(stamp)[:16].replace("T", " "), "%Y-%m-%d %H:%M").replace(tzinfo=TASHKENT)
    except ValueError:
        return None
    return max(0, (datetime.now(TASHKENT) - at).days)


ORDER = ["other", "form", "instagram"]


def _kind(source) -> str:
    """A request's source read: «Target» / #target is an ad's; with #instagram it began in Direct from an ad."""
    text = str(source or "").lower()
    if "target" not in text:
        return "other"
    return "instagram" if "instagram" in text else "form"


def _day(stamp) -> str:
    """The Tashkent day of a moment the centre wrote in UTC ("2026-12-25T18:34:08.644Z")."""
    try:
        at = datetime.strptime(str(stamp)[:19], "%Y-%m-%dT%H:%M:%S").replace(tzinfo=timezone.utc)
    except ValueError:
        return str(stamp)[:10]
    return at.astimezone(TASHKENT).date().isoformat()


def read(db_path: str) -> dict:
    con = sqlite3.connect(f"file:{db_path}?mode=ro", uri=True, timeout=5)
    try:
        con.execute("PRAGMA query_only = ON")
        leads = {}                                   # phone → (the earliest moment, the best kind among its requests)
        requests = []                                # the ads' requests: day, kind, stage
        for phone, at, source, stage in con.execute("SELECT phone, created_at, source, stage FROM leads"):
            if _kind(source) != "other":
                requests.append({"day": _day(at), "kind": _kind(source), "stage": str(stage or "")})
            key = _phone(phone)
            if key:
                first, kind = leads.get(key, (str(at), "other"))
                leads[key] = (min(first, str(at)), max(kind, _kind(source), key=ORDER.index))
        since = (datetime.now(timezone.utc) - timedelta(days=DAYS)).strftime("%Y-%m-%dT%H:%M:%S")
        found = con.execute(
            "SELECT b.created_at, b.total, b.status, b.channel, c.phone, c.phone2 FROM bookings b "
            "LEFT JOIN customers c ON c.id = b.customer_id WHERE b.source = 'app' AND b.created_at >= ?", (since,)
        ).fetchall()
        cars = con.execute(
            "SELECT c.make, c.model, c.class, c.color, c.year, c.daily_rate, "
            " (SELECT MAX(COALESCE(b.returned_at, b.end_at)) FROM bookings b WHERE b.car_id = c.id "
            "   AND b.status IN ('completed', 'active') AND b.start_at <= :now), "
            " (SELECT COUNT(*) FROM bookings b WHERE b.car_id = c.id AND b.status = 'active'), "
            " (SELECT COUNT(*) FROM bookings b WHERE b.car_id = c.id AND b.status = 'confirmed' AND b.start_at > :now), "
            " (SELECT COUNT(*) FROM bookings b WHERE b.car_id = c.id AND b.status IN ('completed', 'active') "
            "   AND b.start_at >= :month), "
            " (SELECT ROUND(SUM(MAX(g.end_km - g.start_km, 0))) FROM gps_daily g JOIN gps_units u ON u.unit_id = g.unit_id "
            "   WHERE u.car_id = c.id AND g.day >= :day), "
            " (SELECT COUNT(*) FROM gps_daily g JOIN gps_units u ON u.unit_id = g.unit_id "
            "   WHERE u.car_id = c.id AND g.day >= :day AND g.end_km - g.start_km > 20) "
            "FROM cars c WHERE c.archived = 0 AND c.status = 'active' ORDER BY c.make, c.model",
            {"now": _local(0), "month": _local(-30), "day": _local(-30)[:10]}).fetchall()
        rate = con.execute("SELECT usd_rate FROM payments WHERE usd_rate IS NOT NULL AND voided_at IS NULL "
                           "ORDER BY paid_at DESC LIMIT 1").fetchone()
    finally:
        con.close()
    sales = []
    for made, total, status, channel, phone, phone2 in found:
        hits = [leads[k] for k in (_phone(phone), _phone(phone2)) if k and k in leads and str(made) >= leads[k][0]]
        lead = max((kind for _, kind in hits), key=ORDER.index) if hits else ""
        sales.append({"day": _day(made), "total": round(float(total or 0)), "status": str(status or ""),
                      "channel": str(channel or ""), "lead": lead})
    fleet = []
    for make, model, klass, color, year, price, last, out, ahead, month, km, moved in cars:
        fleet.append({"make": str(make or "").strip(), "model": str(model or "").strip(), "class": str(klass or ""),
                      "color": str(color or ""), "year": year, "daily_rate": round(float(price or 0)),
                      "rented": bool(out), "booked_ahead": bool(ahead), "idle_days": _since(last),
                      "rentals_30d": int(month or 0),
                      # the tracker's 30 days: None when it has no tracker or no record of them
                      "km_30d": int(km) if km is not None else None, "moved_days_30d": int(moved or 0)})
    return {"at": time.time(), "usd_rate": float(rate[0]) if rate and rate[0] else None, "sales": sales,
            "requests": requests, "fleet": fleet}


def main() -> int:
    if len(sys.argv) != 3:
        print(__doc__)
        return 2
    db_path, out_path = sys.argv[1], sys.argv[2]
    data = read(db_path)
    tmp = f"{out_path}.{os.getpid()}.tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False)
    os.chmod(tmp, 0o640)
    os.replace(tmp, out_path)
    return 0


if __name__ == "__main__":
    sys.exit(main())
