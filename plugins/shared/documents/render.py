"""Markdown -> DOCX / PDF (with KPI cards, tables and chart images from analysis.py), no code execution by
the agent. Excel workbooks are built in excel.py.

Libraries (python-docx, openpyxl, reportlab, lxml) live in /opt/data/pylib — installed there because the
image's venv has no pip and is replaced on every image update. The path is appended (never prepended), so
nothing in the Hermes venv is shadowed. Files go to /opt/data/exports/<date>/, outside any profile folder,
so whichever agent talks to the user may deliver them (MEDIA:<path>) and the dashboard can download them."""

import os
import re
import sys
import time
from pathlib import Path

PYLIB = os.environ.get("MARKETOLOG_PYLIB", "/opt/data/pylib")
EXPORTS = Path(os.environ.get("MARKETOLOG_EXPORTS", "/opt/data/exports"))
FONT_DIR = "/usr/share/fonts/truetype/dejavu"
MAX_ROWS = 50_000


def _libs() -> None:
    if PYLIB not in sys.path and Path(PYLIB).is_dir():
        sys.path.append(PYLIB)


def out_path(title: str, ext: str) -> Path:
    slug = re.sub(r"[^a-z0-9]+", "-", (title or "hujjat").lower().replace("'", "").replace("ʻ", "")
                  .replace("‘", "").replace("’", "")).strip("-")[:60] or "hujjat"
    folder = EXPORTS / time.strftime("%Y-%m-%d")
    folder.mkdir(parents=True, exist_ok=True)
    return folder / f"{slug}-{time.strftime('%H%M%S')}.{ext}"


# --- markdown subset ------------------------------------------------------------

_INLINE = re.compile(r"(\*\*[^*]+\*\*|\*[^*\s][^*]*\*|`[^`]+`|\[[^\]]+\]\([^)]+\))")


def inline(text: str) -> list:
    """[(text, bold, italic, code)] from **bold**, *italic*, `code`, [link](url)."""
    runs = []
    for part in _INLINE.split(text):
        if not part:
            continue
        if part.startswith("**") and part.endswith("**"):
            runs.append((part[2:-2], True, False, False))
        elif part.startswith("`") and part.endswith("`"):
            runs.append((part[1:-1], False, False, True))
        elif part.startswith("[") and "](" in part:
            label, url = part[1:-1].split("](", 1)
            runs.append((f"{label} ({url})" if url != label else label, False, False, False))
        elif part.startswith("*") and part.endswith("*") and len(part) > 2:
            runs.append((part[1:-1], False, True, False))
        else:
            runs.append((part, False, False, False))
    return runs


def blocks(md: str) -> list:
    """Headings, paragraphs, bullet/numbered items (with level), tables, rules, page breaks, images."""
    out, para, table = [], [], []

    def flush():
        if para:
            out.append({"type": "p", "text": " ".join(s.strip() for s in para)})
            para.clear()
        if table:
            rows = [[c.strip() for c in r.strip().strip("|").split("|")] for r in table]
            rows = [r for r in rows if not all(re.fullmatch(r":?-{2,}:?", c or "-") for c in r)]
            if rows:
                out.append({"type": "table", "rows": rows})
            table.clear()

    for raw in (md or "").replace("\r\n", "\n").split("\n"):
        line = raw.rstrip()
        stripped = line.strip()
        if stripped.startswith("|") and stripped.count("|") >= 2:
            if para:
                flush()
            table.append(stripped)
            continue
        if table:
            flush()
        if not stripped:
            flush()
            continue
        m = re.match(r"^(#{1,4})\s+(.*)", stripped)
        if m:
            flush()
            out.append({"type": "h", "level": len(m.group(1)), "text": m.group(2).strip()})
            continue
        if re.fullmatch(r"(-{3,}|\*{3,}|_{3,})", stripped):
            flush()
            out.append({"type": "hr"})
            continue
        m = re.fullmatch(r"!\[([^\]]*)\]\(\s*([^)\s]+)\s*\)", stripped)
        if m:                                   # ![caption](/opt/data/exports/…/design.png) on its own line
            flush()
            out.append({"type": "embed", "ref": f"img:{m.group(2)}", "alt": m.group(1).strip()})
            continue
        m = re.fullmatch(r"\[\[\s*([a-z]+(?::[^\]]+)?)\s*\]\]", stripped)
        if m:
            flush()
            out.append({"type": "embed", "ref": m.group(1).strip()})
            continue
        if stripped in ("<pagebreak>", "\\pagebreak"):
            flush()
            out.append({"type": "pagebreak"})
            continue
        indent = (len(line) - len(line.lstrip(" "))) // 2
        m = re.match(r"^([-*•])\s+(.*)", stripped)
        if m:
            flush()
            out.append({"type": "li", "ordered": False, "level": min(indent, 3), "text": m.group(2)})
            continue
        m = re.match(r"^(\d+)[.)]\s+(.*)", stripped)
        if m:
            flush()
            out.append({"type": "li", "ordered": True, "num": int(m.group(1)), "level": min(indent, 3),
                        "text": m.group(2)})
            continue
        para.append(stripped)
    flush()
    return out


