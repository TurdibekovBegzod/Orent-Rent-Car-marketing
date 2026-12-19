"""Fonts for the text layer: the Google Fonts families install.sh downloads into /opt/data/fonts (OFL / Apache), a
brand font given by its file path, DejaVu as the last resort. Variable fonts get their weight by name ("ExtraBold")."""

import os
from functools import lru_cache
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont, features

FONT_DIR = Path(os.environ.get("MARKETOLOG_FONTS", "/opt/data/fonts"))
DEJAVU = "/usr/share/fonts/truetype/dejavu/DejaVuSans{}.ttf"
# family -> (file, category); the typography skill pairs a display family with a body family of another category
FAMILIES = {
    "Inter": ("Inter[opsz,wght].ttf", "sans"),
    "Manrope": ("Manrope[wght].ttf", "sans"),
    "Rubik": ("Rubik[wght].ttf", "sans"),
    "Nunito": ("Nunito[wght].ttf", "sans (rounded)"),
    "Oswald": ("Oswald[wght].ttf", "sans (condensed)"),
    "Bebas Neue": ("BebasNeue-Regular.ttf", "sans (condensed caps, Latin only)"),
    "Playfair Display": ("PlayfairDisplay[wght].ttf", "modern serif"),
    "Roboto Slab": ("RobotoSlab[wght].ttf", "slab serif"),
    "EB Garamond": ("EBGaramond[wght].ttf", "oldstyle serif"),
    "Lobster": ("Lobster-Regular.ttf", "script"),
}
WEIGHTS = ["Thin", "ExtraLight", "Light", "Regular", "Medium", "SemiBold", "Bold", "ExtraBold", "Black"]
LAYOUT = ImageFont.Layout.RAQM if features.check("raqm") else ImageFont.Layout.BASIC


def kern_features(tabular: bool = False):
    """OpenType features for draw.text: kerning always, tabular figures for prices and columns (needs libraqm)."""
    if LAYOUT != ImageFont.Layout.RAQM:
        return None
    return ["kern", "tnum"] if tabular else ["kern"]


def _weight_name(weight) -> str:
    if isinstance(weight, (int, float)) or str(weight).isdigit():
        return WEIGHTS[max(0, min(8, round(int(weight) / 100) - 1))]
    w = str(weight or "Regular").replace(" ", "").replace("-", "").lower()
    for name in WEIGHTS:
        if name.lower() == w:
            return name
    raise ValueError(f"Unknown weight '{weight}'. Use one of: {', '.join(WEIGHTS)} (or 100-900)")


def resolve_path(family: str) -> tuple:
    """(font file, family label). A path to a .ttf/.otf (brand font) is used as given."""
    fam = str(family or "Inter").strip()
    if fam.lower().endswith((".ttf", ".otf")):
        if not Path(fam).is_file():
            raise ValueError(f"Font file not found: {fam}")
        return fam, Path(fam).stem
    for name, (file, _) in FAMILIES.items():
        if name.lower() == fam.lower():
            path = FONT_DIR / file
            if path.is_file():
                return str(path), name
            return DEJAVU.format(""), "DejaVu Sans (fallback: fonts not installed — run install.sh)"
    raise ValueError(f"Unknown font '{family}'. Installed: {', '.join(FAMILIES)} — or a brand .ttf path")


@lru_cache(maxsize=128)
def load(family: str, weight="Regular", size: int = 48):
    """FreeTypeFont at the given size and weight. A static file without that weight keeps its own (DejaVu: Bold)."""
    path, label = resolve_path(family)
    name = _weight_name(weight)
    if path.startswith(DEJAVU.format("")[:-4]):
        path = DEJAVU.format("-Bold" if WEIGHTS.index(name) >= 5 else "")
    font = ImageFont.truetype(path, int(size), layout_engine=LAYOUT)
    try:
        names = [n.decode() if isinstance(n, bytes) else n for n in font.get_variation_names()]
    except Exception:
        return font, label, "static"
    if name not in names:      # nearest available weight
        name = min(names, key=lambda n: abs(WEIGHTS.index(n) - WEIGHTS.index(name)) if n in WEIGHTS else 99)
    try:
        font.set_variation_by_name(name)
    except Exception:
        font.set_variation_by_name(name.encode())
    return font, label, name


def _render(font, ch: str) -> bytes:
    im = Image.new("L", (font.size * 2 + 20, font.size * 2 + 20))
    ImageDraw.Draw(im).text((10, 10), ch, font=font, fill=255)
    return im.tobytes()


@lru_cache(maxsize=2048)
def has_glyph(font, ch: str) -> bool:
    """True when the font draws ch itself, not the .notdef box (a present space renders empty)."""
    if ch == " ":
        return True
    rendered = _render(font, ch)
    if rendered == _render(font, "\U0010FFFD"):
        return False
    return any(rendered) or ch.isspace()
