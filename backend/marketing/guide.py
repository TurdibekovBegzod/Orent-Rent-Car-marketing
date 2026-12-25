"""Marketing → Guide: the AI seller's guide as rules by topic, kept in the database (GuideRule). Each rule's title, its
line of what it is about and its text are sealed (vault.py); its name (random), place in the list and switch are
plain. A rule switched off stays on the page and is not given to the seller. Nothing is made up: the list starts empty.

"Add a rule" sends only a text: the rule's title is taken from its own first line when none is typed. A Word, Excel,
PDF or text file chosen in that dialog is only read here (extract): its text goes back to the page's box, to be looked
over and saved like any other rule; the file itself is not kept.
"""

from __future__ import annotations

import io
import re
import secrets
import zipfile
from typing import Any, Dict, List, Mapping, Optional
from xml.etree import ElementTree

from django.db import transaction
from django.db.models import Max

from .brands import BrandError, _say
from .models import GuideRule

MAX_TEXT = 200_000                 # one rule's text, in characters
MAX_CHARS = 30_000                 # what the seller is given with every message, all rules switched on together
MAX_RULES = 200
MAX_TITLE = 120
MAX_FILE = 10 * 2**20              # a file read for its text (nginx lets 11 MB through to /api/marketing/guide/extract)
MAX_UNZIPPED = 60 * 2**20          # a Word or Excel file's part, unzipped: more is refused, not read
TYPES = ["txt", "md", "csv", "docx", "xlsx", "pdf"]

W = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"
X = "{http://schemas.openxmlformats.org/spreadsheetml/2006/main}"


def _rows() -> List[GuideRule]:
    return list(GuideRule.objects.order_by("position", "pk"))


def _opened(row: GuideRule) -> Optional[Dict[str, str]]:
    data = row.data if row.sealed else None
    return data if isinstance(data, dict) else None


def _section(row: GuideRule) -> Dict[str, Any]:
    data = _opened(row)
    text = str((data or {}).get("text") or "")
    return {
        "name": row.name, "title": str((data or {}).get("title") or row.name), "about": str((data or {}).get("about") or ""),
        "on": row.on, "chars": len(text), "problem": "" if data is not None else "locked", "text_file": True,
        "changed": int(row.updated_at.timestamp() * 1000), "always": False,
    }


def page() -> Dict[str, Any]:
    """The guide as the page shows it: every rule's line (never a text: that is opened one at a time)."""
    sections = [_section(r) for r in _rows()]
    given = sum(s["chars"] for s in sections if s["on"] and not s["problem"])
    return {"on": True, "sections": sections, "chars": given, "max_chars": MAX_CHARS, "whole": given <= MAX_CHARS,
            "max_text": MAX_TEXT, "max_rules": MAX_RULES, "types": TYPES, "mode": "full", "given": given}


def given() -> str:
    """The rules switched on, in the page's order, word for word: what the AI answering customers is given with every
    message (instagram/tga.py). Past MAX_CHARS the rules that do not fit are left out whole, never cut in the middle."""
    out: List[str] = []
    size = 0
    for row in _rows():
        text = str((_opened(row) or {}).get("text") or "").strip() if row.on else ""
        if text and size + len(text) <= MAX_CHARS:
            out.append(text)
            size += len(text)
    return "\n\n".join(out)


def _find(name: str, lang: str) -> GuideRule:
    row = GuideRule.objects.filter(name=str(name or "")[:40]).first()
    if row is None:
        raise BrandError(_say(lang, "Bu qoida topilmadi: sahifani yangilang.", "This rule is not here: reload the page."),
                         "guide.missing", 404)
    return row


def section(name: str, lang: str) -> Dict[str, Any]:
    """One rule's title and text, to read and change."""
    row = _find(name, lang)
    data = _opened(row)
    if data is None:
        raise BrandError(_say(lang, "Bu qoida ochilmadi (shifrlash kaliti o'zgargan): uni o'chirib, qayta yozing.",
                              "This rule does not open (the encryption key changed): remove it and write it again."),
                         "guide.locked", 409)
    return {"name": row.name, "title": str(data.get("title") or ""), "text": str(data.get("text") or ""),
            "text_file": True}