# --- DOCX ---------------------------------------------------------------------

def theme(style: dict = None) -> dict:
    """Look the client asked for: accent colour (headings, table headers, KPI values), font size, orientation."""
    style = style or {}
    accent = str(style.get("accent_color") or "#1F3A5F").strip()
    if not re.fullmatch(r"#?[0-9a-fA-F]{6}", accent):
        accent = "#1F3A5F"
    accent = accent.lstrip("#").upper()
    rgb = [int(accent[i:i + 2], 16) for i in (0, 2, 4)]
    mix = lambda k: "".join(f"{round(c + (255 - c) * k):02X}" for c in rgb)
    try:
        size = max(8, min(float(style.get("font_size") or 10), 16))
    except (TypeError, ValueError):
        size = 10
    orientation = str(style.get("orientation") or "auto").lower()
    return {"accent": accent, "header": mix(0.86), "card": mix(0.92), "size": size,
            "orientation": orientation if orientation in ("portrait", "landscape") else "auto"}


def _wide(parsed: list, embeds: dict) -> bool:
    return any(max(len(r) for r in (b["rows"] if b["type"] == "table" else embeds[b["ref"]]["rows"])) > 5
               for b in parsed if b["type"] == "table" or (b["type"] == "embed" and embeds[b["ref"]]["kind"] == "table"))


IMAGE_ROOT = Path(os.environ.get("MARKETOLOG_IMAGE_ROOT", "/opt/data"))
IMAGE_EXT = {".png", ".jpg", ".jpeg", ".webp"}


def _with_images(parsed: list, embeds: dict) -> dict:
    """Embeds for Markdown images ![caption](path) — image files under /opt/data only (finished designs, photos the
    client sent); a missing or outside path is left out."""
    embeds = dict(embeds or {})
    root = IMAGE_ROOT.resolve()
    for b in parsed:
        ref = b.get("ref") or ""
        if b["type"] != "embed" or not ref.startswith("img:") or ref in embeds:
            continue
        try:
            path = Path(ref[4:]).expanduser().resolve()
            ok = path.is_file() and path.suffix.lower() in IMAGE_EXT and root in path.parents
        except OSError:
            ok = False
        if ok:
            embeds[ref] = {"kind": "photo", "path": path, "alt": b.get("alt") or ""}
    return embeds


def _photo_size(path: Path, max_w: float, max_h: float) -> tuple:
    """(width, height) that keeps the picture's own proportions inside max_w × max_h (any one unit)."""
    from PIL import Image as PILImage
    with PILImage.open(path) as im:
        w, h = im.size
    scale = min(max_w / w, max_h / h)
    return w * scale, h * scale


def _order(parsed: list, embeds: dict) -> list:
    """Blocks with [[ref]] placeholders resolved; KPIs not placed go first, other unplaced embeds last."""
    embeds = embeds or {}
    used = {b["ref"] for b in parsed if b["type"] == "embed"}
    head = [{"type": "embed", "ref": "kpis"}] if "kpis" in embeds and "kpis" not in used else []
    tail = [{"type": "embed", "ref": r} for r in embeds if r not in used and r != "kpis"]
    return [b for b in head + parsed + tail if b["type"] != "embed" or b["ref"] in embeds]


