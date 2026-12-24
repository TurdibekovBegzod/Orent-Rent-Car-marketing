"""Content plans and scripts in one SQLite database, so finished work is found again instead of regenerated.

  plans     a content plan: client, period, goal, status
  items     the plan's posts: date, format (reels / carousel / poster / story / post / youtube), topic, hook ...
  scripts   ready texts: Reels scenario, carousel slides, poster brief — linked to a plan item or standalone
  notes     what was learned once and must not be re-done: account audits, competitor and trend research,
            the client's answers and preferences
  revisions every earlier version of a plan or script, with what changed and why

The database lives in /opt/data/content/ (the Marketolog profile's home), so every agent of the team reads
the same plans whichever profile calls the tool."""

from ..common.client import default_client
import datetime
import difflib
import json
import os
import re
import sqlite3
import time
from pathlib import Path

DB_PATH = Path(os.environ.get("CONTENT_DB", "/opt/data/content/content.db"))
FORMATS = ["reels", "carousel", "poster", "story", "post", "youtube", "other"]
PLAN_STATUSES = ["draft", "approved", "active", "done", "archived"]
ITEM_STATUSES = ["idea", "scripted", "approved", "published", "dropped"]
SCRIPT_STATUSES = ["draft", "review", "approved", "published", "archived"]
ITEM_FIELDS = ("date", "time", "format", "style", "pillar", "topic", "idea", "hook", "goal", "service", "cta",
               "status", "notes", "url", "result")
CONTENT_FIELDS = ("format", "topic", "idea", "hook", "goal", "service", "cta")   # a script depends on these
VIDEO_FORMATS = ("reels", "youtube")      # stories are counted apart: most are photos, polls, reposts
AMEND_SECONDS = 180      # a near-identical re-save this soon is the agent polishing its own text, not a new version
AMEND_SIMILARITY = 0.75
NOTE_KINDS = ["account_audit", "competitor", "trend", "client_brief", "audience_insights", "brand_kit", "design_log",
              "ads_log", "ads_history", "other"]
NOTE_FIELDS = ("kind", "client", "account", "title", "body")
PLAN_FIELDS = ("title", "client", "period_start", "period_end", "goal", "audience", "request", "notes", "status")
SCRIPT_FIELDS = ("plan_id", "item_id", "format", "style", "title", "body", "status", "feedback")

SCHEMA = """
CREATE TABLE IF NOT EXISTS plans (
    id INTEGER PRIMARY KEY, title TEXT NOT NULL, client TEXT, period_start TEXT, period_end TEXT, goal TEXT,
    audience TEXT, request TEXT, notes TEXT, status TEXT DEFAULT 'draft', version INTEGER DEFAULT 1,
    created_by TEXT, created_at REAL, updated_at REAL);
CREATE TABLE IF NOT EXISTS items (
    id INTEGER PRIMARY KEY, plan_id INTEGER NOT NULL REFERENCES plans(id) ON DELETE CASCADE, date TEXT,
    format TEXT, pillar TEXT, topic TEXT, idea TEXT, hook TEXT, goal TEXT, service TEXT, cta TEXT,
    status TEXT DEFAULT 'idea', notes TEXT, created_at REAL, updated_at REAL);
CREATE TABLE IF NOT EXISTS scripts (
    id INTEGER PRIMARY KEY, plan_id INTEGER REFERENCES plans(id) ON DELETE SET NULL,
    item_id INTEGER REFERENCES items(id) ON DELETE SET NULL, format TEXT, title TEXT NOT NULL, body TEXT NOT NULL,
    status TEXT DEFAULT 'draft', feedback TEXT, version INTEGER DEFAULT 1, created_by TEXT, created_at REAL,
    updated_at REAL);
CREATE TABLE IF NOT EXISTS revisions (
    id INTEGER PRIMARY KEY, kind TEXT NOT NULL, ref_id INTEGER NOT NULL, version INTEGER NOT NULL,
    snapshot TEXT NOT NULL, change_note TEXT, changed_by TEXT, created_at REAL);
CREATE TABLE IF NOT EXISTS notes (
    id INTEGER PRIMARY KEY, kind TEXT NOT NULL, client TEXT, account TEXT, title TEXT NOT NULL, body TEXT NOT NULL,
    version INTEGER DEFAULT 1, created_by TEXT, created_at REAL, updated_at REAL);
CREATE INDEX IF NOT EXISTS items_plan ON items(plan_id, date);
CREATE INDEX IF NOT EXISTS scripts_item ON scripts(item_id);
CREATE INDEX IF NOT EXISTS revisions_ref ON revisions(kind, ref_id, version);
"""


