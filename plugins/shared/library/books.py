"""book_ingest handler: a book (PDF, DOCX, TXT/MD) -> its own folder of chapter files in an agent's library.

Every agent (Hermes profile) has its own library, plus one shared library for books several agents need. They live
outside the Hermes data folder — ./knowledge/ in the repo (git-ignored), mounted read-write at /opt/marketolog/knowledge:
  /opt/marketolog/knowledge/<profile>/   (content-maker, copywriter, designer; marketolog = the default profile)
  /opt/marketolog/knowledge/shared/
      inbox/                          books dropped in by hand
      INDEX.md                        one line per book + topic -> books (read before content work)
      books/<author>/<book>/          one folder per book — books are never merged with each other
          BOOK.md                     short: summary, core principles, topic -> chapters, chapter index
          references/chNN_<chapter>.md  one chapter's full notes (ideas, frameworks, examples, figures, quotes)
          meta.json, source.<ext>
Books are plain files, not skills: the knowledge-library skill teaches the agent to read its INDEX.md (and
the shared INDEX.md), then a book's BOOK.md, then only the chapters it needs.
"""

import hashlib
import json
import logging
import os
import re
import shutil
import tempfile
import time
import zipfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from xml.etree import ElementTree

from ..common import gemini

logger = logging.getLogger(__name__)

BOOK_COMPARE = (" **Even when asked about this book only**, end the answer with one comparison line (\"Solishtirish\" in an "
                "Uzbek answer): compare the book's advice with the client's own results (`content_find kind: note, "
                "note_kind: account_audit` — read it first) or the learned videos (`lesson_find`) — which one is "
                "expected to work better for this client and why.")
SHARED = "shared"
KNOWLEDGE_ROOT = Path(os.environ.get("KNOWLEDGE_DIR", "/opt/marketolog/knowledge"))
SHARED_DIR = KNOWLEDGE_ROOT / SHARED
DEFAULT_PROFILE = "marketolog"   # the default Hermes profile is the Marketolog team lead
MAX_BYTES = 200 * 1024 * 1024
BATCH_PAGES = 25                # pages per notes request: longer spans come back as thin summaries
BATCH_CHAPTERS = 3              # chapters per notes request
WORKERS = 6
TEXT_TYPES = {".txt": "text/plain", ".md": "text/plain"}

# A fixed topic list keeps INDEX.md usable as books pile up (free-form topics sprawl: "slide-advertising"...).
# TOPICS label INDEX.md and lessons; BOOK_TOPICS label the topic table inside a book's BOOK.md.
TOPICS = {
    "hooks": "Hooklar va sarlavhalar",
    "storytelling": "Hikoya va ssenariy",
    "copywriting": "Matn yozish (copywriting)",
    "offers": "Taklif va narx",
    "sales": "Sotuv va ishontirish",
    "psychology": "Auditoriya psixologiyasi",
    "content-strategy": "Kontent strategiyasi",
    "video-production": "Video: suratga olish va montaj",
    "branding": "Brend va pozitsiyalash",
    "testing": "Test va natijani o'lchash",
    "other": "Boshqa",
}
BOOK_TOPICS = {
    "hooks": "Hooks and headlines",
    "storytelling": "Story and script",
    "copywriting": "Copywriting",
    "offers": "Offer and price",
    "sales": "Sales and persuasion",
    "psychology": "Audience psychology",
    "content-strategy": "Content strategy",
    "video-production": "Video: shooting and editing",
    "branding": "Brand and positioning",
    "testing": "Testing and measuring",
    "other": "Other",
}

# Book notes stay in the book's own language (an English book -> English notes); the labels are fixed English.
LANGUAGE = ("Always write in the book's own language — the language its main text is written in (an English book "
            "-> English, a Russian book -> Russian). Keep the markdown labels given in the request exactly as "
            "written. Use your own words; quotes only where the wording itself matters. Never invent ideas, "
            "numbers or examples that are not in the book.")

