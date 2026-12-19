"""document_read: open a file the user sent (Telegram/dashboard attachment) or any file under /opt/data (or the
knowledge libraries) and
return its content in a form the agent can use — Excel/CSV as tables (ready for spreadsheet_create /
document_create `data`), Word as Markdown with its tables, PDF text by page, PowerPoint slide by slide."""

import csv
import json
import re
from pathlib import Path

from ..library.books import KNOWLEDGE_ROOT, SHARED_DIR, library
from .render import _libs

ROOT = Path("/opt/data")
MAX_CHARS = 60_000
MAX_ROWS = 300
TEXT_EXT = {".txt", ".md", ".markdown", ".json", ".log", ".yaml", ".yml", ".xml", ".html", ".htm"}


def _resolve(raw: str) -> Path:
    raw = str(raw or "").strip().removeprefix("file://").removeprefix("@file:").strip("'\"")
    if not raw:
        raise ValueError("path is required: the file's path (the path of the file attached in the chat)")
    path = Path(raw)
    if not path.is_absolute():
        hits = []
        for base in _search_dirs():
            hits += [p for p in base.rglob(path.name) if p.is_file()] if base.is_dir() and path.name else []
        hits.sort(key=lambda p: p.stat().st_mtime, reverse=True)
        path = hits[0] if hits else path
    path = path.resolve()
    if ROOT.resolve() not in path.parents and KNOWLEDGE_ROOT.resolve() not in path.parents:
        raise ValueError(f"Only files inside /opt/data or {KNOWLEDGE_ROOT} can be read: {raw}")
    if path.name == ".env" or "secrets" in path.parts:
        raise ValueError("This file may not be read.")
    if not path.is_file():
        raise ValueError(f"File not found: {raw}")
    return path


def _search_dirs() -> list:
    """Where attachments land: the calling profile's cache, the root cache, exports and library inboxes."""
    try:
        from hermes_constants import get_hermes_home
        home = Path(get_hermes_home())
    except Exception:
        home = ROOT
    return [home / "cache", ROOT / "cache", ROOT / "exports", library() / "inbox", SHARED_DIR / "inbox",
            home / "workspace"]


def _cell(v):
    if v is None:
        return None
    if hasattr(v, "isoformat"):
        return v.isoformat()[:19].replace("T", " ").removesuffix(" 00:00:00")
    if isinstance(v, float) and v.is_integer():
        return int(v)
    return v