def _connect() -> sqlite3.Connection:
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(DB_PATH, timeout=30)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    conn.execute("PRAGMA journal_mode = WAL")
    conn.executescript(SCHEMA)
    for table, columns in (("items", ("url", "result", "time", "style")), ("scripts", ("needs_update", "style"))):
        have = {r[1] for r in conn.execute(f"PRAGMA table_info({table})")}
        for column in columns:              # added after the first plans were saved
            if column not in have:
                conn.execute(f"ALTER TABLE {table} ADD COLUMN {column} TEXT")
    return conn


def _agent() -> str:
    try:
        from ..library.books import _profile
        return _profile()
    except Exception:
        return "unknown"


def _clean(values: dict, fields: tuple) -> dict:
    out = {}
    for k in fields:
        if k in values and values[k] is not None:
            v = values[k]
            out[k] = v.strip() if isinstance(v, str) else v
    return out


def _check(field: str, value, allowed: list) -> None:
    if value is not None and value not in allowed:
        raise ValueError(f"{field} '{value}' is invalid — allowed: {', '.join(allowed)}")


def _row(r) -> dict:
    return {k: r[k] for k in r.keys() if r[k] not in (None, "")}


def _plan_full(conn, plan_id: int) -> dict:
    plan = conn.execute("SELECT * FROM plans WHERE id = ?", (plan_id,)).fetchone()
    if not plan:
        raise ValueError(f"Plan not found: {plan_id}")
    out = _row(plan)
    out["items"] = [_row(r) for r in conn.execute(
        "SELECT * FROM items WHERE plan_id = ? ORDER BY COALESCE(date, ''), id", (plan_id,))]
    scripts = {r["item_id"]: r for r in conn.execute(
        "SELECT id, item_id, title, status, version, needs_update FROM scripts WHERE plan_id = ? AND status != 'archived'",
        (plan_id,))}
    for item in out["items"]:
        s = scripts.get(item["id"])
        if s:
            item["script"] = {"id": s["id"], "status": s["status"], "version": s["version"]}
            if s["needs_update"]:
                item["script"]["needs_update"] = s["needs_update"]
    return out


def _date(value, field: str = "date") -> str:
    try:
        return datetime.date.fromisoformat(str(value)[:10]).isoformat()
    except ValueError:
        raise ValueError(f"{field} must be 'YYYY-MM-DD': {value}") from None


def _summary(plan: dict) -> dict:
    """What the plan holds now — to check it against the request ("15 Reels a month", "3 per week")."""
    items = plan["items"]
    by_format, by_week, by_date, undated, outside, by_style = {}, {}, {}, 0, [], {}
    start, end = plan.get("period_start"), plan.get("period_end")
    for i in items:
        by_format[i.get("format") or "?"] = by_format.get(i.get("format") or "?", 0) + 1
        if i.get("style"):
            by_style[i["style"]] = by_style.get(i["style"], 0) + 1
        d = i.get("date")
        if not d:
            undated += 1
            continue
        try:
            day = datetime.date.fromisoformat(d[:10])
        except ValueError:
            undated += 1
            continue
        week = (day - datetime.timedelta(days=day.weekday())).isoformat()
        by_week.setdefault(week, {})
        by_week[week][i.get("format") or "?"] = by_week[week].get(i.get("format") or "?", 0) + 1
        by_date[d[:10]] = by_date.get(d[:10], 0) + 1
        if (start and d < start) or (end and d > end):
            outside.append(i["id"])
    out = {"total": len(items), "videos": sum(v for k, v in by_format.items() if k in VIDEO_FORMATS),
           "stories": by_format.get("story", 0), "by_format": by_format, "by_week": by_week}
    if by_style:
        out["by_style"] = by_style
    busy = {d: n for d, n in by_date.items() if n > 1}
    if busy:
        out["several_on_one_day"] = busy
    if undated:
        out["undated"] = undated
    if outside:
        out["outside_period_item_ids"] = outside
    stale = [i["script"]["id"] for i in items if (i.get("script") or {}).get("needs_update")]
    if stale:
        out["scripts_need_update"] = stale
    return out


