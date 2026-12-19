"""Prepared Instagram posts in /opt/data/publish/posts.db (the Marketolog profile's home, like ads/store.py).

  posts  one prepared post: draft → publishing → published | failed;  draft → scheduled → publishing → …;
         draft | scheduled → discarded;  a draft expires after TTL"""

import json
import os
import secrets
import sqlite3
import time
from contextlib import closing
from datetime import datetime, timezone
from pathlib import Path

DB_PATH = Path(os.environ.get("PUBLISH_DB", "/opt/data/publish/posts.db"))
TTL = 72 * 3600          # a draft can be approved for 3 days; then it has to be prepared again

SCHEMA = """
CREATE TABLE IF NOT EXISTS posts (id TEXT PRIMARY KEY, status TEXT NOT NULL, created REAL NOT NULL,
                                  updated REAL NOT NULL, due REAL, payload TEXT NOT NULL, result TEXT);
"""


def _db() -> sqlite3.Connection:
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(DB_PATH, timeout=30, isolation_level=None)
    conn.row_factory = sqlite3.Row
    conn.executescript(SCHEMA)
    return conn


def _iso(ts: float) -> str:
    return datetime.fromtimestamp(ts, timezone.utc).strftime("%Y-%m-%d %H:%M UTC")


def create(payload: dict, due: float | None) -> str:
    now = time.time()
    with closing(_db()) as conn:
        for _ in range(5):
            post_id = "p" + secrets.token_hex(3)
            try:
                conn.execute("INSERT INTO posts VALUES (?, 'draft', ?, ?, ?, ?, NULL)",
                             (post_id, now, now, due, json.dumps(payload, ensure_ascii=False)))
                return post_id
            except sqlite3.IntegrityError:
                continue
    raise RuntimeError("could not store the post")


def get(post_id: str) -> dict | None:
    with closing(_db()) as conn:
        row = conn.execute("SELECT * FROM posts WHERE id = ?", (str(post_id or "").strip(),)).fetchone()
    if not row:
        return None
    out = dict(row)
    out["payload"] = json.loads(out["payload"])
    out["result"] = json.loads(out["result"]) if out["result"] else None
    out["expired"] = out["status"] == "draft" and out["created"] < time.time() - TTL
    return out


def claim(post_id: str, frm: str, to: str) -> bool:
    """`frm` → `to`, atomically (a draft only within TTL): two parallel calls never both win."""
    now = time.time()
    with closing(_db()) as conn:
        if frm == "draft":
            cur = conn.execute("UPDATE posts SET status = ?, updated = ? WHERE id = ? AND status = 'draft' "
                               "AND created > ?", (to, now, post_id, now - TTL))
        else:
            cur = conn.execute("UPDATE posts SET status = ?, updated = ? WHERE id = ? AND status = ?",
                               (to, now, post_id, frm))
        return cur.rowcount == 1


def finish(post_id: str, status: str, result: dict) -> None:
    with closing(_db()) as conn:
        conn.execute("UPDATE posts SET status = ?, updated = ?, result = ? WHERE id = ?",
                     (status, time.time(), json.dumps(result, ensure_ascii=False), post_id))


def due_now() -> list:
    """Scheduled posts whose time has come."""
    with closing(_db()) as conn:
        rows = conn.execute("SELECT id FROM posts WHERE status = 'scheduled' AND due <= ?", (time.time(),)).fetchall()
    return [r[0] for r in rows]


def recent(limit: int = 10) -> list:
    with closing(_db()) as conn:
        rows = conn.execute("SELECT id FROM posts ORDER BY created DESC LIMIT ?", (limit,)).fetchall()
    out = []
    for (post_id,) in rows:
        p = get(post_id)
        item = {"post_id": p["id"], "status": "expired" if p["expired"] else p["status"],
                "prepared": _iso(p["created"]), "kind": p["payload"].get("kind"),
                "when": p["payload"].get("when_text"), "caption": (p["payload"].get("caption") or "")[:80]}
        if p["result"]:
            item.update({k: v for k, v in p["result"].items() if k in ("permalink", "error", "published")})
        out.append(item)
    return out
