"""business_stats — reads the hourly snapshot the host writes from the CRM (scripts/business_snapshot.py)."""

import json
import os
import time
from datetime import datetime
from pathlib import Path

SNAPSHOT = Path(os.environ.get("BUSINESS_STATS", "/opt/data/business/orient_stats.json"))
STALE_HOURS = 3


def _fail(msg: str) -> str:
    return json.dumps({"success": False, "error": msg}, ensure_ascii=False)


def business_stats(args: dict, **kwargs) -> str:
    a = args or {}
    section = str(a.get("section") or "all").lower()
    days = int(a.get("days") or 90)
    if days not in (30, 90, 365):
        days = 90
    try:
        snap = json.loads(SNAPSHOT.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return _fail("The business numbers are not available (no CRM snapshot) — say the CRM data is not connected "
                     "and go on with the client profile.")
    age = (time.time() - datetime.fromisoformat(snap["updated_at"]).timestamp()) / 3600
    period = snap.get(f"last_{days}_days") or {}
    parts = {"fleet": {"fleet": snap.get("fleet")},
             "rentals": {f"last_{days}_days": period},
             "months": {"by_month": snap.get("by_month")},
             "availability": {"next_14_days_busy_cars": snap.get("next_14_days_busy_cars"),
                              "fleet_by_class": [{"class": c["class"], "cars": c["cars"]}
                                                 for c in (snap.get("fleet") or {}).get("by_class", [])]}}
    body = {}
    for key, value in parts.items():
        if section in ("all", key):
            body.update(value)
    out = {"success": True, "source": snap.get("source"), "currency": snap.get("currency"),
           "updated_at": snap.get("updated_at"), "age_hours": round(age, 1), **body}
    if age > STALE_HOURS:
        out["warning"] = f"The snapshot is {age:.0f} hours old — the numbers may be behind; say so."
    return json.dumps(out, ensure_ascii=False)