def _in_range(conn, plan_id: int, rng: dict, formats=None) -> list:
    a, b = _date(rng.get("date_from"), "date_from"), _date(rng.get("date_to"), "date_to")
    sql, params = "SELECT * FROM items WHERE plan_id = ? AND date >= ? AND date <= ?", [plan_id, a, b]
    if formats:
        sql += f" AND format IN ({', '.join('?' * len(formats))})"
        params += list(formats)
    return conn.execute(sql, params).fetchall()


def _delete_items(conn, rows) -> list:
    """Delete plan items; returns the scripts left without an item (kept, not deleted)."""
    orphans = []
    for r in rows:
        orphans += [s["id"] for s in conn.execute("SELECT id FROM scripts WHERE item_id = ? AND status != 'archived'",
                                                   (r["id"],))]
        conn.execute("DELETE FROM items WHERE id = ?", (r["id"],))
    return orphans


def _similar(a: str, b: str) -> float:
    """Text similarity 0-1 on the first 8000 characters (enough to tell a polish from a rewrite, and fast)."""
    return difflib.SequenceMatcher(None, a[:8000], b[:8000]).ratio()


def _snapshot(conn, kind: str, ref_id: int, version: int, data: dict, note: str) -> None:
    conn.execute("INSERT INTO revisions (kind, ref_id, version, snapshot, change_note, changed_by, created_at) "
                 "VALUES (?, ?, ?, ?, ?, ?, ?)",
                 (kind, ref_id, version, json.dumps(data, ensure_ascii=False), note, _agent(), time.time()))


# --- plans --------------------------------------------------------------------