def _table(rows: list, max_rows: int) -> dict:
    """First non-empty row = header; trailing empty columns and rows dropped."""
    rows = [[_cell(c) for c in r] for r in rows]
    rows = [r for r in rows if any(c not in (None, "") for c in r)]
    if not rows:
        return {"columns": [], "rows": [], "row_count": 0}
    width = max(max((i + 1 for i, c in enumerate(r) if c not in (None, "")), default=0) for r in rows)
    rows = [(r + [None] * width)[:width] for r in rows]
    # Sheets often start with a title line ("Statistika oktyabr") above the real table: the header is the
    # first row filled across most of the table's width.
    filled = [sum(c not in (None, "") for c in r) for r in rows]
    need = max(2, -(-width * 6 // 10)) if width > 1 else 1
    start = next((i for i, n in enumerate(filled) if n >= need), 0)
    title = " · ".join(str(c) for r in rows[:start] for c in r if c not in (None, ""))
    header = [str(c) if c not in (None, "") else f"Ustun {i + 1}" for i, c in enumerate(rows[start])]
    body = rows[start + 1:]
    out = {"columns": header, "rows": body[:max_rows], "row_count": len(body)}
    if title:
        out["title"] = title
    if len(body) > max_rows:
        out["truncated"] = f"{max_rows} of {len(body)} rows returned (raise it with max_rows)"
    return out


def _xlsx(path: Path, args: dict) -> dict:
    _libs()
    import openpyxl
    max_rows = _max_rows(args)
    wb = openpyxl.load_workbook(path, data_only=True, read_only=True)
    formulas = None
    wanted = args.get("sheets")
    sheets = []
    for ws in wb.worksheets:
        if wanted and ws.title not in wanted:
            continue
        rows = [list(r) for r in ws.iter_rows(values_only=True)]
        t = _table(rows, max_rows)
        if t["rows"] and all(all(c is None for c in r) for r in t["rows"][:20]) and formulas is None:
            formulas = openpyxl.load_workbook(path, read_only=True)       # values never cached: show formulas
        if formulas is not None:
            t = _table([list(r) for r in formulas[ws.title].iter_rows(values_only=True)], max_rows)
            t["note"] = "Formulalar qiymati saqlanmagan — formula matni berildi"
        sheets.append({"name": ws.title, **t})
    return {"kind": "spreadsheet", "sheets": sheets,
            "as_data": [{"name": s["name"], "columns": s["columns"], "rows": s["rows"]} for s in sheets if s["columns"]],
            "next_step": "To analyse: pass as_data (and derived/kpis/summaries/charts) to spreadsheet_create or "
                         "document_create — the tool computes the numbers."}


def _csv(path: Path, args: dict) -> dict:
    text = path.read_text(encoding="utf-8-sig", errors="replace")
    try:
        dialect = csv.Sniffer().sniff(text[:5000], delimiters=",;\t|")
    except csv.Error:
        dialect = csv.excel
    t = _table(list(csv.reader(text.splitlines(), dialect)), _max_rows(args))
    return {"kind": "spreadsheet", "sheets": [{"name": path.stem, **t}],
            "as_data": [{"name": path.stem[:31], "columns": t["columns"], "rows": t["rows"]}]}


def _docx(path: Path, args: dict) -> dict:
    _libs()
    import docx
    from docx.table import Table
    from docx.text.paragraph import Paragraph

    d = docx.Document(path)
    lines, tables = [], []
    for el in d.element.body.iterchildren():
        tag = el.tag.rsplit("}", 1)[-1]
        if tag == "p":
            p = Paragraph(el, d)
            text = p.text.strip()
            if not text:
                continue
            style = (p.style.name if p.style is not None else "") or ""
            m = re.match(r"Heading (\d)", style)
            if style == "Title":
                lines.append(f"# {text}")
            elif m:
                lines.append("#" * min(int(m.group(1)) + 1, 4) + " " + text)
            elif "List" in style:
                lines.append(f"- {text}")
            else:
                lines.append(text)
            lines.append("")
        elif tag == "tbl":
            t = Table(el, d)
            rows = [[c.text.strip().replace("\n", " ").replace("|", "/") for c in r.cells] for r in t.rows]
            if rows:
                tables.append(_table(rows, _max_rows(args)))
                lines.append("| " + " | ".join(rows[0]) + " |")
                lines.append("|" + "---|" * len(rows[0]))
                lines += ["| " + " | ".join(r) + " |" for r in rows[1:]]
                lines.append("")
    return {"kind": "document", **_paged("\n".join(lines), args), "tables": len(tables),
            "as_data": [{"name": f"Jadval {i + 1}", "columns": t["columns"], "rows": t["rows"]}
                        for i, t in enumerate(tables) if t["columns"]]}


def _pdf(path: Path, args: dict) -> dict:
    _libs()
    from pypdf import PdfReader

    reader = PdfReader(str(path))
    total = len(reader.pages)
    pages = _page_list(args.get("pages"), total)
    parts, empty = [], 0
    for n in pages:
        text = (reader.pages[n - 1].extract_text() or "").strip()
        if len(text) < 20:
            empty += 1
        parts.append(f"## Sahifa {n}\n\n{text}")
    out = {"kind": "pdf", "pages_total": total, "pages_read": f"{pages[0]}-{pages[-1]}" if pages else "",
           **_paged("\n\n".join(parts), args)}
    if pages and empty >= max(1, len(pages) // 2):
        out["note"] = ("Most pages have no text — the PDF may be scanned (images). If it is a book or a long "
                       "document, read it with book_ingest (Gemini also reads images).")
    return out


def _pptx(path: Path, args: dict) -> dict:
    _libs()
    from pptx import Presentation

    prs = Presentation(str(path))
    lines = []
    for n, slide in enumerate(prs.slides, 1):
        title = slide.shapes.title.text.strip() if slide.shapes.title is not None and slide.shapes.title.has_text_frame else ""
        lines.append(f"## Slayd {n}" + (f": {title}" if title else ""))
        for shape in slide.shapes:
            if shape == slide.shapes.title:
                continue
            if shape.has_text_frame:
                for para in shape.text_frame.paragraphs:
                    text = "".join(r.text for r in para.runs).strip()
                    if text:
                        lines.append(("  " * para.level) + f"- {text}")
            if getattr(shape, "has_table", False) and shape.has_table:
                rows = [[c.text.strip().replace("|", "/") for c in r.cells] for r in shape.table.rows]
                if rows:
                    lines += ["| " + " | ".join(rows[0]) + " |", "|" + "---|" * len(rows[0])]
                    lines += ["| " + " | ".join(r) + " |" for r in rows[1:]]
            if shape.shape_type == 13:
                lines.append("- [rasm]")
        if slide.has_notes_slide:
            notes = slide.notes_slide.notes_text_frame.text.strip()
            if notes:
                lines.append(f"> Izoh: {notes}")
        lines.append("")
    return {"kind": "presentation", "slides": len(prs.slides), **_paged("\n".join(lines), args)}


def _text(path: Path, args: dict) -> dict:
    return {"kind": "text", **_paged(path.read_text(encoding="utf-8", errors="replace"), args)}


def _max_rows(args: dict) -> int:
    try:
        return max(1, min(int(args.get("max_rows") or MAX_ROWS), 5000))
    except (TypeError, ValueError):
        return MAX_ROWS


def _page_list(spec, total: int) -> list:
    if not spec:
        return list(range(1, total + 1))
    out = []
    for part in str(spec).replace(" ", "").split(","):
        a, _, b = part.partition("-")
        lo, hi = int(a), int(b or a)
        out += list(range(max(1, lo), min(total, hi) + 1))
    return sorted(set(out))


def _paged(text: str, args: dict) -> dict:
    try:
        offset = max(0, int(args.get("offset") or 0))
    except (TypeError, ValueError):
        offset = 0
    chunk = text[offset:offset + MAX_CHARS]
    out = {"content": chunk, "chars_total": len(text)}
    if offset + MAX_CHARS < len(text):
        out["next_offset"] = offset + MAX_CHARS
        out["note_more"] = f"There is more: call again with offset={offset + MAX_CHARS}."
    return out


READERS = {".xlsx": _xlsx, ".xlsm": _xlsx, ".csv": _csv, ".tsv": _csv, ".docx": _docx, ".pdf": _pdf,
           ".pptx": _pptx}


def read(args: dict) -> dict:
    path = _resolve(args.get("path"))
    ext = path.suffix.lower()
    if ext in (".xls", ".doc", ".ppt"):
        raise ValueError(f"The old {ext} format can't be read — ask the user to send it as {ext}x (or PDF).")
    reader = READERS.get(ext) or (_text if ext in TEXT_EXT else None)
    if reader is None:
        raise ValueError(f"Files of type {ext or 'unknown'} can't be read. Supported: xlsx, csv, docx, pdf, pptx, txt, md.")
    out = reader(path, args)
    out = {"file": str(path), "name": path.name, **out}
    json.dumps(out, ensure_ascii=False, default=str)      # fail here, not in the gateway, on odd cell types
    return out