OUTLINE_SCHEMA = {
    "type": "OBJECT",
    "properties": {
        "title": {"type": "STRING"},
        "short_name": {"type": "STRING"},
        "author": {"type": "STRING"},
        "year": {"type": "STRING"},
        "language": {"type": "STRING"},
        "summary": {"type": "STRING"},
        "chapters": {"type": "ARRAY", "items": {"type": "OBJECT", "properties": {
            "title": {"type": "STRING"},
            "start_page": {"type": "INTEGER"},
            "end_page": {"type": "INTEGER"},
        }, "required": ["title"]}},
    },
    "required": ["title", "short_name", "author", "summary", "chapters"],
}

INDEX_SCHEMA = {
    "type": "OBJECT",
    "properties": {
        "description": {"type": "STRING"},
        "principles": {"type": "ARRAY", "items": {"type": "STRING"}},
        "chapters": {"type": "ARRAY", "items": {"type": "OBJECT", "properties": {
            "number": {"type": "INTEGER"},
            "summary": {"type": "STRING"},
        }, "required": ["number", "summary"]}},
        "topics": {"type": "ARRAY", "items": {"type": "OBJECT", "properties": {
            "slug": {"type": "STRING", "enum": list(TOPICS)},
            "chapters": {"type": "ARRAY", "items": {"type": "INTEGER"}},
        }, "required": ["slug", "chapters"]}},
    },
    "required": ["description", "principles", "chapters", "topics"],
}


def _json(text: str) -> dict:
    """json.loads that survives the odd runaway number a model sometimes emits for a page field."""
    return json.loads(text, parse_int=lambda v: int(v) if len(v) <= 6 else 0)


# --- helpers ------------------------------------------------------------------

def _slug(text: str) -> str:
    text = re.sub(r"[^a-z0-9]+", "-", text.lower().replace("'", "").replace("ʻ", "").replace("’", ""))
    return text.strip("-")[:50] or "kitob"


def _profile() -> str:
    """Name of the calling agent's profile (context-local in a multi-profile gateway)."""
    try:
        from hermes_constants import get_hermes_home
        home = Path(get_hermes_home())
    except Exception:
        home = Path(os.environ.get("HERMES_HOME", "/opt/data"))
    return home.name if home.parent.name == "profiles" else DEFAULT_PROFILE


def library(shared: bool = False) -> Path:
    """The calling agent's own library, or the shared one. Resolve before worker threads."""
    return SHARED_DIR if shared else KNOWLEDGE_ROOT / _profile()


def _owner(lib: Path) -> str:
    """The library's owner from its folder (knowledge/<profile>/ or knowledge/shared/), whoever calls."""
    return SHARED if lib == SHARED_DIR else lib.name


def _resolve(raw: str, lib: Path) -> Path:
    raw = str(raw or "").strip().removeprefix("@file:").removeprefix("file://").strip("'\"")
    if not raw:
        raise RuntimeError("path is required: the path of the book file (PDF, DOCX, TXT or MD).")
    path = Path(raw)
    candidates = [path] if path.is_absolute() else [lib / "inbox" / raw, SHARED_DIR / "inbox" / raw, lib / raw]
    for p in candidates:
        if p.is_file():
            return p
    raise RuntimeError(f"File not found: {raw}")


_W = "http://schemas.openxmlformats.org/wordprocessingml/2006/main"
_R = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"
_REL = "http://schemas.openxmlformats.org/package/2006/relationships"
IMAGE_TYPES = {".png": "image/png", ".jpg": "image/jpeg", ".jpeg": "image/jpeg", ".webp": "image/webp"}
CONVERTIBLE = {".gif", ".bmp", ".tif", ".tiff"}
MAX_IMAGES = 300
MIN_IMAGE_BYTES = 3 * 1024      # smaller ones are bullets and icons