def to_docx(title: str, md: str, path: Path, subtitle: str = None, embeds: dict = None, style: dict = None) -> Path:
    _libs()
    from docx import Document
    from docx.enum.table import WD_TABLE_ALIGNMENT
    from docx.oxml import OxmlElement
    from docx.oxml.ns import qn
    from docx.shared import Pt, RGBColor

    doc = Document()
    section = doc.sections[0]
    th = theme(style)
    raw = blocks(md)
    embeds = _with_images(raw, embeds)
    parsed = _order(raw, embeds)
    if th["orientation"] == "landscape" or (th["orientation"] == "auto" and _wide(parsed, embeds)):
        from docx.enum.section import WD_ORIENT
        section.orientation = WD_ORIENT.LANDSCAPE
        section.page_width, section.page_height = section.page_height, section.page_width
    from docx.shared import Emu
    usable = Emu(int(section.page_width - section.left_margin - section.right_margin))
    style = doc.styles["Normal"]
    style.font.name = "Calibri"
    style.font.size = Pt(th["size"] + 1)
    accent_rgb = RGBColor.from_string(th["accent"])
    for name in ("Title", "Heading 1", "Heading 2", "Heading 3"):
        try:
            doc.styles[name].font.color.rgb = accent_rgb
        except KeyError:
            pass
    doc.add_heading(title, level=0)
    if subtitle:
        p = doc.add_paragraph(subtitle)
        p.runs[0].font.color.rgb = RGBColor(0x66, 0x66, 0x66)

    def add_runs(par, text, size=None):
        for t, bold, italic, code in inline(text):
            run = par.add_run(t)
            run.bold, run.italic = bold, italic
            if size:
                run.font.size = Pt(size)
            if code:
                run.font.name = "Consolas"

    def add_table(rows, header_fill=th["header"]):
        from docx.shared import Emu
        cols = max(len(r) for r in rows)
        table = doc.add_table(rows=len(rows), cols=cols)
        table.style = "Table Grid"
        table.alignment = WD_TABLE_ALIGNMENT.CENTER
        table.autofit = False
        widths = _col_widths(rows, cols, usable.pt * 0.98, char_pt=5.6)
        for i, r in enumerate(rows):
            for j in range(cols):
                cell = table.cell(i, j)
                cell.width = Emu(int(widths[j] * 12700))
                cell.text = ""
                add_runs(cell.paragraphs[0], str(r[j]) if j < len(r) and r[j] is not None else "", size=9)
                if i == 0:
                    for run in cell.paragraphs[0].runs:
                        run.bold = True
                    shade = OxmlElement("w:shd")
                    shade.set(qn("w:val"), "clear")
                    shade.set(qn("w:fill"), header_fill)
                    cell._tc.get_or_add_tcPr().append(shade)
        doc.add_paragraph()

    from docx.shared import Cm
    for b in parsed:
        if b["type"] == "embed":
            e = embeds[b["ref"]]
            if e.get("title"):
                doc.add_heading(e["title"], level=2)
            if e["kind"] == "kpis":
                items = e["items"]
                for start in range(0, len(items), 4):
                    chunk = items[start:start + 4]
                    table = doc.add_table(rows=2, cols=len(chunk))
                    table.alignment = WD_TABLE_ALIGNMENT.CENTER
                    for j, it in enumerate(chunk):
                        top, bottom = table.cell(0, j), table.cell(1, j)
                        for cell in (top, bottom):
                            shade = OxmlElement("w:shd")
                            shade.set(qn("w:val"), "clear")
                            shade.set(qn("w:fill"), th["card"])
                            cell._tc.get_or_add_tcPr().append(shade)
                        r = top.paragraphs[0].add_run(it["label"])
                        r.font.size, r.bold = Pt(9), True
                        r.font.color.rgb = RGBColor(0x55, 0x55, 0x55)
                        r = bottom.paragraphs[0].add_run(it["text"])
                        r.font.size, r.bold = Pt(20), True
                        r.font.color.rgb = accent_rgb
                        if it.get("note"):
                            n = bottom.add_paragraph().add_run(it["note"])
                            n.font.size = Pt(8)
                    doc.add_paragraph()
            elif e["kind"] == "table":
                add_table(e["rows"])
            elif e["kind"] == "image":
                doc.add_picture(str(e["path"]), width=min(Cm(16), usable))
            elif e["kind"] == "photo":                     # 16 × 20 cm at most, own proportions
                w, h = _photo_size(e["path"], min(16 * 360000, int(usable)), 20 * 360000)
                doc.add_picture(str(e["path"]), width=Emu(int(w)), height=Emu(int(h)))
                if e.get("alt"):
                    r = doc.add_paragraph().add_run(e["alt"])
                    r.italic, r.font.size = True, Pt(8)
            continue
        if b["type"] == "h":
            doc.add_heading(b["text"].replace("**", ""), level=min(b["level"], 4))
        elif b["type"] == "p":
            add_runs(doc.add_paragraph(), b["text"])
        elif b["type"] == "li":
            name = "List Number" if b["ordered"] else "List Bullet"
            if b["level"]:
                name += f" {min(b['level'] + 1, 3)}"
            add_runs(doc.add_paragraph(style=name), b["text"])
        elif b["type"] == "table":
            add_table(b["rows"])
        elif b["type"] == "hr":
            doc.add_paragraph("―" * 30)
        elif b["type"] == "pagebreak":
            doc.add_page_break()
    doc.save(path)
    return path


