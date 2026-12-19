"""Team room: the team's Telegram group (TELEGRAM_TEAM_GROUP in data/.env) shows every Kanban job as a conversation,
whichever chat the order came from (the Marketolog bot's private chat, the group itself, the dashboard).

The workers talk there themselves, like colleagues, with their team_post tool (common/team_chat.py) — that they took
the task, what they found or fixed. This module adds the board's facts, each in its speaker's own bot:
  Marketolog — the new order in a few words and who got what ("@copywriter_bot — 2 ta reklama matni"); its review
               notes when it sends a task back; "hammasi tayyor" when every task of the order is finished;
  the worker — "Topshiriqni oldim — <title>" the moment it takes the task (code, so it never depends on the model);
               its question when it is blocked; when it finishes, its summary (only if it said nothing during the
               work), its result (metadata.text) and its files (for an order from another chat — for one from the
               group itself Hermes already posts the files there).

Runs in the gateway, inside the live_status thread (a tick every few seconds), reading the Kanban board read-only.
Starts from the board's current end — no backlog after a restart. Plain text, no Markdown. Never raises."""

import json
import logging
import os
import re
import sqlite3
import time
from pathlib import Path

from .common import team_chat
from .common.team_chat import group_id, handle, say, send_file

logger = logging.getLogger(__name__)

KANBAN_DB = Path(os.environ.get("HERMES_KANBAN_DB") or "/opt/data/kanban.db")
STATE_FILE = team_chat.PROGRESS_DIR / "_team_room.json"
ACTIVE = {"triage", "todo", "ready", "running", "blocked", "review"}
GOAL_PREFIXES = ("butun vazifa:", "umumiy maqsad:", "maqsad:", "goal:", "the goal:")
TEXT_LIMIT = 3800                 # one Telegram message holds 4096 characters
TEXT_PARTS = 2                    # a long result: at most two messages, the rest is in the final answer
SETTLE = 8                        # Marketolog creates an order's tasks seconds apart — announce them together
# The group is for people: a goal line Marketolog still wrote in English is left out rather than shown
ENGLISH = re.compile(r"\b(the|wants?|user|and|with|for|of|is|are|how|what|show|make|needs?|about|from|this)\b", re.I)


def _goal(body: str) -> str:
    for line in (body or "").splitlines():
        line = line.strip().strip("*").strip()
        if not line:
            continue
        low = line.lower()
        for prefix in GOAL_PREFIXES:
            if low.startswith(prefix):
                line = line[len(prefix):].strip()
                break
        line = line.rstrip(".")
        if len(set(w.lower() for w in ENGLISH.findall(line))) >= 2:
            return ""
        return line[:200] + ("…" if len(line) > 200 else "")
    return ""


def _short(text: str, limit: int) -> str:
    """At most `limit` characters, cut at a line or sentence end (never mid-word)."""
    text = (text or "").strip()
    if len(text) <= limit:
        return text
    cut = text[:limit]
    for sep in ("\n", ". ", "; ", " "):
        at = cut.rfind(sep)
        if at > limit // 2:
            return cut[:at + (1 if sep != "\n" else 0)].rstrip() + " …"
    return cut + "…"


def _origin(con, task_id: str, gid: str) -> tuple:
    """(chat_id or None, where) of the chat the order came from."""
    row = con.execute("SELECT chat_id, chat_type FROM kanban_notify_subs WHERE task_id = ? AND platform = 'telegram' "
                      "LIMIT 1", (task_id,)).fetchone()
    if not row:
        return None, "dashboard"
    chat_id, chat_type = str(row[0]), (row[1] or "").lower()
    if chat_id == gid:
        return chat_id, "group"
    if chat_type in ("dm", "private", "direct"):
        return chat_id, "dm"
    return chat_id, "other"


def _run(con, run_id, task_id: str) -> dict:
    row = None
    if run_id:
        row = con.execute("SELECT summary, metadata FROM task_runs WHERE id = ?", (run_id,)).fetchone()
    if not row:
        row = con.execute("SELECT summary, metadata FROM task_runs WHERE task_id = ? ORDER BY id DESC LIMIT 1",
                          (task_id,)).fetchone()
    if not row:
        return {}
    try:
        meta = json.loads(row[1]) if row[1] else {}
    except ValueError:
        meta = {}
    return {"summary": row[0] or "", "text": meta.get("text") or "", "artifacts": meta.get("artifacts") or []}