def _plain(line: str) -> str:
    """A line without its Markdown marks (heading, list, bold)."""
    line = re.sub(r"^\s*(#{1,6}\s+|[-*•]\s+|\d+[.)]\s+)", "", line)
    return re.sub(r"[*_`]{1,3}", "", line).strip()


def _cut(text: str, n: int) -> str:
    return text if len(text) <= n else text[: n - 1].rstrip() + "…"


def _title_of(text: str) -> str:
    """A rule's title from its own words: its first line."""
    for line in text.splitlines():
        if _plain(line):
            return _cut(_plain(line), 80)
    return ""


def _about_of(text: str, title: str) -> str:
    """The line under the title: the rule's first line that is not a heading and not the title itself."""
    for line in text.splitlines():
        plain = _plain(line)
        if plain and not line.lstrip().startswith("#") and plain.casefold() != title.casefold():
            return _cut(plain, 140)
    return ""


def save(body: Mapping[str, Any], lang: str) -> Dict[str, Any]:
    """A rule written or changed: {name ("" for a new one), title ("" to take it from the text), text}."""
    name = str(body.get("name") or "").strip()[:40]
    text = str(body.get("text") or "").replace("\r\n", "\n").strip()
    title = " ".join(str(body.get("title") or "").split())
    if not text:
        raise BrandError(_say(lang, "Qoida matnini yozing.", "Write the rule's text."), "guide.empty")
    if len(text) > MAX_TEXT:
        raise BrandError(_say(lang, f"Qoida juda uzun: {MAX_TEXT:,} belgigacha bo'lishi mumkin.".replace(",", " "),
                              f"The rule is too long: up to {MAX_TEXT:,} characters."), "guide.long")
    if len(title) > MAX_TITLE:
        raise BrandError(_say(lang, f"Sarlavha {MAX_TITLE} belgigacha bo'lishi mumkin.",
                              f"The title is up to {MAX_TITLE} characters."), "guide.title")
    title = title or _title_of(text)
    with transaction.atomic():
        if name:
            row = _find(name, lang)
        else:
            if GuideRule.objects.count() >= MAX_RULES:
                raise BrandError(_say(lang, f"Qoidalar soni {MAX_RULES} tadan oshmaydi: avval keraksizini o'chiring.",
                                      f"There are {MAX_RULES} rules at most: remove one first."), "guide.full")
            last = GuideRule.objects.aggregate(n=Max("position"))["n"]
            row = GuideRule(name=_new_name(), position=(last or 0) + 1, on=True)
        row.data = {"title": title, "about": _about_of(text, title), "text": text}
        row.save()
    return {**page(), "name": row.name}


def _new_name() -> str:
    while True:
        name = f"r{secrets.token_hex(5)}"
        if not GuideRule.objects.filter(name=name).exists():
            return name


def switch(body: Mapping[str, Any], lang: str) -> Dict[str, Any]:
    row = _find(str(body.get("name") or ""), lang)
    row.on = bool(body.get("on"))
    row.save(update_fields=["on", "updated_at"])
    return page()


def remove(body: Mapping[str, Any], lang: str) -> Dict[str, Any]:
    _find(str(body.get("name") or ""), lang).delete()
    return page()


# ---------------------------------------------------------------------------------------------- a file, only read


def _unreadable(lang: str) -> BrandError:
    return BrandError(_say(lang, "Fayl o'qilmadi: u buzilgan yoki parol bilan himoyalangan bo'lishi mumkin.",
                           "The file could not be read: it may be damaged or protected by a password."), "guide.file")


def _part(z: zipfile.ZipFile, name: str, lang: str) -> Optional[bytes]:
    try:
        info = z.getinfo(name)
    except KeyError:
        return None
    if info.file_size > MAX_UNZIPPED:
        raise _unreadable(lang)
    return z.read(info)


def _docx(data: bytes, lang: str) -> str:
    with zipfile.ZipFile(io.BytesIO(data)) as z:
        xml = _part(z, "word/document.xml", lang)
    if xml is None:
        raise _unreadable(lang)
    lines = []
    for p in ElementTree.fromstring(xml).iter(f"{W}p"):
        bits = []
        for el in p.iter():
            if el.tag == f"{W}t" and el.text:
                bits.append(el.text)
            elif el.tag == f"{W}tab":
                bits.append("\t")
            elif el.tag in (f"{W}br", f"{W}cr"):
                bits.append("\n")
        lines.append("".join(bits))
    return "\n".join(lines)