def _docx_content(path: Path, work: Path) -> tuple:
    """(text, images, skipped) from a .docx. Headings become markdown headings and every picture is replaced
    by a [RASM n] marker; images = [(n, file, mime)] saved in work/, skipped = pictures Gemini cannot read."""
    with zipfile.ZipFile(path) as z:
        root = ElementTree.fromstring(z.read("word/document.xml"))
        try:
            rels = ElementTree.fromstring(z.read("word/_rels/document.xml.rels"))
            targets = {r.get("Id"): r.get("Target") for r in rels.iter(f"{{{_REL}}}Relationship")}
        except KeyError:
            targets = {}
        numbers, images, skipped, lines = {}, [], 0, []
        for p in root.iter(f"{{{_W}}}p"):
            parts = []
            for el in p.iter():
                if el.tag == f"{{{_W}}}t":
                    parts.append(el.text or "")
                    continue
                rid = el.get(f"{{{_R}}}embed") or (el.get(f"{{{_R}}}id") if el.tag.endswith("imagedata") else None)
                target = targets.get(rid) if rid else None
                if not target:
                    continue
                if rid not in numbers:
                    name = "word/" + target.lstrip("/").removeprefix("word/")
                    suffix = Path(target).suffix.lower()
                    try:
                        data = z.read(name)
                    except KeyError:
                        continue
                    if len(data) < MIN_IMAGE_BYTES:
                        continue
                    if suffix not in IMAGE_TYPES and suffix not in CONVERTIBLE or len(images) >= MAX_IMAGES:
                        skipped += 1
                        continue
                    n = len(images) + 1
                    out = work / f"rasm_{n}{suffix}"
                    out.write_bytes(data)
                    mime = IMAGE_TYPES.get(suffix)
                    if not mime:
                        from PIL import Image
                        png = out.with_suffix(".png")
                        Image.open(out).convert("RGB").save(png)
                        out, mime = png, "image/png"
                    numbers[rid] = n
                    images.append((n, out, mime))
                parts.append(f" [RASM {numbers[rid]}] ")
            text = "".join(parts).strip()
            if not text:
                continue
            style = p.find(f"{{{_W}}}pPr/{{{_W}}}pStyle")
            val = style.get(f"{{{_W}}}val", "") if style is not None else ""
            level = re.search(r"(\d)$", val)
            prefix = ("#" * int(level.group(1)) if level else "#") if "heading" in val.lower() else ""
            lines.append(f"{prefix} {text}".strip())
    return "\n\n".join(lines), images, skipped


def _prepare(path: Path, work: Path) -> dict:
    """Upload the book to Gemini. Returns {parts, files, has_pages, images, skipped_images}."""
    suffix = path.suffix.lower()
    if suffix == ".pdf":
        f = gemini.upload(path, "application/pdf")
        return {"parts": [gemini.file_part(f["uri"], "application/pdf")], "files": [f], "has_pages": True,
                "images": 0, "skipped_images": 0}
    if suffix in TEXT_TYPES:
        f = gemini.upload(path, "text/plain")
        return {"parts": [gemini.file_part(f["uri"], "text/plain")], "files": [f], "has_pages": False,
                "images": 0, "skipped_images": 0}
    if suffix != ".docx":
        raise RuntimeError(f"{suffix or 'this'} format is not supported — give PDF, DOCX, TXT or MD "
                           "(for EPUB/DOC, convert to PDF or DOCX first).")
    text, images, skipped = _docx_content(path, work)
    text_path = work / "book.txt"
    text_path.write_text(text, encoding="utf-8")
    with ThreadPoolExecutor(WORKERS) as pool:
        files = list(pool.map(lambda job: gemini.upload(*job),
                              [(text_path, "text/plain")] + [(img, mime) for _, img, mime in images]))
    parts = [gemini.file_part(files[0]["uri"], "text/plain")]
    for (n, _, mime), f in zip(images, files[1:]):
        parts += [{"text": f"[RASM {n}]"}, gemini.file_part(f["uri"], mime)]
    return {"parts": parts, "files": files, "has_pages": False, "images": len(images), "skipped_images": skipped}


def _books(lib: Path) -> list:
    out = []
    for meta in sorted((lib / "books").glob("*/*/meta.json")):
        try:
            out.append(json.loads(meta.read_text(encoding="utf-8")))
        except Exception:
            continue
    return out


# --- passes -------------------------------------------------------------------

def _ask(doc: dict, prompt: str, schema: dict = None) -> tuple:
    """A question about the whole book: through the context cache when there is one."""
    if doc.get("cache"):
        return gemini.generate([{"text": prompt}], resolution=None, schema=schema, kind="book", cache=doc["cache"])
    return gemini.generate(doc["parts"] + [{"text": prompt}], resolution=None, schema=schema, system=LANGUAGE,
                           kind="book")