def save_plan(args: dict) -> dict:
    plan = _clean(args, PLAN_FIELDS)
    _check("status", plan.get("status"), PLAN_STATUSES)
    items = args.get("items") or []
    for it in items:
        _check("format", it.get("format"), FORMATS)
        _check("item status", it.get("status"), ITEM_STATUSES)
    now = time.time()
    with _connect() as conn:
        plan_id = args.get("plan_id")
        if plan_id:
            old = _plan_full(conn, int(plan_id))
            _snapshot(conn, "plan", old["id"], old.get("version", 1), old, args.get("change_note"))
            if plan:
                sets = ", ".join(f"{k} = ?" for k in plan)
                conn.execute(f"UPDATE plans SET {sets}, version = version + 1, updated_at = ? WHERE id = ?",
                             (*plan.values(), now, plan_id))
            else:
                conn.execute("UPDATE plans SET version = version + 1, updated_at = ? WHERE id = ?", (now, plan_id))
        else:
            if not plan.get("title"):
                raise ValueError("A new plan needs a title")
            assumed = str(args.get("assumptions") or "").strip()
            if not assumed:
                raise ValueError(
                    "Not saved: a new plan needs `assumptions` — everything in it that neither the client nor the "
                    "client profile stated and you decided yourself: which services lead and why, who is filmed in "
                    "each video, the posting days and hours, any offer. One short line each, in the client's "
                    "language. A person is named only as the profile names them — a name made from an Instagram "
                    "username is an assumption and is written here. Nothing was assumed — pass \"yo'q\".")
            if assumed.lower().strip(" .") not in NOTHING_ASSUMED:
                plan["notes"] = f"Taxminlar: {assumed}\n\n{plan.get('notes') or ''}".strip()
            plan.setdefault("client", default_client())
            cur = conn.execute(
                f"INSERT INTO plans ({', '.join(plan)}, created_by, created_at, updated_at) "
                f"VALUES ({', '.join('?' * len(plan))}, ?, ?, ?)", (*plan.values(), _agent(), now, now))
            plan_id = cur.lastrowid
        plan_id = int(plan_id)
        changed = {"added": 0, "updated": 0, "deleted": 0, "moved": 0}
        orphans, stale = [], []

        if args.get("restore_version"):
            row = conn.execute("SELECT snapshot FROM revisions WHERE kind = 'plan' AND ref_id = ? AND version = ?",
                               (plan_id, int(args["restore_version"]))).fetchone()
            if not row:
                raise ValueError(f"Plan version {args['restore_version']} is not in the history")
            snap = json.loads(row["snapshot"])
            fields = {k: snap.get(k) for k in PLAN_FIELDS}
            conn.execute(f"UPDATE plans SET {', '.join(f'{k} = ?' for k in fields)} WHERE id = ?",
                         (*fields.values(), plan_id))
            keep = {i["id"]: i for i in snap.get("items") or []}
            current = conn.execute("SELECT * FROM items WHERE plan_id = ?", (plan_id,)).fetchall()
            gone = [r for r in current if r["id"] not in keep]
            orphans += _delete_items(conn, gone)
            changed["deleted"] += len(gone)
            have = {r["id"] for r in current}
            for iid, snap_item in keep.items():
                vals = {k: snap_item.get(k) for k in ITEM_FIELDS}
                if iid in have:
                    conn.execute(f"UPDATE items SET {', '.join(f'{k} = ?' for k in vals)}, updated_at = ? WHERE id = ?",
                                 (*vals.values(), now, iid))
                    changed["updated"] += 1
                else:
                    conn.execute(f"INSERT INTO items (id, plan_id, {', '.join(vals)}, created_at, updated_at) "
                                 f"VALUES (?, ?, {', '.join('?' * len(vals))}, ?, ?)", (iid, plan_id, *vals.values(), now, now))
                    changed["added"] += 1

        if args.get("replace_items"):
            rows = conn.execute("SELECT * FROM items WHERE plan_id = ?", (plan_id,)).fetchall()
            orphans += _delete_items(conn, rows)
            changed["deleted"] += len(rows)
        elif args.get("replace_range"):
            rows = _in_range(conn, plan_id, args["replace_range"], args["replace_range"].get("formats"))
            orphans += _delete_items(conn, rows)
            changed["deleted"] += len(rows)

        if args.get("shift"):
            sh = args["shift"]
            days = int(sh.get("days") or 0)
            for r in _in_range(conn, plan_id, sh, sh.get("formats")):
                new = (datetime.date.fromisoformat(r["date"][:10]) + datetime.timedelta(days=days)).isoformat()
                conn.execute("UPDATE items SET date = ?, updated_at = ? WHERE id = ?", (new, now, r["id"]))
                changed["moved"] += 1

        for it in items:
            fields = _clean(it, ITEM_FIELDS)
            if fields.get("date"):
                fields["date"] = _date(fields["date"])
            if fields.get("time") and not re.fullmatch(r"\d{1,2}:\d{2}", str(fields["time"])):
                raise ValueError(f"time must be 'HH:MM': {fields['time']}")
            if it.get("item_id") and it.get("delete"):
                rows = conn.execute("SELECT * FROM items WHERE id = ? AND plan_id = ?", (it["item_id"], plan_id)).fetchall()
                orphans += _delete_items(conn, rows)
                changed["deleted"] += len(rows)
            elif it.get("item_id"):
                old_row = conn.execute("SELECT * FROM items WHERE id = ? AND plan_id = ?", (it["item_id"], plan_id)).fetchone()
                if not old_row:
                    raise ValueError(f"This plan has no item {it['item_id']}")
                if fields:
                    sets = ", ".join(f"{k} = ?" for k in fields)
                    conn.execute(f"UPDATE items SET {sets}, updated_at = ? WHERE id = ?",
                                 (*fields.values(), now, it["item_id"]))
                    what = [k for k in CONTENT_FIELDS if k in fields and fields[k] != old_row[k]]
                    if what:
                        reason = "plan item changed: " + ", ".join(what)
                        for srow in conn.execute("SELECT id FROM scripts WHERE item_id = ? AND status NOT IN "
                                                 "('archived', 'published')", (it["item_id"],)).fetchall():
                            conn.execute("UPDATE scripts SET needs_update = ? WHERE id = ?", (reason, srow["id"]))
                            stale.append(srow["id"])
                changed["updated"] += 1
            else:
                cur = conn.execute(
                    f"INSERT INTO items (plan_id, {', '.join(fields)}, created_at, updated_at) "
                    f"VALUES (?, {', '.join('?' * len(fields))}, ?, ?)" if fields else
                    "INSERT INTO items (plan_id, created_at, updated_at) VALUES (?, ?, ?)",
                    (plan_id, *fields.values(), now, now))
                changed["added"] += 1
        full = _plan_full(conn, plan_id)
        out = {"plan": full, "items_changed": changed, "summary": _summary(full)}
        if orphans:
            out["scripts_without_item"] = sorted(set(orphans))
        if stale:
            out["scripts_marked_needs_update"] = sorted(set(stale))
        return out


