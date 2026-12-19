"""lesson_save / lesson_find: what was learned from a video lesson (YouTube tutorial, course, masterclass, a reference Reels)
kept in the agent's knowledge library next to the books, so it is used again tomorrow ("make it in that format").

  <library>/lessons/<lesson>/
      LESSON.md      summary, rules, steps with timestamps, and — when the video is a reusable format — the
                     format template (structure, hook, editing, shots, music, on-screen text)
      meta.json      title, source, topics, format name, version
      history/vN.md  earlier versions when the same lesson is saved again

Lessons are listed in the library's INDEX.md (section "Video darsliklar"), read the same way as books.

Each lesson also keeps its techniques one by one, by part (hook, structure, editing, shots, music, ...), so a new
script can take the hook from one video and the editing from another — lesson_find returns just the techniques
for the parts asked, from every lesson, instead of whole LESSON.md files."""

import json
import re
import shutil
import time
from pathlib import Path

from ..common.client import default_client
from .books import BOOK_TOPICS, SHARED, TOPICS, _owner, _slug, _write_index, library

PARTS = {
    "hook": "Hook (0-3 s)",
    "structure": "Tuzilma",
    "storytelling": "Hikoya",
    "editing": "Montaj va ritm",
    "shots": "Kadr turlari",
    "on_screen_text": "Ekrandagi matn / subtitr",
    "music": "Musiqa",
    "sound": "Ovoz va ovoz effektlari",
    "voice": "Gapirish uslubi",
    "color": "Rang va yorug'lik",
    "cta": "CTA",
    "caption": "Caption",
    "production": "Suratga olish",
    "other": "Boshqa",
}

# Which book topics (books.TOPICS) speak to each video part — so lesson_find also points to book chapters.
PART_TOPICS = {
    "hook": ["hooks"], "structure": ["storytelling"], "storytelling": ["storytelling"],
    "editing": ["video-production"], "shots": ["video-production"], "music": ["video-production"],
    "sound": ["video-production"], "color": ["video-production"], "production": ["video-production"],
    "on_screen_text": ["copywriting"], "caption": ["copywriting"], "voice": ["psychology", "copywriting"],
    "cta": ["sales", "offers", "copywriting"],
}


def _book_chapters(lib: Path, topics: list) -> list:
    """Chapters of each book in `lib` that cover these topics, from BOOK.md's 'topic -> chapters' table."""
    from .books import _books
    out = []
    for b in _books(lib):
        if not set(topics) & set(b.get("topics") or []):
            continue
        folder = lib / "books" / b["path"]
        try:
            text = (folder / "BOOK.md").read_text(encoding="utf-8")
        except OSError:
            continue
        nums = set()
        for slug in topics:
            names = "|".join(re.escape(t) for t in {TOPICS.get(slug, slug), BOOK_TOPICS.get(slug, slug)})
            m = re.search(rf"^\|\s*(?:{names})\s*\|\s*([\d,\s]+)\|", text, re.M)
            if m:
                nums |= {int(n) for n in re.findall(r"\d+", m.group(1))}
        files = sorted(str(f) for n in nums for f in (folder / "references").glob(f"ch{n:02d}_*.md"))
        if files:
            out.append({"book": b.get("short_name") or b.get("title"), "author": b.get("author"),
                        "topics": [TOPICS.get(t, t) for t in topics if t in (b.get("topics") or [])],
                        "chapters": files, "library": _owner(lib)})
    return out


def lessons(lib: Path) -> list:
    out = []
    for meta in sorted((lib / "lessons").glob("*/meta.json")):
        try:
            out.append(json.loads(meta.read_text(encoding="utf-8")))
        except Exception:
            continue
    return out


def _text(value) -> str:
    if isinstance(value, list):
        return "\n".join(f"- {v}" if not str(v).lstrip().startswith(("-", "*", "|", "#")) and not re.match(r"\d+[.)]", str(v).lstrip())
                         else str(v) for v in value)
    return str(value or "").strip()


