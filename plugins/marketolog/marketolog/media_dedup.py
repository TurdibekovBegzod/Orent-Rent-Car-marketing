"""Drop `MEDIA:<path>` lines for files a Kanban worker already delivered. A worker lists its files in
kanban_complete `artifacts`; the gateway notifier uploads them to the chat with the "done" ping. When Marketolog then
repeats the file as a MEDIA line, the user gets it twice — so such lines are removed here. A file that was not
delivered as an artifact keeps its MEDIA line (it is the only delivery). Never raises."""

import os
import re
import sqlite3
from pathlib import Path

MEDIA = re.compile(r"^[ \t>*`-]*MEDIA:\s*`?([^\s`]+)`?[ \t]*$", re.M)


def _kanban_db() -> Path:
    return Path(os.environ.get("HERMES_KANBAN_DB") or "/opt/data/kanban.db")


def _delivered(path: str) -> bool:
    db = _kanban_db()
    if not db.is_file():
        return False
    con = sqlite3.connect(f"file:{db}?mode=ro", uri=True, timeout=2)
    try:
        row = con.execute("SELECT 1 FROM task_events WHERE kind IN ('completed', 'review_requested') "
                          "AND payload LIKE ? LIMIT 1", (f'%"artifacts"%{path}%',)).fetchone()
        return row is not None
    finally:
        con.close()


def strip_delivered(text):
    """Text without MEDIA lines of already-delivered artifacts, or None when nothing changed."""
    try:
        if not isinstance(text, str) or "MEDIA:" not in text:
            return None
        drop = [m for m in MEDIA.finditer(text) if _delivered(m.group(1))]
        if not drop:
            return None
        out, last = [], 0
        for m in drop:
            out.append(text[last:m.start()])
            last = m.end() + (1 if text[m.end():m.end() + 1] == "\n" else 0)
        result = re.sub(r"\n{3,}", "\n\n", "".join(out) + text[last:]).rstrip()
        return result or "[SILENT]"     # only the file was in the answer — it already reached the chat
    except Exception:
        return None