# --- scripts ------------------------------------------------------------------

def save_script(args: dict) -> dict:
    data = _clean(args, SCRIPT_FIELDS)
    _check("format", data.get("format"), FORMATS)
    _check("status", data.get("status"), SCRIPT_STATUSES)
    now = time.time()
    with _connect() as conn:
        script_id = args.get("script_id")
        if data.get("item_id") and not data.get("plan_id"):
            row = conn.execute("SELECT plan_id, format FROM items WHERE id = ?", (data["item_id"],)).fetchone()
            if not row:
                raise ValueError(f"Plan item not found: {data['item_id']}")
            data["plan_id"] = row["plan_id"]
            data.setdefault("format", row["format"])
            item_style = conn.execute("SELECT style FROM items WHERE id = ?", (data["item_id"],)).fetchone()["style"]
            if item_style:
                data.setdefault("style", item_style)
        if script_id and args.get("restore_version"):
            row = conn.execute("SELECT snapshot FROM revisions WHERE kind = 'script' AND ref_id = ? AND version = ?",
                               (script_id, int(args["restore_version"]))).fetchone()
            if not row:
                raise ValueError(f"Script version {args['restore_version']} is not in the history")
            snap = json.loads(row["snapshot"])
            data = {k: snap.get(k) for k in ("title", "body", "format", "status") if snap.get(k)} | data
        if not script_id and data.get("item_id"):
            # A second "new" script for the same post minutes after the first is a re-save of it.
            recent = conn.execute("SELECT id FROM scripts WHERE item_id = ? AND status != 'archived' AND updated_at > ? "
                                  "ORDER BY updated_at DESC LIMIT 1", (data["item_id"], now - AMEND_SECONDS)).fetchone()
            if recent:
                script_id = recent["id"]
        amended = False
        if script_id:
            old = conn.execute("SELECT * FROM scripts WHERE id = ?", (script_id,)).fetchone()
            if not old:
                raise ValueError(f"Script not found: {script_id}")
            amended = (not args.get("restore_version") and not data.get("feedback")
                       and now - (old["updated_at"] or 0) < AMEND_SECONDS
                       and _similar(old["body"] or "", data.get("body", old["body"]) or "") >= AMEND_SIMILARITY)
            if not amended:
                _snapshot(conn, "script", old["id"], old["version"], _row(old), args.get("change_note"))
            if data:
                sets = ", ".join(f"{k} = ?" for k in data)
                bump = "" if amended else "version = version + 1, "
                conn.execute(f"UPDATE scripts SET {sets}, {bump}needs_update = NULL, updated_at = ? "
                             "WHERE id = ?", (*data.values(), now, script_id))
        else:
            if not data.get("title") or not data.get("body"):
                raise ValueError("A new script needs a title and a body")
            cur = conn.execute(
                f"INSERT INTO scripts ({', '.join(data)}, created_by, created_at, updated_at) "
                f"VALUES ({', '.join('?' * len(data))}, ?, ?, ?)", (*data.values(), _agent(), now, now))
            script_id = cur.lastrowid
        script = _row(conn.execute("SELECT * FROM scripts WHERE id = ?", (script_id,)).fetchone())
        if script.get("item_id") and script.get("style"):
            conn.execute("UPDATE items SET style = ? WHERE id = ? AND COALESCE(style, '') = ''",
                         (script["style"], script["item_id"]))
        if script.get("item_id"):
            status = {"draft": "scripted", "review": "scripted", "approved": "approved",
                      "published": "published"}.get(script.get("status", "draft"))
            if status:
                conn.execute("UPDATE items SET status = ?, updated_at = ? WHERE id = ? AND status != 'dropped'",
                             (status, now, script["item_id"]))
        out = {"script": script}
        if amended:
            out["amended"] = ("A near-identical re-save within a few minutes — no new version was opened, the current "
                              "version was updated. Save a script once, when it is finished.")
        return out