# --- PDF ----------------------------------------------------------------------

def _fonts() -> None:
    from reportlab.pdfbase import pdfmetrics
    from reportlab.pdfbase.ttfonts import TTFont
    from reportlab.lib.fonts import addMapping

    if "DejaVu" in pdfmetrics.getRegisteredFontNames():
        return
    pdfmetrics.registerFont(TTFont("DejaVu", f"{FONT_DIR}/DejaVuSans.ttf"))
    pdfmetrics.registerFont(TTFont("DejaVu-Bold", f"{FONT_DIR}/DejaVuSans-Bold.ttf"))
    pdfmetrics.registerFont(TTFont("DejaVuMono", f"{FONT_DIR}/DejaVuSansMono.ttf"))
    addMapping("DejaVu", 0, 0, "DejaVu")
    addMapping("DejaVu", 1, 0, "DejaVu-Bold")
    addMapping("DejaVu", 0, 1, "DejaVu")         # no oblique file on the server
    addMapping("DejaVu", 1, 1, "DejaVu-Bold")


def _xml(text: str) -> str:
    out = []
    for t, bold, italic, code in inline(text):
        t = t.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
        if code:
            t = f'<font face="DejaVuMono">{t}</font>'
        if bold:
            t = f"<b>{t}</b>"
        if italic:
            t = f"<i>{t}</i>"
        out.append(t)
    return "".join(out)


def _col_widths(rows: list, cols: int, width: float, char_pt: float = 5.2) -> list:
    """Long text columns get the room, but no column is narrower than its longest word or its header."""
    want, floor = [], []
    for j in range(cols):
        cells = [str(r[j]) if j < len(r) and r[j] is not None else "" for r in rows]
        words = [w for c in cells for w in c.split()] or [""]
        # dates, formats, short labels must stay whole; a very long word in a text column may wrap
        floor.append(max(min(max(len(w) for w in words), 14), min(len(cells[0]) + 2, 16), 4) + 2)   # bold header
        want.append(min(max(len(c) for c in cells) + 2, 60))
    want = [max(w, f) for w, f in zip(want, floor)]
    unit = width / sum(want)
    widths = [w * unit for w in want]
    floor_pts = [f * char_pt for f in floor]              # ~5.2 pt per character at 8.5 pt, ~5.6 at 9 pt
    if sum(floor_pts) >= width:
        # short columns (dates, formats, labels) keep their room; long text columns give way
        keep = [j for j in range(cols) if want[j] <= 18]
        fixed = sum(floor_pts[j] for j in keep)
        rest = sum(floor_pts[j] for j in range(cols) if j not in keep) or 1
        scale = max(width * 0.95 - fixed, width * 0.3) / rest
        floor_pts = [f if j in keep else f * scale for j, f in enumerate(floor_pts)]
    short = [j for j in range(cols) if widths[j] < floor_pts[j]]
    if short:
        fixed = sum(floor_pts[j] for j in short)
        rest = [j for j in range(cols) if j not in short]
        scale = (width - fixed) / sum(widths[j] for j in rest) if rest else 1
        widths = [floor_pts[j] if j in short else widths[j] * scale for j in range(cols)]
    return widths