def _images_hint(doc: dict) -> str:
    if not doc["images"]:
        return ""
    return (f" The document's {doc['images']} pictures are attached after its text, each labelled [RASM n]; the "
            "text shows where each one appears. Read them together with the text around them and cite them as "
            "(RASM n).")


def _outline(doc: dict, focus: str) -> tuple:
    has_pages = doc["has_pages"]
    pages = ("start_page and end_page are page numbers of the PDF file itself (1 = first page of the file), "
             "not the printed page numbers. " if has_pages else "This book has no page numbers: leave pages out. ")
    prompt = (
        "Read this whole book and return its outline: the full title and a short name of 1-3 words for citations "
        "(both in the book's original language, not translated), "
        "author, year if known, the book's language, a 4-6 sentence summary of what it teaches, and every "
        f"chapter or major part in order. {pages}Skip front matter and back matter (contents, index, "
        "acknowledgements, ads)." + _images_hint(doc)
        + (f" The reader is especially interested in: {focus}." if focus else ""))
    text, tokens = _ask(doc, prompt, OUTLINE_SCHEMA)
    return _json(text), tokens


def _batches(chapters: list, has_pages: bool) -> list:
    batches, current, pages = [], [], 0
    for i, ch in enumerate(chapters, 1):
        size = max(int(ch.get("end_page") or 0) - int(ch.get("start_page") or 0) + 1, 1) if has_pages else 0
        limit_hit = len(current) >= BATCH_CHAPTERS or (has_pages and pages + size > BATCH_PAGES)
        if current and limit_hit:
            batches.append(current)
            current, pages = [], 0
        current.append((i, ch))
        pages += size
    if current:
        batches.append(current)
    return batches


def _chapter_notes(doc: dict, batch: list, focus: str) -> tuple:
    has_pages = doc["has_pages"]
    def where(ch):
        if has_pages and ch.get("start_page"):
            return f" (PDF pages {ch['start_page']}-{ch.get('end_page') or ch['start_page']})"
        return ""
    listing = "\n".join(f"{i}. {ch['title']}{where(ch)}" for i, ch in batch)
    cite = "the PDF page number as (p. N)" if has_pages else "the chapter number as (ch. N)"
    prompt = (
        f"Write detailed working notes for these chapters of the book, and only these:\n{listing}\n\n"
        "Be exhaustive: capture every distinct rule, claim, number or test result, and every example the author "
        "gives — a reader of your notes should not need the chapter. Look at the pages as images too: figures, "
        "diagrams, charts, tables, screenshots and ad samples often carry the lesson. Do not pad with general "
        "advice.\n\n"
        "For each chapter use this markdown layout (skip a bullet if the chapter has nothing for it):\n"
        "### <number>. <chapter title as in the book>\n"
        "- **Key ideas:** the chapter's main ideas, each in 1-2 sentences\n"
        "- **Formulas and frameworks:** named methods, formulas and step-by-step frameworks, with all steps\n"
        "- **Checklist:** what to check, if the chapter gives criteria\n"
        "- **Examples:** the book's examples, briefly, with what they show\n"
        f"- **Quotes:** at most 2 short quotes, each with {cite}\n"
        "- **Figures, diagrams and tables:** every meaningful figure, diagram, chart, table, screenshot or "
        "ad sample on these pages — what it shows, ALL text written in it (verbatim, original language), and the "
        f"lesson it illustrates, with {cite}; skip decorative pictures\n"
        "- **Use in content:** YOUR OWN ideas (not the author's) for using this in short videos, Reels, "
        "hooks, scripts and posts\n"
        f"After ideas, frameworks and examples, add the source: {cite}."
        + ("" if has_pages else " This book has no page numbers — never write 'p.' or invent page numbers.")
        + _images_hint(doc)
        + (f" Pay extra attention to anything about: {focus}." if focus else ""))
    return _ask(doc, prompt)