def _announce(con, created: list, gid: str, state: dict) -> None:
    """Marketolog, in a few words: the new order and who got what."""
    by_origin = {}
    for task_id, title, body, assignee, payload in created:
        chat_id, where = _origin(con, task_id, gid)
        by_origin.setdefault((chat_id, where), []).append((task_id, title, body, assignee, payload))
    for (chat_id, where), tasks in by_origin.items():
        goal = _goal(tasks[0][2])
        source = {"dm": " (shaxsiy chatdan)", "dashboard": " (dashboard'dan)"}.get(where, "")
        lines = [f"Yangi topshiriq{source}" + (f": {goal}." if goal else ".")]
        for task_id, title, _, assignee, payload in tasks:
            after = ""
            parents = payload.get("parents") or []
            if parents:
                who = [r[0] for p in parents for r in con.execute("SELECT assignee FROM tasks WHERE id = ?", (p,))]
                names = [team_chat.AGENTS.get(w, ("", w))[1] for w in who if w]
                after = f" ({', '.join(names)} tayyorlagach)" if names else ""
            lines.append(f"{handle(assignee) if assignee else 'Jamoa'} — {(title or '').rstrip('.')[:90]}{after}.")
        say("marketolog", "\n".join(lines))
        state.setdefault("jobs", {})[tasks[0][0]] = {"tasks": [t[0] for t in tasks], "origin": chat_id,
                                                     "where": where, "t": time.time()}


def _finished(con, state: dict) -> None:
    for job_id, job in list((state.get("jobs") or {}).items()):
        marks = ",".join("?" * len(job["tasks"]))
        statuses = [r[0] for r in con.execute(f"SELECT status FROM tasks WHERE id IN ({marks})", job["tasks"])]
        if any(s in ACTIVE for s in statuses) and time.time() - job["t"] < 24 * 3600:
            continue
        say("marketolog", "Hammasi tayyor — yakuniy javobni shaxsiy chatga yubordim." if job.get("where") == "dm"
            else "Hammasi tayyor, natijalar yuqorida 👆")
        state["jobs"].pop(job_id, None)


def tick(state: dict) -> None:
    gid = group_id()
    if not gid or not KANBAN_DB.is_file():
        return
    con = sqlite3.connect(f"file:{KANBAN_DB}?mode=ro", uri=True, timeout=3)
    try:
        last = con.execute("SELECT COALESCE(MAX(id), 0) FROM task_events").fetchone()[0]
        if "cursor" not in state or state.get("group") != gid:
            state.update(cursor=last, group=gid, jobs={})            # start at the end: no backlog
            return
        rows = con.execute(
            "SELECT e.id, e.task_id, e.run_id, e.kind, e.payload, t.title, t.body, t.assignee, e.created_at "
            "FROM task_events e JOIN tasks t ON t.id = e.task_id WHERE e.id > ? ORDER BY e.id LIMIT 200",
            (state["cursor"],)).fetchall()
        # a trailing run of fresh "created" events waits for the rest of the order
        tail = len(rows)
        while tail and rows[tail - 1][3] == "created":
            tail -= 1
        if tail < len(rows) and time.time() - (rows[-1][8] or 0) < SETTLE:
            rows = rows[:tail]
        created = []
        for event_id, task_id, run_id, kind, payload, title, body, assignee, _ in rows:
            state["cursor"] = event_id
            try:
                data = json.loads(payload) if payload else {}
            except ValueError:
                data = {}
            if kind == "created":
                created.append((task_id, title, body, assignee, data))
                continue
            if created:
                _announce(con, created, gid, state)
                created = []
            who = assignee or "marketolog"
            if kind == "claimed" and assignee:
                took = state.setdefault("took", [])
                if task_id not in took:                         # a re-claim after a crash says nothing new
                    say(who, f"Topshiriqni oldim — {(title or '').rstrip('.')[:120]}.")
                    took.append(task_id)
                    del took[:-200]
            elif kind == "blocked":
                say(who, f"Bitta savolim bor: {_short(data.get('reason') or 'ma’lumot kerak', 1200)}")
            elif kind == "changes_requested":
                say("marketolog", f"{handle(who)}, buni qayta ko'ring: {(data.get('reason') or '')[:600]}")
            elif kind == "completed":
                run = _run(con, run_id, task_id)
                summary = run.get("summary") or data.get("summary") or ""
                if summary and not team_chat.posts_of(task_id):
                    say(who, f"Tayyor: {summary[:700]}")
                text = run.get("text") or ""
                if text:
                    cut = text[:TEXT_LIMIT * TEXT_PARTS]
                    if len(text) > len(cut):                    # end at a paragraph, not mid-sentence
                        cut = cut.rsplit("\n\n", 1)[0] if "\n\n" in cut else cut
                    say(who, cut)                               # say() splits it into readable parts
                    if len(text) > len(cut):
                        say(who, "… (to'liq matn — yakuniy javobda)")
                chat_id, _ = _origin(con, task_id, gid)
                if chat_id != gid:              # from the group itself Hermes already posts the files there
                    for path in run.get("artifacts") or []:
                        send_file(who, str(path))
        if created:
            _announce(con, created, gid, state)
        _finished(con, state)
    finally:
        con.close()


def load_state() -> dict:
    try:
        return json.loads(STATE_FILE.read_text(encoding="utf-8"))
    except Exception:
        return {}


def save_state(state: dict) -> None:
    try:
        STATE_FILE.parent.mkdir(parents=True, exist_ok=True)
        STATE_FILE.write_text(json.dumps(state, ensure_ascii=False), encoding="utf-8")
    except Exception:
        pass