def to_pdf(title: str, md: str, path: Path, subtitle: str = None, embeds: dict = None, style: dict = None) -> Path:
    _libs()
    from reportlab.lib import colors
    from reportlab.lib.pagesizes import A4, landscape
    from reportlab.lib.styles import ParagraphStyle
    from reportlab.lib.units import mm
    from reportlab.platypus import (HRFlowable, Image, PageBreak, Paragraph, SimpleDocTemplate, Spacer, Table,
                                    TableStyle)

    _fonts()
    th = theme(style)
    raw = blocks(md)
    embeds = _with_images(raw, embeds)
    parsed = _order(raw, embeds)
    wide = th["orientation"] == "landscape" or (th["orientation"] == "auto" and _wide(parsed, embeds))
    size = landscape(A4) if wide else A4
    doc = SimpleDocTemplate(str(path), pagesize=size, leftMargin=16 * mm, rightMargin=16 * mm,
                            topMargin=16 * mm, bottomMargin=16 * mm, title=title)
    base = ParagraphStyle("base", fontName="DejaVu", fontSize=th["size"], leading=th["size"] * 1.4)
    accent, header_bg, card_bg = (colors.HexColor("#" + th[k]) for k in ("accent", "header", "card"))
    st = {
        "title": ParagraphStyle("t", parent=base, fontName="DejaVu-Bold", fontSize=20, leading=25, spaceAfter=4),
        "sub": ParagraphStyle("s", parent=base, textColor=colors.HexColor("#666666"), spaceAfter=10),
        1: ParagraphStyle("h1", parent=base, fontName="DejaVu-Bold", fontSize=15, leading=19, spaceBefore=10,
                          spaceAfter=5, textColor=accent, keepWithNext=1),
        2: ParagraphStyle("h2", parent=base, fontName="DejaVu-Bold", fontSize=12.5, leading=16, spaceBefore=8,
                          spaceAfter=4, textColor=accent, keepWithNext=1),
        3: ParagraphStyle("h3", parent=base, fontName="DejaVu-Bold", fontSize=11, leading=14, spaceBefore=6,
                          spaceAfter=3, keepWithNext=1),
        "p": ParagraphStyle("p", parent=base, spaceAfter=5),
        "cell": ParagraphStyle("c", parent=base, fontSize=8.5, leading=11),
        "head": ParagraphStyle("hc", parent=base, fontName="DejaVu-Bold", fontSize=8.5, leading=11),
        "caption": ParagraphStyle("cap", parent=base, fontSize=8, leading=10, textColor=colors.HexColor("#666666"),
                                  spaceAfter=6),
    }
    story = [Paragraph(_xml(title), st["title"])]
    if subtitle:
        story.append(Paragraph(_xml(subtitle), st["sub"]))
    width = size[0] - 32 * mm

    def make_table(rows):
        cols = max(len(r) for r in rows)
        data = [[Paragraph(_xml(str(r[j]) if j < len(r) and r[j] is not None else ""),
                           st["head"] if i == 0 else st["cell"]) for j in range(cols)] for i, r in enumerate(rows)]
        table = Table(data, colWidths=_col_widths(rows, cols, width), repeatRows=1)
        table.setStyle(TableStyle([
            ("BACKGROUND", (0, 0), (-1, 0), header_bg),
            ("GRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#B8C4D6")),
            ("VALIGN", (0, 0), (-1, -1), "TOP"),
            ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#F7F9FC")]),
        ]))
        return [table, Spacer(1, 8)]

    kpi_label = ParagraphStyle("kl", parent=base, fontName="DejaVu-Bold", fontSize=8, textColor=colors.HexColor("#555555"))
    kpi_value = ParagraphStyle("kv", parent=base, fontName="DejaVu-Bold", fontSize=18, leading=22,
                               textColor=accent)
    kpi_note = ParagraphStyle("kn", parent=base, fontSize=7, textColor=colors.HexColor("#777777"))
    loose = {lvl: ParagraphStyle(f"h{lvl}l", parent=st[lvl], keepWithNext=0) for lvl in (1, 2, 3)}

    def is_table(b):
        return b and (b["type"] == "table" or (b["type"] == "embed" and embeds[b["ref"]]["kind"] == "table"))

    for n, b in enumerate(parsed):
        nxt = parsed[n + 1] if n + 1 < len(parsed) else None
        if b["type"] == "embed":
            e = embeds[b["ref"]]
            if e.get("title"):
                story.append(Paragraph(_xml(e["title"]), loose[2] if e["kind"] == "table" else st[2]))
            if e["kind"] == "kpis":
                for start in range(0, len(e["items"]), 4):
                    chunk = e["items"][start:start + 4]
                    cells = [[Paragraph(_xml(it["label"]), kpi_label), Paragraph(_xml(it["text"]), kpi_value)]
                             + ([Paragraph(_xml(it["note"]), kpi_note)] if it.get("note") else []) for it in chunk]
                    t = Table([cells], colWidths=[width / 4 - 4] * len(chunk))
                    t.setStyle(TableStyle([("BACKGROUND", (0, 0), (-1, -1), card_bg),
                                           ("BOX", (0, 0), (-1, -1), 0.4, colors.HexColor("#D0D7E2")),
                                           ("INNERGRID", (0, 0), (-1, -1), 4, colors.white),
                                           ("VALIGN", (0, 0), (-1, -1), "TOP")]))
                    story += [t, Spacer(1, 8)]
            elif e["kind"] == "table":
                story += make_table(e["rows"])
            elif e["kind"] == "image":
                story += [Image(str(e["path"]), width=width, height=width * 4.2 / 8), Spacer(1, 6)]
            elif e["kind"] == "photo":                     # own proportions, at most 180 mm high
                w, h = _photo_size(e["path"], width, 180 * mm)
                story.append(Image(str(e["path"]), width=w, height=h))
                story.append(Paragraph(_xml(e["alt"]), st["caption"]) if e.get("alt") else Spacer(1, 6))
            continue
        if b["type"] == "h":
            lvl = min(b["level"], 3)
            # a heading travels with the next paragraph or chart; a table can split across pages on its own
            story.append(Paragraph(_xml(b["text"]), loose[lvl] if is_table(nxt) else st[lvl]))
        elif b["type"] == "p":
            story.append(Paragraph(_xml(b["text"]), st["p"]))
        elif b["type"] == "li":
            bullet = f"{b['num']}." if b["ordered"] else "•"
            style = ParagraphStyle("li", parent=st["p"], leftIndent=12 + 12 * b["level"], bulletIndent=2 + 12 * b["level"],
                                   spaceAfter=2)
            story.append(Paragraph(_xml(b["text"]), style, bulletText=bullet))
        elif b["type"] == "table":
            story += make_table(b["rows"])
        elif b["type"] == "hr":
            story.append(HRFlowable(width="100%", color=colors.HexColor("#CCCCCC"), spaceBefore=4, spaceAfter=6))
        elif b["type"] == "pagebreak":
            story.append(PageBreak())

    def footer(canvas, d):
        canvas.setFont("DejaVu", 8)
        canvas.setFillColor(colors.HexColor("#888888"))
        canvas.drawRightString(size[0] - 16 * mm, 9 * mm, f"{d.page}")

    doc.build(story, onFirstPage=footer, onLaterPages=footer)
    return path


# --- XLSX ---------------------------------------------------------------------

def _number(value):
    """'12 400' / '12,5' / '35%' -> numbers, so Excel can sum and chart them; everything else unchanged."""
    if isinstance(value, (int, float)) or value is None:
        return value
    s = str(value).strip()
    pct = s.endswith("%")
    t = s.rstrip("%").replace(" ", "").replace(" ", "")
    if re.fullmatch(r"-?\d+([.,]\d+)?", t):
        n = float(t.replace(",", "."))
        n = int(n) if n.is_integer() and not pct else n
        return n / 100 if pct else n
    return value