def _tag(book: dict, has_pages: bool) -> str:
    return (f"[{book['short_name']}, ch. <chapter>, p. <page>]" if has_pages
            else f"[{book['short_name']}, ch. <chapter>]")


def _book_index(notes: str, book: dict, focus: str, has_pages: bool) -> tuple:
    """The short part of BOOK.md: one-line description, core principles, chapter one-liners, topic -> chapters."""
    topics = "; ".join(f"{slug} = {title}" for slug, title in TOPICS.items())
    prompt = (
        f"Below are the chapter notes of the book \"{book['title']}\" ({book['author']}). Build the short index "
        "a content team (Instagram Reels, short videos, hooks, scripts, posts) will read before opening chapters:\n"
        "- description: one line, max 120 characters, saying what the book is useful for (topics, not praise)\n"
        "- principles: the 10-15 most important, actionable principles of the WHOLE book, each one sentence, "
        f"ending with its source as {_tag(book, has_pages)}"
        + ("" if has_pages else " (no page numbers in this book — never write 'p.')") + "\n"
        "- chapters: for every chapter number in the notes, a summary of max 15 words of what is inside "
        "(rules, frameworks, examples) so a reader knows whether to open it\n"
        f"- topics: for each of these topics the book really teaches, the chapter numbers about it: {topics}\n"
        "Use only what the notes say."
        + (f" The reader cares most about: {focus}." if focus else "")
        + "\n\nNOTES:\n" + notes)
    text, tokens = gemini.generate([{"text": prompt}], resolution=None, schema=INDEX_SCHEMA, system=LANGUAGE,
                                   kind="book")
    return _json(text), tokens


def _split_chapters(notes: str) -> dict:
    """{number: (title, markdown)} from notes made of '### <n>. <title>' sections."""
    parts = re.split(r"(?m)^### (\d+)\.\s*(.+)$", notes)
    chapters = {}
    for i in range(1, len(parts) - 2, 3):
        body = parts[i + 2].strip().rstrip("-").strip()
        chapters.setdefault(int(parts[i]), (parts[i + 1].strip(), body))
    return chapters


def _short_title(title: str) -> str:
    """'IV. Movie Advertising (Kino reklama)' -> 'Movie Advertising': for tables and file names."""
    title = re.sub(r"\s*\([^)]*\)\s*$", "", title).strip()
    return re.sub(r"^(?:[IVXLC]+|\d+)[.)]\s+|^\d+-bob[:.]?\s*|^chapter\s+\d+[:.]?\s*", "", title,
                  flags=re.I).strip() or title


