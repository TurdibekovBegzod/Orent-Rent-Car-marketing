#!/usr/bin/env python3
"""Orient Agent (avto ijara CRM) → data/business/orient_stats.json: the team's business numbers, read-only.

Runs on the host from root's cron every hour (the CRM's database belongs to the `claude` user, the Marketolog
container can't see it). Opens the SQLite file read-only (mode=ro) and writes only aggregates: the fleet by class and
model, rentals and revenue by model / class / branch / month, the average length, the cars free in the next days.
No customer, phone, passport or plate leaves the CRM. The business_stats tool (plugins/shared/business) reads the file.
"""
import json
import os
import sqlite3
import sys
import tempfile
from datetime import datetime, timedelta, timezone
from pathlib import Path

DB = os.environ.get("ORIENT_AGENT_DB", "/home/claude/orient-agent-data/orient-agent.db")
OUT = Path(os.environ.get("BUSINESS_STATS_OUT", "/home/ubuntu/marketolog/data/business/orient_stats.json"))
LIVE = "status != 'cancelled'"


def rows(db, sql, **p):
    return [dict(r) for r in db.execute(sql, p)]


def window(db, days):
    since = (datetime.now() - timedelta(days=days)).strftime("%Y-%m-%d")
    base = f"FROM bookings b JOIN cars c ON c.id = b.car_id WHERE b.start_at >= :s AND b.{LIVE}"
    total = rows(db, f"SELECT COUNT(*) AS rentals, COALESCE(SUM(b.total),0) AS revenue, ROUND(AVG(b.days),1) AS avg_days, "
                     f"ROUND(100.0*AVG(CASE WHEN b.days >= 25 THEN 1 ELSE 0 END),1) AS pct_25plus_days {base}", s=since)[0]
    by = lambda col, lim: rows(db, f"SELECT {col} AS name, COUNT(*) AS rentals, COALESCE(SUM(b.total),0) AS revenue, "
                                   f"ROUND(AVG(b.days),1) AS avg_days {base} GROUP BY 1 ORDER BY rentals DESC LIMIT {lim}", s=since)
    cancelled = rows(db, "SELECT COUNT(*) AS n FROM bookings WHERE start_at >= :s AND status = 'cancelled'", s=since)[0]["n"]
    return {"since": since, **total, "cancelled": cancelled,
            "by_model": by("c.make || ' ' || c.model", 20),
            "by_class": by("COALESCE(NULLIF(c.class,''),'-')", 10),
            "by_branch": by("COALESCE(NULLIF(b.branch,''),'-')", 10),
            "by_weekday_start": by("CASE strftime('%w', b.start_at) WHEN '0' THEN 'Yakshanba' WHEN '1' THEN 'Dushanba' "
                                   "WHEN '2' THEN 'Seshanba' WHEN '3' THEN 'Chorshanba' WHEN '4' THEN 'Payshanba' "
                                   "WHEN '5' THEN 'Juma' ELSE 'Shanba' END", 7)}


def main():
    db = sqlite3.connect(f"file:{DB}?mode=ro", uri=True, timeout=10)
    db.row_factory = sqlite3.Row
    active = "COALESCE(c.archived,0) = 0"
    fleet = {
        "active_cars": rows(db, f"SELECT COUNT(*) AS n FROM cars c WHERE {active}")[0]["n"],
        "by_class": rows(db, f"SELECT COALESCE(NULLIF(class,''),'-') AS class, COUNT(*) AS cars, MIN(daily_rate) AS day_from, "
                             f"MAX(daily_rate) AS day_to, MIN(deposit) AS deposit_from, MAX(deposit) AS deposit_to, "
                             f"MIN(km_limit_per_day) AS km_day_from, MAX(km_limit_per_day) AS km_day_to "
                             f"FROM cars c WHERE {active} GROUP BY 1 ORDER BY cars DESC"),
        "by_model": rows(db, f"SELECT make || ' ' || model AS model, COALESCE(NULLIF(class,''),'-') AS class, COUNT(*) AS cars, "
                             f"MIN(daily_rate) AS day_from, MAX(daily_rate) AS day_to FROM cars c WHERE {active} "
                             f"GROUP BY 1, 2 ORDER BY cars DESC"),
    }
    today = datetime.now().strftime("%Y-%m-%d")
    busy = []
    for d in range(0, 14):
        day = (datetime.now() + timedelta(days=d)).strftime("%Y-%m-%d")
        n = rows(db, f"SELECT COALESCE(NULLIF(c.class,''),'-') AS class, COUNT(DISTINCT b.car_id) AS busy FROM bookings b "
                     f"JOIN cars c ON c.id = b.car_id WHERE b.{LIVE} AND date(b.start_at) <= :d AND date(b.end_at) >= :d "
                     f"GROUP BY 1", d=day)
        busy.append({"date": day, "busy_by_class": {r["class"]: r["busy"] for r in n}})
    months = rows(db, f"SELECT substr(start_at,1,7) AS month, COUNT(*) AS rentals, COALESCE(SUM(total),0) AS revenue, "
                      f"ROUND(AVG(days),1) AS avg_days FROM bookings WHERE start_at >= :s AND {LIVE} GROUP BY 1 ORDER BY 1",
                  s=(datetime.now() - timedelta(days=400)).strftime("%Y-%m-01"))
    snap = {"source": "orient-agent (CRM), read-only aggregates", "currency": "UZS (so'm)",
            "updated_at": datetime.now(timezone.utc).isoformat(timespec="seconds"), "today": today,
            "fleet": fleet, "last_30_days": window(db, 30), "last_90_days": window(db, 90),
            "last_365_days": window(db, 365), "by_month": months, "next_14_days_busy_cars": busy}
    OUT.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=OUT.parent, suffix=".tmp")
    with os.fdopen(fd, "w", encoding="utf-8") as f:
        json.dump(snap, f, ensure_ascii=False, indent=1)
    os.chmod(tmp, 0o644)
    os.chown(tmp, OUT.parent.stat().st_uid, OUT.parent.stat().st_gid)
    os.replace(tmp, OUT)
    print(f"ok: {OUT} ({OUT.stat().st_size} bytes)")


if __name__ == "__main__":
    sys.exit(main())