# --- notes --------------------------------------------------------------------

NOTHING_ASSUMED = ("yo'q", "yo‘q", "yoq", "none", "no", "нет", "-")
SHRINKS = 0.7                        # a note saved again this much shorter is taken for a slip, not an update


def with_section(body: str, section: str, text: str) -> str:
    """`body` with its `## <section>…` part replaced by `text` — or added as the first section when there is none —
    and everything else as it was. A short report must not wipe the audit it is saved into."""
    text = (text or "").strip()
    if text.startswith("#"):                                  # the section's own heading came with it
        first, _, rest = text.partition("\n")
        heading, text = "## " + first.lstrip("#").strip(), rest.strip()
    else:
        heading = "## " + section
    part = f"{heading}\n{text}".rstrip()
    lines = (body or "").rstrip().split("\n")
    starts = [i for i, line in enumerate(lines) if line.startswith("## ")]
    want = section.lower()
    for n, i in enumerate(starts):
        if lines[i][3:].strip().lower().startswith(want):
            end = starts[n + 1] if n + 1 < len(starts) else len(lines)
            new = lines[:i] + part.split("\n") + ([""] if end < len(lines) else []) + lines[end:]
            return "\n".join(new).rstrip() + "\n"
    at = starts[0] if starts else len(lines)
    head = "\n".join(lines[:at]).rstrip()
    tail = "\n".join(lines[at:]).rstrip()
    return "\n\n".join(x for x in (head, part, tail) if x) + "\n"


def save_note(args: dict) -> dict:
    data = _clean(args, NOTE_FIELDS)
    _check("kind", data.get("kind"), NOTE_KINDS)
    if data.get("account"):
        data["account"] = data["account"].lstrip("@").lower()
    section = str(args.get("section") or "").strip().lstrip("#").strip()
    now = time.time()
    with _connect() as conn:
        note_id = args.get("note_id")
        if note_id:
            old = conn.execute("SELECT * FROM notes WHERE id = ?", (note_id,)).fetchone()
            if not old:
                raise ValueError(f"Note not found: {note_id}")
            if section and data.get("body"):
                data["body"] = with_section(old["body"], section, data["body"])
            elif data.get("body") and not args.get("replace") and len(old["body"] or "") > 1200 \
                    and len(data["body"]) < SHRINKS * len(old["body"]):
                raise ValueError(
                    f"Not saved: this body ({len(data['body'])} characters) would replace note {note_id} "
                    f"({len(old['body'])} characters) and drop most of what it holds. To add or refresh one part, "
                    "send only that part with `section` (its heading, e.g. \"Oxirgi hisobot\") — the rest stays. "
                    "To rewrite the whole note on purpose, send the full new text with `replace: true`.")
            _snapshot(conn, "note", old["id"], old["version"], _row(old), args.get("change_note"))
            if data:
                sets = ", ".join(f"{k} = ?" for k in data)
                conn.execute(f"UPDATE notes SET {sets}, version = version + 1, updated_at = ? WHERE id = ?",
                             (*data.values(), now, note_id))
        else:
            if not (data.get("kind") and data.get("title") and data.get("body")):
                raise ValueError("A new note needs a kind, a title and a body")
            if section:
                data["body"] = with_section("", section, data["body"])
            data.setdefault("client", default_client())
            cur = conn.execute(
                f"INSERT INTO notes ({', '.join(data)}, created_by, created_at, updated_at) "
                f"VALUES ({', '.join('?' * len(data))}, ?, ?, ?)", (*data.values(), _agent(), now, now))
            note_id = cur.lastrowid
        return {"note": _row(conn.execute("SELECT * FROM notes WHERE id = ?", (note_id,)).fetchone())}


