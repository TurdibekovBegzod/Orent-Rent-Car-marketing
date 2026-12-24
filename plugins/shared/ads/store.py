"""Prepared boosts and the ad actions taken, in /opt/data/ads/ads.db (the Marketolog profile's home, so the
targetolog worker that prepares a boost and Marketolog that activates it read the same rows).

  boosts   one prepared boost: prepared → activating → active | failed;  prepared → discarded (or expired after TTL).
           prepared = a plan; its campaign is made only while activating (Meta's call limit puts it back). A
           campaign the user asked to be made paused is prepared too, with its ids and a snapshot in the payload
  actions  pause / activate / discard log: when, what, why"""

import json
import os
import secrets
import sqlite3
import time
from contextlib import closing
from datetime import datetime, timezone
from pathlib import Path

DB_PATH = Path(os.environ.get("ADS_DB", "/opt/data/ads/ads.db"))
TTL = 72 * 3600          # a prepared boost can be activated for 3 days; then it has to be prepared again

SCHEMA = """
CREATE TABLE IF NOT EXISTS boosts (id TEXT PRIMARY KEY, status TEXT NOT NULL, created REAL NOT NULL,
                                   updated REAL NOT NULL, payload TEXT NOT NULL, result TEXT);
CREATE TABLE IF NOT EXISTS actions (id INTEGER PRIMARY KEY AUTOINCREMENT, t REAL NOT NULL, action TEXT NOT NULL,
                                    object_id TEXT, details TEXT);
"""


def _db() -> sqlite3.Connection:
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(DB_PATH, timeout=30, isolation_level=None)
    conn.row_factory = sqlite3.Row
    conn.executescript(SCHEMA)
    return conn


def _iso(ts: float) -> str:
    return datetime.fromtimestamp(ts, timezone.utc).strftime("%Y-%m-%d %H:%M UTC")


def create(payload: dict) -> str:
    now = time.time()
    with closing(_db()) as conn:
        for _ in range(5):
            boost_id = secrets.token_hex(3)
            try:
                conn.execute("INSERT INTO boosts VALUES (?, 'prepared', ?, ?, ?, NULL)",
                             (boost_id, now, now, json.dumps(payload, ensure_ascii=False)))
                return boost_id
            except sqlite3.IntegrityError:
                continue
    raise RuntimeError("could not store the boost")


def get(boost_id: str) -> dict | None:
    with closing(_db()) as conn:
        row = conn.execute("SELECT * FROM boosts WHERE id = ?", (str(boost_id or "").strip(),)).fetchone()
    if not row:
        return None
    out = dict(row)
    out["payload"] = json.loads(out["payload"])
    out["result"] = json.loads(out["result"]) if out["result"] else None
    out["expired"] = out["status"] == "prepared" and out["created"] < time.time() - TTL
    return out


def claim(boost_id: str, to: str) -> bool:
    """prepared → `to`, atomically and only within TTL: two parallel calls never both win."""
    now = time.time()
    with closing(_db()) as conn:
        cur = conn.execute("UPDATE boosts SET status = ?, updated = ? WHERE id = ? AND status = 'prepared' "
                           "AND created > ?", (to, now, boost_id, now - TTL))
        return cur.rowcount == 1


def update(boost_id: str, payload: dict) -> None:
    """Keep what was added to a boost: the ids of the campaign made after the user's button."""
    with closing(_db()) as conn:
        conn.execute("UPDATE boosts SET payload = ?, updated = ? WHERE id = ?",
                     (json.dumps(payload, ensure_ascii=False), time.time(), boost_id))


def finish(boost_id: str, status: str, result: dict) -> None:
    with closing(_db()) as conn:
        conn.execute("UPDATE boosts SET status = ?, updated = ?, result = ? WHERE id = ?",
                     (status, time.time(), json.dumps(result, ensure_ascii=False), boost_id))


def recent(limit: int = 10) -> list:
    """The latest boosts, short: for ads_report and for errors that list what can be activated. status failed =
    the user approved it and Meta refused to start it (`error`)."""
    with closing(_db()) as conn:
        rows = conn.execute("SELECT id FROM boosts ORDER BY created DESC LIMIT ?", (limit,)).fetchall()
    out = []
    for (boost_id,) in rows:
        b = get(boost_id)
        p = b["payload"]
        shows, result = p.get("post") or {}, b["result"] or {}
        item = {"boost_id": b["id"], "status": "expired" if b["expired"] else b["status"],
                "prepared": _iso(b["created"]), "post": shows.get("url") or shows.get("label"), "goal": p.get("goal"),
                "total_limit": p.get("total_text"), "campaign_id": p.get("campaign_id")}
        if b["status"] == "prepared" and not p.get("campaign_id"):
            item["note"] = "a plan only: no campaign exists in the ad account until the user confirms"
        elif b["status"] == "prepared":
            item["note"] = ("its campaign is made and PAUSED in the ad account: it runs only when the user says to "
                            "switch it on (ads_activate start active, a new button)")
        if b["status"] != "prepared":
            item["changed"] = _iso(b["updated"])
        if result.get("error"):                 # approved, but Meta did not start it: its own words, with the fix
            item["error"] = result["error"]
        if result.get("ends"):
            item["ends"] = result["ends"]
        out.append(item)
    return out


def log_action(action: str, object_id: str, details: dict) -> None:
    try:
        with closing(_db()) as conn:
            conn.execute("INSERT INTO actions (t, action, object_id, details) VALUES (?, ?, ?, ?)",
                         (time.time(), action, object_id, json.dumps(details, ensure_ascii=False)))
    except sqlite3.Error:
        pass
