"""Typographic clean-up before drawing: Uzbek oʻ gʻ, apostrophes, quotes, dashes, ellipsis, thousands spaces —
then a per-font fallback for characters the font lacks (ʻ → ‘ in Manrope, Rubik, Roboto Slab, Bebas Neue)."""

import re

from .fonts import has_glyph

CYRILLIC = re.compile(r"[А-Яа-яЁёЎўҚқҒғҲҳ]")
# a glyph the font lacks -> the closest one it usually has
FALLBACK = {"ʻ": "‘", "ʼ": "’", " ": " ", "“": '"', "”": '"', "‘": "'", "’": "'", "«": '"', "»": '"',
            "–": "-", "—": "-", "…": "..."}


def normalize(text: str, uz: bool = True) -> str:
    s = str(text or "")
    if uz:
        # oʻ gʻ (U+02BB): an ASCII ' ` or ‘ after o/g and before a letter. A typed ’ stays — use it for a suffix
        # after a word ending in o/g ("blog’da", "Telegram’da" needs nothing: m is not o/g).
        s = re.sub(r"([OoGg])['`‘](?=[^\W\d_])", "\\1ʻ", s)
        s = re.sub(r"(?<=[^\W\d_])'(?=[^\W\d_])", "’", s)          # ma'no -> ma’no, Instagram'da -> Instagram’da
    s = re.sub(r"(?<![\w’])'(?=\d)", "’", s)                       # '90 -> ’90
    if CYRILLIC.search(s):
        s = re.sub(r'"([^"]*)"', "«\\1»", s)
    else:
        s = re.sub(r'"([^"]*)"', "“\\1”", s)
        s = re.sub(r"(?<![\w’])'([^']*)'(?![\w])", "‘\\1’", s)
    s = re.sub(r"(?<![\d-])(\d{1,4})-(\d{1,4})(?![\d-])", "\\1–\\2", s)   # 10-12, 2025-2026 (not phone numbers)
    s = s.replace(" - ", " — ").replace("...", "…")
    s = re.sub(r"(?<=\d) (?=\d{3}(?!\d))", " ", s)                # 1 200 000 kept on one line
    return s


def fit_to_font(text: str, font) -> tuple:
    """(text with missing glyphs replaced, list of 'ʻ→‘' notes)."""
    notes, out = [], []
    for ch in text:
        if ch in FALLBACK and not has_glyph(font, ch):
            alt = FALLBACK[ch]
            if alt in FALLBACK and not all(has_glyph(font, c) for c in alt):
                alt = FALLBACK[alt]
            note = f"{ch}→{alt}"
            if note not in notes:
                notes.append(note)
            out.append(alt)
        else:
            out.append(ch)
    return "".join(out), notes
