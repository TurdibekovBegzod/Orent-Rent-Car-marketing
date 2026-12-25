#!/usr/bin/env python3
"""The working fleet of the company's operations centre (orient-agent), as a small JSON file the marketing panel reads
(backend/instagram/orient.py: the seller's car search). Run every minute by rentcar-fleet.timer:

    python3 fleet-snapshot.py /home/orient-agent/data/orient-agent.db /var/lib/rentcar-fleet/catalog.json

That system is a working one and nothing of it is changed: its database is opened READ-ONLY (SQLite `mode=ro`; in WAL
mode a reader never blocks its writers), one SELECT is run and the connection is closed. Only the cars in work are
taken (`archived = 0 AND status = 'active'` — the same rule as its own price list for a customer's login) and only what
a customer may be told: make, model, colour, class, year, seats, transmission, fuel, daily price, deposit, the daily km
limit, the price of a kilometre over it and the least days. Never a plate, an id, an owner, where a car is or who has it.
The file is written whole and then moved into place, so the panel never reads half of it. Standard library only.
"""

import json
import os
import sqlite3
import sys
import time

FIELDS = ("make", "model", "color", "class", "year", "seats", "transmission", "fuel", "daily_rate", "deposit",
          "km_limit_per_day", "extra_km_price", "min_days")


def rows(db_path: str) -> list:
    con = sqlite3.connect(f"file:{db_path}?mode=ro", uri=True, timeout=5)
    try:
        con.execute("PRAGMA query_only = ON")
        have = {r[1] for r in con.execute("PRAGMA table_info(cars)")}
        cols = [f for f in FIELDS if f in have]
        found = con.execute(f"SELECT {', '.join(chr(34) + c + chr(34) for c in cols)} FROM cars "
                            "WHERE archived = 0 AND status = 'active' ORDER BY make, model").fetchall()
    finally:
        con.close()
    out = []
    for r in found:
        car = dict(zip(cols, r))
        car["km_limit"] = car.pop("km_limit_per_day", None)
        out.append(car)
    return out


def main() -> int:
    if len(sys.argv) != 3:
        print(__doc__)
        return 2
    db_path, out_path = sys.argv[1], sys.argv[2]
    cars = rows(db_path)
    tmp = f"{out_path}.{os.getpid()}.tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump({"at": time.time(), "cars": cars}, f, ensure_ascii=False)
    os.chmod(tmp, 0o640)
    os.replace(tmp, out_path)
    return 0


if __name__ == "__main__":
    sys.exit(main())