def _write_book(lib: Path, folder: Path, book: dict, notes: str, index: dict, has_pages: bool) -> dict:
    """Write BOOK.md + references/chNN_*.md (removing older layouts). Returns a short summary."""
    chapters = _split_chapters(notes)
    refs = folder / "references"
    shutil.rmtree(refs, ignore_errors=True)
    refs.mkdir(parents=True)
    tag = (f"[{book['short_name']}, ch. N, p. N]" if has_pages else f"[{book['short_name']}, ch. N]")
    files = {}
    for n, (title, body) in sorted(chapters.items()):
        name = f"ch{n:02d}_{_slug(_short_title(title))[:30].strip('-') or 'chapter'}.md"
        files[n] = name
        (refs / name).write_text(
            f"# Chapter {n}. {title}\n\n_{book['title']} — {book['author'] or '?'}. Source tag: {tag}. "
            "The \"Use in content\" items are our ideas, not the book's._\n\n" + body + "\n", encoding="utf-8")

    def link(n):
        return f"[{n}](references/{files[n]})" if n in files else str(n)

    summaries = {int(c.get("number") or 0): c.get("summary", "") for c in index.get("chapters", [])}
    topics = [(t["slug"], sorted({int(c) for c in t.get("chapters", []) if int(c) in files}))
              for t in index.get("topics", []) if t.get("slug") in TOPICS]
    topics = [(s, chs) for s, chs in topics if chs]
    year = f" ({book['year']})" if book.get("year") else ""
    base = f"{lib}/books/{book['path']}"
    lines = [
        f"# {book['title']}{year} — {book['author'] or '?'}", "", book.get("summary", ""), "",
        f"**How to use:** read only the chapters you need: `{base}/references/<file>`. Cite the source as {tag}. "
        "The \"Use in content\" items in the chapters are our ideas, not the author's." + BOOK_COMPARE, "",
        "## Key principles", ""]
    lines += [f"{i}. {p}" for i, p in enumerate(index.get("principles", []), 1)]
    lines += ["", "## Chapters by topic (numbers as in the table below)", "", "| Topic | Chapters |", "|---|---|"]
    lines += [f"| {BOOK_TOPICS[s]} | {', '.join(map(str, chs))} |" for s, chs in topics if s != "other"]
    lines += ["", "## Chapters", "", "| # | Chapter | What is inside |", "|---|---|---|"]
    lines += [f"| {link(n)} | {_short_title(chapters[n][0])} | {summaries.get(n, '')} |" for n in sorted(chapters)]
    (folder / "BOOK.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    for old in ("rules.md", "notes.md", "SKILL.md"):
        (folder / old).unlink(missing_ok=True)
    return {"book_file": str(folder / "BOOK.md"), "chapters": len(files), "topics": [s for s, _ in topics],
            "description": (index.get("description") or "").strip()}


def rebuild(folder: Path) -> dict:
    """Re-cut a book's BOOK.md and chapter files from its existing notes (old notes.md or the chapter files) without
    reading the book again."""
    meta = json.loads((folder / "meta.json").read_text(encoding="utf-8"))
    if (folder / "notes.md").exists():
        notes = (folder / "notes.md").read_text(encoding="utf-8").split("\n---\n", 1)[-1]
    else:                               # already split: glue the chapter files back together
        sections = []
        for f in sorted((folder / "references").glob("ch*.md")):
            head, _, rest = f.read_text(encoding="utf-8").partition("\n")
            m = re.match(r"# (?:Chapter (\d+)|(\d+)-bob)\. (.+)", head)
            body = rest.strip().split("\n", 1)[1] if rest.strip().startswith("_") else rest
            if m:
                sections.append(f"### {m.group(1) or m.group(2)}. {m.group(3)}\n{body.strip()}")
        notes = "\n\n".join(sections)
    has_pages = str(meta.get("source_name", "")).lower().endswith(".pdf")
    index, tokens = _book_index(notes, meta, "", has_pages)
    lib = folder.parents[2]                 # <lib>/books/<author>/<book>
    info = _write_book(lib, folder, meta, notes, index, has_pages)
    meta.pop("skill", None)
    meta.update(topics=info["topics"], description=info["description"], gemini_tokens=meta.get("gemini_tokens", 0) + tokens)
    (folder / "meta.json").write_text(json.dumps(meta, ensure_ascii=False, indent=1), encoding="utf-8")
    _write_index(lib)
    return info


def _write_index(lib: Path) -> None:
    """INDEX.md: one line per book and topic -> books. Small on purpose — it is read before content work."""
    from .lessons import lessons as _lessons
    books = _books(lib)
    vids = _lessons(lib)
    owner = "Umumiy (hamma agentlar uchun)" if lib == SHARED_DIR else _owner(lib)
    lines = [f"# Kutubxona: {owner}", "",
             "Har kitob alohida: `books/<muallif>/<kitob>/BOOK.md` (qisqa: tamoyillar, mavzu → boblar, boblar "
             "ro'yxati) va `references/chNN_*.md` (bitta bob). Video darsliklar: `lessons/<darslik>/LESSON.md` "
             "(konspekt, qadamlar, format shabloni). Hech biri aralashtirilmaydi.", "",
             "## Mavzu → kitoblar va darsliklar", ""]
    for slug, title in TOPICS.items():
        having = [b["short_name"] for b in books if slug in b.get("topics", []) and slug != "other"]
        having += [f"{v['short_name']} (video)" for v in vids if slug in v.get("topics", []) and slug != "other"]
        if having:
            lines.append(f"- **{title}**: {', '.join(having)}")
    from .lessons import PARTS
    techs = [(t, v) for v in vids for t in v.get("techniques") or []]
    if techs:
        lines += ["", "## Usullar qism bo'yicha (to'liq ro'yxat: `lesson_find`)", ""]
        for part, label in PARTS.items():
            names = [f"{t.get('name') or label} ({v['short_name']})" for t, v in techs if t.get("part") == part]
            if names:
                lines.append(f"- **{label}**: {'; '.join(names[:6])}" + (f" … +{len(names) - 6}" if len(names) > 6 else ""))
    formats = [v for v in vids if v.get("format_name")]
    if formats:
        lines += ["", "## Formatlar (qayta ishlatiladigan shablonlar)", ""]
        lines += [f"- **{v['format_name']}** — `lessons/{v['path']}/LESSON.md` (manba: {v.get('source') or v['title']})"
                  for v in formats]
    if vids:
        lines += ["", "## Video darsliklar", ""]
        for v in vids:
            extra = f" · format: {v['format_name']}" if v.get("format_name") else ""
            lines.append(f"- **{v['short_name']}** — {v.get('author') or ''} {v.get('description') or ''}{extra} "
                         f"`lessons/{v['path']}/LESSON.md`".replace("—  ", "— "))
    lines += ["", "## Kitoblar", ""]
    for b in books:
        year = f", {b['year']}" if b.get("year") else ""
        lines.append(f"- **{b['short_name']}** — {b['title']} ({b.get('author') or '?'}{year}). "
                     f"{b.get('description') or ''} `books/{b['path']}/BOOK.md`")
    if not books and not vids:
        lines = lines[:4] + ["_Hozircha kitob ham, darslik ham yo'q._"]
    elif not books:
        lines.append("_Hozircha kitob yo'q._")
    (lib / "INDEX.md").write_text("\n".join(lines) + "\n", encoding="utf-8")


# --- tool ---------------------------------------------------------------------

def book_ingest(args: dict, **kwargs) -> str:
    focus = str(args.get("focus") or "").strip()
    doc, work = None, None
    try:
        lib = library(str(args.get("library") or "").lower() == SHARED)
        source = _resolve(args.get("path"), lib)
        if source.stat().st_size > MAX_BYTES:
            raise RuntimeError(f"The file is larger than {MAX_BYTES // 1024 // 1024} MB.")
        for d in ("inbox", "books"):
            (lib / d).mkdir(parents=True, exist_ok=True)
        digest = hashlib.sha256(source.read_bytes()).hexdigest()
        for owner in (lib, SHARED_DIR):
            for b in _books(owner):
                if b.get("sha256") == digest:
                    return json.dumps({"success": True, "already_in_library": True, "book": b["title"],
                                       "book_file": str(owner / "books" / b["path"] / "BOOK.md"),
                                       "next_step": "Read BOOK.md, then only the chapters you need."},
                                      ensure_ascii=False)

        work = Path(tempfile.mkdtemp(prefix="book_"))
        doc = _prepare(source, work)
        doc["cache"] = gemini.create_cache(doc["parts"], LANGUAGE)   # every pass below re-reads the book
        tokens = 0

        outline, used = _outline(doc, focus)
        tokens += used
        chapters = [c for c in outline.get("chapters") or [] if c.get("title")]
        if not chapters:
            raise RuntimeError("Could not detect the book's structure (the text could not be read or is empty).")
        title = (args.get("title") or outline.get("title") or source.stem).strip()
        author = (args.get("author") or outline.get("author") or "").strip()
        author_dir = lib / "books" / _slug(author or "nomalum-muallif")
        base = slug = _slug(outline.get("short_name") or title)
        n = 2
        while (author_dir / slug).exists():
            slug, n = f"{base}-{n}", n + 1
        book = {"title": title, "short_name": (outline.get("short_name") or title)[:40], "author": author,
                "year": outline.get("year") or "", "summary": outline.get("summary") or "",
                "path": f"{author_dir.name}/{slug}"}

        batches = _batches(chapters, doc["has_pages"])
        with ThreadPoolExecutor(WORKERS) as pool:
            results = list(pool.map(lambda b: _chapter_notes(doc, b, focus), batches))
        tokens += sum(t for _, t in results)
        notes = "\n\n".join(text.strip() for text, _ in results)

        index, used = _book_index(notes, book, focus, doc["has_pages"])
        tokens += used

        folder = author_dir / slug
        folder.mkdir(parents=True)
        target = folder / f"source{source.suffix.lower()}"
        if source.parent in (lib / "inbox", SHARED_DIR / "inbox"):
            shutil.move(str(source), target)
        else:
            shutil.copy2(source, target)
        info = _write_book(lib, folder, book, notes, index, doc["has_pages"])
        meta = {**book, "language": outline.get("language"), "sha256": digest, "source_name": source.name,
                "chapters": len(chapters), "images": doc["images"], "topics": info["topics"],
                "description": info["description"],
                "ingested_at": time.strftime("%Y-%m-%d %H:%M"), "model": gemini.model("book"),
                "gemini_tokens": tokens}
        (folder / "meta.json").write_text(json.dumps(meta, ensure_ascii=False, indent=1), encoding="utf-8")
        _write_index(lib)

        return json.dumps({
            "library": str(lib),
            "success": True, "book": title, "author": author, "chapters": info["chapters"],
            **({"images_read": doc["images"]} if doc["images"] else {}),
            **({"images_skipped": f"{doc['skipped_images']} image(s) (EMF/WMF/SVG) could not be read"}
               if doc["skipped_images"] else {}),
            "book_file": info["book_file"],
            "topics": [TOPICS[s] for s in info["topics"]], "gemini_tokens": tokens,
            "next_step": ("Read book_file (short: principles, topic -> chapters, chapter index), then only the "
                          "chapter files you need, and do the user's task citing the [book, chapter, page] tags."),
        }, ensure_ascii=False)
    except Exception as exc:
        logger.warning("book_ingest failed for %s: %s", args.get("path"), exc)
        return json.dumps({"success": False, "error": str(exc)}, ensure_ascii=False)
    finally:
        for name in [(doc or {}).get("cache")] + [f["name"] for f in (doc or {}).get("files", [])]:
            if name:
                gemini.delete(name)
        if work:
            shutil.rmtree(work, ignore_errors=True)


def book_delete(args: dict, **kwargs) -> str:
    """Remove one book folder from the calling agent's library (or the shared one) and rewrite INDEX.md."""
    query = str(args.get("book") or "").strip().lower()
    if not query:
        return json.dumps({"success": False, "error": "book is required: the book's title, short name or author"})
    lib = library(shared=args.get("library") == "shared")
    books = _books(lib)
    matches = [b for b in books if query in " ".join(str(b.get(k) or "") for k in
                                                     ("title", "short_name", "author", "path")).lower()]
    if not matches:
        from .lessons import delete as delete_lessons, lessons as _lessons
        gone = delete_lessons(lib, query) if args.get("all_matches") or len(
            [m for m in _lessons(lib) if query in json.dumps(m, ensure_ascii=False).lower()]) <= 1 else None
        if gone is None:
            return json.dumps({"success": False, "error": "Several lessons match — give a more precise name."},
                              ensure_ascii=False)
        if gone:
            _write_index(lib)
            return json.dumps({"success": True, "removed_lessons": gone, "library": _owner(lib)}, ensure_ascii=False)
        return json.dumps({"success": False, "error": f"No such book or lesson in the library: {args.get('book')}",
                           "books": [b.get("short_name") for b in books],
                           "lessons": [m.get("short_name") for m in _lessons(lib)]}, ensure_ascii=False)
    if len(matches) > 1 and not args.get("all_matches"):
        return json.dumps({"success": False, "error": "Several books match — give a more precise name.",
                           "matches": [b.get("title") for b in matches]}, ensure_ascii=False)
    removed = []
    for b in matches:
        folder = (lib / "books" / b["path"]).resolve()
        if (lib / "books").resolve() not in folder.parents:
            continue
        shutil.rmtree(folder, ignore_errors=True)
        if folder.parent.is_dir() and not any(folder.parent.iterdir()):
            folder.parent.rmdir()
        removed.append(b.get("title"))
    _write_index(lib)
    return json.dumps({"success": True, "removed": removed, "library": _owner(lib),
                       "left": [b.get("short_name") for b in _books(lib)]}, ensure_ascii=False)