def _render(meta: dict, args: dict) -> str:
    head = [f"# {meta['title']}", ""]
    facts = [f"**Manba:** {meta['source']}" if meta.get("source") else "",
             f"**Muallif / kanal:** {meta['author']}" if meta.get("author") else "",
             f"**Davomiyligi:** {meta['duration']}" if meta.get("duration") else "",
             f"**O'rganilgan:** {meta['updated'][:10]}",
             "**Mavzular:** " + ", ".join(TOPICS.get(t, t) for t in meta.get("topics") or []) if meta.get("topics") else ""]
    head += [" · ".join(f for f in facts if f), ""]
    body = []
    for title, key in (("Qisqacha", "summary"), ("Asosiy qoidalar", "rules"), ("Qadamlar", "steps"),
                       ("Misollar", "examples")):
        text = _text(args.get(key))
        if text:
            body += [f"## {title}", "", text, ""]
    techniques = meta.get("techniques") or []
    if techniques:
        body += ["## Usullar (qismlar bo'yicha)", "",
                 "_Har biri alohida ishlatiladi: yangi videoga faqat kerakli qismni ol._", ""]
        for part in PARTS:
            items = [t for t in techniques if t.get("part") == part]
            if items:
                body.append(f"### {PARTS[part]}")
                for t in items:
                    line = f"- **{t.get('name') or PARTS[part]}** — {t.get('how', '')}"
                    if t.get("when"):
                        line += f" _Qachon:_ {t['when']}"
                    if t.get("example"):
                        line += f" _Misol:_ {t['example']}"
                    body.append(line)
                body.append("")
    if _text(args.get("format_template")):
        body += [f"## Format (shablon): {meta.get('format_name') or meta['title']}", "",
                 _text(args["format_template"]), "",
                 "_Shu formatda yangi video: `video-script` skilli — bu shablonni uslub pasporti sifatida ishlat._", ""]
    if _text(args.get("notes")):
        body += ["## Izohlar", "", _text(args["notes"]), ""]
    return "\n".join(head + body).rstrip() + "\n"


def lesson_save(args: dict, **kwargs) -> str:
    title = str(args.get("title") or "").strip()
    if not title:
        return json.dumps({"success": False, "error": "title is required: the lesson name"})
    if not (_text(args.get("summary")) or _text(args.get("steps")) or _text(args.get("format_template"))
            or args.get("techniques")):
        return json.dumps({"success": False, "error": "summary, steps or format_template is required — the content to save"},
                          ensure_ascii=False)
    lib = library(shared=args.get("library") == SHARED)
    (lib / "lessons").mkdir(parents=True, exist_ok=True)
    source = str(args.get("source") or "").strip()
    existing = next((m for m in lessons(lib) if (source and m.get("source") == source)
                     or m.get("path") == _slug(title)), None)
    folder = lib / "lessons" / (existing["path"] if existing else _slug(title))
    if not existing and folder.exists():
        folder = lib / "lessons" / f"{_slug(title)}-{time.strftime('%Y%m%d%H%M')}"
    folder.mkdir(parents=True, exist_ok=True)
    now = time.strftime("%Y-%m-%d %H:%M")
    version = 1
    if existing and (folder / "LESSON.md").is_file():
        version = int(existing.get("version") or 1) + 1
        (folder / "history").mkdir(exist_ok=True)
        shutil.copy2(folder / "LESSON.md", folder / "history" / f"v{version - 1}.md")
    # Saving again updates only what is given: earlier sections, topics and format stay.
    sections = dict((existing or {}).get("sections") or {})
    for key in ("summary", "rules", "steps", "examples", "format_template", "notes"):
        if _text(args.get(key)):
            sections[key] = _text(args[key])
    old = existing or {}
    topics = [t for t in (args.get("topics") or []) if t in TOPICS] or old.get("topics") or ["other"]
    techniques = list(old.get("techniques") or [])
    for t in args.get("techniques") or []:
        if not isinstance(t, dict) or not (t.get("how") or t.get("name")):
            continue
        t = {k: str(t.get(k) or "").strip() for k in ("part", "name", "how", "when", "example")}
        t["part"] = t["part"] if t["part"] in PARTS else "other"
        techniques = [x for x in techniques if not (x.get("part") == t["part"] and x.get("name") == t["name"])] + [t]
    summary = sections.get("summary", "")
    meta = {
        "title": title,
        "short_name": str(args.get("short_name") or old.get("short_name") or title)[:60],
        "source": source or old.get("source", ""),
        "author": str(args.get("author") or old.get("author") or "").strip(),
        "duration": str(args.get("duration") or old.get("duration") or "").strip(),
        "topics": topics,
        "format_name": (str(args.get("format_name") or old.get("format_name") or "").strip()
                        if sections.get("format_template") else ""),
        "description": (re.split(r"(?<=[.!?])\s", summary, 1)[0] if summary else "")[:200],
        "path": folder.name,
        "created": existing.get("created", now) if existing else now,
        "updated": now,
        "version": version,
        "sections": sections,
        "techniques": techniques,
    }
    (folder / "LESSON.md").write_text(_render(meta, sections), encoding="utf-8")
    (folder / "meta.json").write_text(json.dumps(meta, ensure_ascii=False, indent=1), encoding="utf-8")
    _write_index(lib)
    return json.dumps({"success": True, "lesson_file": str(folder / "LESSON.md"), "version": version,
                       "updated_existing": bool(existing), "library": _owner(lib),
                       "next_step": "Tell the user in one line where it is kept and that it can be reused "
                                    "('shu formatda qil' / 'shu darslik bo'yicha')."}, ensure_ascii=False)