def _xlsx(data: bytes, lang: str) -> str:
    with zipfile.ZipFile(io.BytesIO(data)) as z:
        shared: List[str] = []
        raw = _part(z, "xl/sharedStrings.xml", lang)
        if raw is not None:
            for si in ElementTree.fromstring(raw).iter(f"{X}si"):
                shared.append("".join(t.text or "" for t in si.iter(f"{X}t")))
        book = _part(z, "xl/workbook.xml", lang)
        names = [s.get("name") or "" for s in ElementTree.fromstring(book).iter(f"{X}sheet")] if book else []
        sheets = sorted((n for n in z.namelist() if re.fullmatch(r"xl/worksheets/sheet\d+\.xml", n)),
                        key=lambda n: int(re.findall(r"\d+", n)[-1]))
        out = []
        for i, sheet in enumerate(sheets):
            raw = _part(z, sheet, lang) or b""
            rows = []
            for row in ElementTree.fromstring(raw).iter(f"{X}row"):
                cells = []
                for c in row.iter(f"{X}c"):
                    kind, v = c.get("t"), c.find(f"{X}v")
                    if kind == "s" and v is not None and (v.text or "").isdigit() and int(v.text) < len(shared):
                        cells.append(shared[int(v.text)])
                    elif kind == "inlineStr":
                        cells.append("".join(t.text or "" for t in c.iter(f"{X}t")))
                    elif v is not None and v.text:
                        cells.append(v.text)
                if any(x.strip() for x in cells):
                    rows.append(" | ".join(x.strip() for x in cells))
            if rows:
                out.append((f"# {names[i]}\n" if i < len(names) and names[i] else "") + "\n".join(rows))
        return "\n\n".join(out)


def _pdf(data: bytes, lang: str) -> str:
    from pypdf import PdfReader
    from pypdf.errors import PyPdfError

    try:
        reader = PdfReader(io.BytesIO(data))
        if reader.is_encrypted:
            raise _unreadable(lang)
        return "\n\n".join((p.extract_text() or "").strip() for p in reader.pages)
    except (PyPdfError, ValueError, KeyError, TypeError) as exc:
        raise _unreadable(lang) from exc


def _decode(data: bytes) -> str:
    for codec in ("utf-8-sig", "cp1251"):
        try:
            return data.decode(codec)
        except UnicodeDecodeError:
            continue
    return data.decode("latin-1")


def extract(data: bytes, filename: str, lang: str) -> Dict[str, Any]:
    """A file's text for the page's box: {title (from the file's name), text, cut (longer than a rule may be)}."""
    filename = str(filename or "").strip()[:200]
    kind = filename.rsplit(".", 1)[-1].lower() if "." in filename else ""
    if kind not in TYPES:
        raise BrandError(_say(lang, f"Bu turdagi fayl o'qilmaydi. Mumkin: {', '.join(TYPES)}.",
                              f"This kind of file is not read. Allowed: {', '.join(TYPES)}."), "guide.type")
    if len(data) > MAX_FILE:
        raise BrandError(_say(lang, f"Fayl {MAX_FILE // 2**20} MB dan katta.",
                              f"The file is larger than {MAX_FILE // 2**20} MB."), "guide.big", 413)
    try:
        if kind == "docx":
            text = _docx(data, lang)
        elif kind == "xlsx":
            text = _xlsx(data, lang)
        elif kind == "pdf":
            text = _pdf(data, lang)
        else:
            text = _decode(data)
    except (zipfile.BadZipFile, ElementTree.ParseError) as exc:
        raise _unreadable(lang) from exc
    text = re.sub(r"[ \t]+\n", "\n", text.replace("\r\n", "\n").replace("\x00", ""))
    text = re.sub(r"\n{3,}", "\n\n", text).strip()
    if not text:
        raise BrandError(_say(lang, "Faylda o'qiladigan matn topilmadi (rasm sifatida skanerlangan bo'lishi mumkin).",
                              "No text was found in the file (it may be a scanned picture)."), "guide.no_text")
    stem = filename.rsplit(".", 1)[0]
    title = _cut(" ".join(re.sub(r"[_\-]+", " ", stem).split()), MAX_TITLE)
    title = title[:1].upper() + title[1:]
    return {"title": title, "text": text[:MAX_TEXT], "cut": len(text) > MAX_TEXT}