# --- search -------------------------------------------------------------------

def _words(query: str) -> list:
    return [w for w in (query or "").lower().split() if len(w) > 1][:6]


def find(args: dict) -> dict:
    kind = args.get("kind") or "any"
    limit = max(1, min(int(args.get("limit") or 20), 100))
    with _connect() as conn:
        if args.get("version") and (args.get("plan_id") or args.get("script_id")):
            which = "plan" if args.get("plan_id") else "script"
            ref = int(args.get("plan_id") or args.get("script_id"))
            row = conn.execute("SELECT snapshot, change_note, created_at FROM revisions WHERE kind = ? AND ref_id = ? "
                               "AND version = ?", (which, ref, int(args["version"]))).fetchone()
            if not row:
                raise ValueError(f"Version {args['version']} is not in the history")
            return {"version": int(args["version"]), "change_note_after_it": row["change_note"],
                    which: json.loads(row["snapshot"])}
        if args.get("plan_id") and kind in ("any", "plan"):
            out = {"plan": _plan_full(conn, int(args["plan_id"]))}
            out["summary"] = _summary(out["plan"])
            if args.get("history"):
                out["history"] = _history(conn, "plan", int(args["plan_id"]))
            return out
        if args.get("note_id"):
            row = conn.execute("SELECT * FROM notes WHERE id = ?", (args["note_id"],)).fetchone()
            if not row:
                raise ValueError(f"Note not found: {args['note_id']}")
            return {"note": _row(row)}
        if args.get("script_id"):
            row = conn.execute("SELECT * FROM scripts WHERE id = ?", (args["script_id"],)).fetchone()
            if not row:
                raise ValueError(f"Script not found: {args['script_id']}")
            out = {"script": _row(row)}
            if args.get("history"):
                out["history"] = _history(conn, "script", int(args["script_id"]))
            return out

        words = _words(args.get("query"))
        out = {}
        if args.get("style") and kind == "any":
            kind = "styled"           # "which posts / scripts used this format" — plans and notes are noise here
        if kind in ("any", "plan"):
            sql, params = "SELECT * FROM plans WHERE 1=1", []
            if not args.get("include_archived"):
                sql += " AND status != 'archived'"
            for key in ("client", "status"):
                if args.get(key):
                    sql += f" AND {key} = ?"
                    params.append(args[key])
            if args.get("date_from"):
                sql += " AND COALESCE(period_end, period_start, '9999') >= ?"
                params.append(args["date_from"])
            if args.get("date_to"):
                sql += " AND COALESCE(period_start, '0000') <= ?"
                params.append(args["date_to"])
            for w in words:
                sql += (" AND (lower(title || ' ' || COALESCE(goal,'') || ' ' || COALESCE(request,'') || ' ' || "
                        "COALESCE(notes,'')) LIKE ? OR id IN (SELECT plan_id FROM items WHERE lower(COALESCE(topic,'') "
                        "|| ' ' || COALESCE(idea,'') || ' ' || COALESCE(hook,'')) LIKE ?))")
                params += [f"%{w}%", f"%{w}%"]
            rows = conn.execute(sql + " ORDER BY updated_at DESC LIMIT ?", (*params, limit)).fetchall()
            plans = []
            for r in rows:
                p = {k: r[k] for k in ("id", "title", "client", "period_start", "period_end", "status", "version")
                     if r[k] not in (None, "")}
                counts = conn.execute("SELECT format, COUNT(*) n FROM items WHERE plan_id = ? GROUP BY format",
                                      (r["id"],)).fetchall()
                p["items"] = {c["format"] or "?": c["n"] for c in counts}
                plans.append(p)
            out["plans"] = plans
        if kind in ("any", "item", "styled"):
            sql = ("SELECT items.*, plans.title plan_title FROM items JOIN plans ON plans.id = items.plan_id "
                   "WHERE plans.status != 'archived'")
            params = []
            for key in ("format", "status"):
                if args.get(key):
                    sql += f" AND items.{key} = ?"
                    params.append(args[key])
            if args.get("style"):
                sql += " AND lower(COALESCE(items.style, '')) LIKE ?"
                params.append(f"%{str(args['style']).lower()}%")
            if args.get("date_from"):
                sql += " AND items.date >= ?"
                params.append(args["date_from"])
            if args.get("date_to"):
                sql += " AND items.date <= ?"
                params.append(args["date_to"])
            for w in words:
                sql += (" AND lower(COALESCE(items.topic,'') || ' ' || COALESCE(items.idea,'') || ' ' || "
                        "COALESCE(items.hook,'') || ' ' || COALESCE(items.pillar,'')) LIKE ?")
                params.append(f"%{w}%")
            if words or args.get("format") or args.get("style") or args.get("date_from") or args.get("date_to") or kind == "item":
                rows = conn.execute(sql + " ORDER BY items.date LIMIT ?", (*params, limit)).fetchall()
                out["items"] = [{k: r[k] for k in ("id", "plan_id", "plan_title", "date", "format", "style", "topic",
                                                   "hook", "status", "url", "result") if r[k] not in (None, "")}
                                for r in rows]
        if kind in ("any", "note"):
            sql, params = "SELECT id, kind, client, account, title, updated_at, body FROM notes WHERE 1=1", []
            for key in ("client",):
                if args.get(key):
                    sql += f" AND {key} = ?"
                    params.append(args[key])
            if args.get("note_kind"):
                sql += " AND kind = ?"
                params.append(args["note_kind"])
            if args.get("account"):
                sql += " AND account = ?"
                params.append(str(args["account"]).lstrip("@").lower())
            for w in words:
                sql += " AND lower(title || ' ' || body || ' ' || COALESCE(account,'')) LIKE ?"
                params.append(f"%{w}%")
            rows = conn.execute(sql + " ORDER BY updated_at DESC LIMIT ?", (*params, limit)).fetchall()
            out["notes"] = [{**{k: r[k] for k in ("id", "kind", "client", "account", "title") if r[k] not in (None, "")},
                             "date": time.strftime("%Y-%m-%d", time.localtime(r["updated_at"])),
                             "preview": r["body"][:200]} for r in rows]
        if kind in ("any", "script", "styled"):
            sql, params = "SELECT id, plan_id, item_id, format, style, title, status, version, updated_at, body " \
                          "FROM scripts WHERE 1=1", []
            if args.get("style"):
                sql += " AND lower(COALESCE(style, '')) LIKE ?"
                params.append(f"%{str(args['style']).lower()}%")
            if not args.get("include_archived"):
                sql += " AND status != 'archived'"
            for key in ("format", "status"):
                if args.get(key):
                    sql += f" AND {key} = ?"
                    params.append(args[key])
            for w in words:
                sql += " AND lower(title || ' ' || body || ' ' || COALESCE(feedback,'')) LIKE ?"
                params.append(f"%{w}%")
            rows = conn.execute(sql + " ORDER BY updated_at DESC LIMIT ?", (*params, limit)).fetchall()
            out["scripts"] = [{**{k: r[k] for k in ("id", "plan_id", "item_id", "format", "style", "title", "status",
                                                    "version") if r[k] not in (None, "")},
                               "preview": r["body"][:160]} for r in rows]
        return out


def _history(conn, kind: str, ref_id: int) -> list:
    rows = conn.execute("SELECT version, change_note, changed_by, created_at, snapshot FROM revisions "
                        "WHERE kind = ? AND ref_id = ? ORDER BY version DESC LIMIT 10", (kind, ref_id)).fetchall()
    out = []
    for r in rows:
        entry = {"version": r["version"], "change_note": r["change_note"], "by": r["changed_by"],
                 "date": time.strftime("%Y-%m-%d %H:%M", time.localtime(r["created_at"]))}
        snap = json.loads(r["snapshot"])
        if kind == "script":
            entry["body"] = snap.get("body")
        else:
            entry["items"] = len(snap.get("items") or [])
        out.append(entry)
    return out