def _audit(client: str) -> dict:
    """The client's latest account audit (short) — what to compare a book's advice with."""
    try:
        from ..content import store
        notes = store.find({"kind": "note", "note_kind": "account_audit", "client": client, "limit": 1}).get("notes")
        if not notes:
            return {}
        full = store.find({"note_id": notes[0]["id"]})["note"]
        return {"note_id": full["id"], "title": full.get("title"), "date": notes[0].get("date"),
                "summary": (full.get("body") or "")[:1500]}
    except Exception:
        return {}


def lesson_find(args: dict, **kwargs) -> str:
    """Techniques for the asked parts from every lesson in the agent's own and the shared library, plus the book
    chapters on those topics. With `book`: that book only, and the client's account audit to compare with."""
    parts = [p for p in (args.get("parts") or []) if p in PARTS]
    words = [w for w in str(args.get("query") or "").lower().split() if len(w) > 2]
    book_only = str(args.get("book") or "").strip().lower()
    out = []
    for lib in ((library(), library(shared=True)) if not book_only else ()):
        for m in lessons(lib):
            for t in m.get("techniques") or []:
                if parts and t.get("part") not in parts:
                    continue
                text = " ".join(str(v) for v in t.values()).lower() + " " + m.get("title", "").lower()
                score = sum(w in text for w in words)   # words rank the results; topic words rarely appear in a
                out.append({**t, "part_name": PARTS.get(t.get("part"), t.get("part")), "lesson": m["title"],   # technique,
                            "source": m.get("source"), "lesson_file": str(lib / "lessons" / m["path"] / "LESSON.md"),
                            "library": _owner(lib), "_score": score})                                   # so never filter
    out.sort(key=lambda t: -t["_score"])
    for t in out:
        t.pop("_score")
    limit = max(1, min(int(args.get("limit") or 20), 60))
    topics = sorted({t for p in parts for t in PART_TOPICS.get(p, [])}) or (list(TOPICS) if book_only else [])
    books = [c for lib in (library(), library(shared=True)) for c in _book_chapters(lib, topics)] if topics else []
    if book_only:
        books = [b for b in books if book_only in f"{b['book']} {b.get('author') or ''}".lower()]
        if not books:
            return json.dumps({"success": False, "error": f"The library has no book '{args.get('book')}' (or no chapter "
                               "for these parts).", "next_step": "Call lesson_find without book to see what exists."},
                              ensure_ascii=False)
    result = {"success": True, "count": len(out), "techniques": out[:limit]}
    if books:
        result["book_chapters"] = books
    if book_only:
        audit = _audit(str(args.get("client") or default_client()))
        result["compare_with"] = audit or {"note": "There is no analysis of the client's account in the database."}
        result["next_step"] = (
            "Take every rule from this book only (read just the listed chapters). Cite it with the chapter's source "
            "tag ([book, ch. N]; in an Uzbek answer: 'Manba: [book, N-bob]'). End the answer with one 'Solishtirish' line: compare the book's advice with compare_with (the client's own results) — which is "
            "expected to work better for this client and why; if there is no audit, say the comparison is based on "
            "the book alone.")
        return json.dumps(result, ensure_ascii=False)
    result["next_step"] = (
        "Use only what fits this client and task. Techniques: mix parts from different lessons. Book chapters: read "
        "only the listed chapter files you need (rules, not quotes). Name the source of each part (video or book "
        "chapter) briefly. If the user asked for ONE book only, take everything from it but end with one "
        "'Solishtirish' line: read the client's account audit (content_find kind=note, note_kind=account_audit) and "
        "say whether the book's advice or what worked on the account / in learned videos is expected to work better "
        "for this client, and why." if (out or books) else
        "Nothing saved for these parts yet — work from the client's own best videos and your judgment.")
    return json.dumps(result, ensure_ascii=False)


def delete(lib: Path, query: str) -> list:
    """Lessons matching query, removed; returns their titles (used by book_delete)."""
    removed = []
    for m in lessons(lib):
        if query in " ".join(str(m.get(k) or "") for k in ("title", "short_name", "author", "source", "path",
                                                           "format_name")).lower():
            folder = (lib / "lessons" / m["path"]).resolve()
            if (lib / "lessons").resolve() in folder.parents:
                shutil.rmtree(folder, ignore_errors=True)
                removed.append(m["title"])
    return removed
