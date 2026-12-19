"""The text layer: an AI background (or a flat colour) fitted to the Instagram canvas, then gradient / panel overlays,
the logo and text blocks drawn with exact type — sizes from a modular scale, kerning, tracking, Uzbek apostrophes,
boxes (plashka) behind text, one rotated sticker. Returns a measured report (sizes, contrast, safe zones) so the
agent checks numbers, not impressions. Also slices one wide background into seamless carousel slides."""

import re
import time
from pathlib import Path

from PIL import Image, ImageColor, ImageDraw, ImageStat

from . import fonts, typo

EXPORTS = Path("/opt/data/exports")
CANVAS = {"post": (1080, 1350), "square": (1080, 1080), "story": (1080, 1920), "landscape": (1200, 628)}
STORY_TEXT_ZONE = (250, 1580)          # 1080x1920: Instagram UI covers the top 250 px and the bottom 340 px
MIN_TEXT_PX = 30                       # ≈ 11 pt on a phone — the smallest readable label
DEFAULT_MARGINS = {"top": 72, "right": 72, "bottom": 96, "left": 72}   # the heavier bottom (composition 5)
DEFAULT_LINE_HEIGHT = {"display": 1.0, "h1": 1.05, "h2": 1.2, "h3": 1.3, "body": None, "pre": 1.3}
DEFAULT_WEIGHT = {"display": "Black", "h1": "ExtraBold", "h2": "Medium", "h3": "Bold", "body": "Regular",
                  "pre": "Regular"}


def out_path(name: str, ext: str = "png") -> Path:
    slug = re.sub(r"[^a-z0-9]+", "-", str(name or "dizayn").lower()).strip("-")[:50] or "dizayn"
    folder = EXPORTS / time.strftime("%Y-%m-%d")
    folder.mkdir(parents=True, exist_ok=True)
    return folder / f"{slug}-{time.strftime('%H%M%S')}.{ext}"


def canvas_size(value) -> tuple:
    if isinstance(value, (list, tuple)) and len(value) == 2:
        return int(value[0]), int(value[1])
    key = str(value or "post").lower().strip()
    if re.fullmatch(r"\d{3,4}x\d{3,4}", key):
        w, h = key.split("x")
        return int(w), int(h)
    if key not in CANVAS:
        raise ValueError(f"canvas: one of {', '.join(CANVAS)} or 'WIDTHxHEIGHT'")
    return CANVAS[key]


def rgba(color, default="#FFFFFF", opacity=None) -> tuple:
    r, g, b, *a = ImageColor.getrgb(str(color or default))
    alpha = a[0] if a else 255
    if opacity is not None:
        alpha = round(255 * max(0.0, min(1.0, float(opacity))))
    return r, g, b, alpha


def open_image(path: str) -> Image.Image:
    p = Path(str(path or "").strip())
    if not p.is_file():
        raise ValueError(f"Image not found: {path} (give the local file path from image_generate or the task)")
    return Image.open(p).convert("RGBA")


def fit(img: Image.Image, size: tuple, mode: str = "cover", focus: str = "center", fill: str = "#000000"):
    """cover: fill the canvas and crop (focus picks which part stays); contain: whole image on a colour field."""
    w, h = size
    if mode == "contain":
        r = min(w / img.width, h / img.height)
        small = img.resize((round(img.width * r), round(img.height * r)), Image.LANCZOS)
        base = Image.new("RGBA", size, rgba(fill))
        base.alpha_composite(small, ((w - small.width) // 2, (h - small.height) // 2))
        return base
    r = max(w / img.width, h / img.height)
    img = img.resize((round(img.width * r), round(img.height * r)), Image.LANCZOS)
    fx = {"left": 0.0, "right": 1.0}.get(focus, 0.5)
    fy = {"top": 0.0, "bottom": 1.0}.get(focus, 0.5)
    x, y = round((img.width - w) * fx), round((img.height - h) * fy)
    return img.crop((x, y, x + w, y + h))


def gradient(size: tuple, side: str, strength: float, color: str, start: float) -> Image.Image:
    """Darkening (or tinting) layer that grows toward one side, from `start` (0-0.9 of the canvas) to the edge."""
    w, h = size
    length = h if side in ("top", "bottom") else w
    start = max(0.0, min(0.9, float(start)))
    values = []
    for i in range(length):
        t = i / max(1, length - 1)
        if side in ("top", "left"):
            t = 1 - t
        values.append(round(255 * max(0.0, min(1.0, float(strength))) * max(0.0, (t - start) / (1 - start))))
    strip = Image.new("L", (1, length) if side in ("top", "bottom") else (length, 1))
    strip.putdata(values)
    alpha = strip.resize(size, Image.NEAREST)
    layer = Image.new("RGBA", size, rgba(color, "#000000"))
    layer.putalpha(alpha)
    return layer


def panel(size: tuple, spec: dict) -> Image.Image:
    layer = Image.new("RGBA", size, (0, 0, 0, 0))
    rect = spec.get("rect")
    if not (isinstance(rect, (list, tuple)) and len(rect) == 4):
        raise ValueError("overlay box needs rect: [x0, y0, x1, y1]")
    ImageDraw.Draw(layer).rounded_rectangle([int(v) for v in rect], radius=int(spec.get("radius", 0)),
                                            fill=rgba(spec.get("color"), "#000000", spec.get("opacity", 0.9)))
    return layer


def margins(value, canvas_key: str, size: tuple) -> dict:
    if isinstance(value, dict):
        m = {k: int(value.get(k, DEFAULT_MARGINS[k])) for k in DEFAULT_MARGINS}
    elif isinstance(value, (list, tuple)) and len(value) == 4:
        m = dict(zip(("top", "right", "bottom", "left"), (int(v) for v in value)))
    elif value is None:
        m = dict(DEFAULT_MARGINS)
    else:
        v = int(value)
        m = {"top": v, "right": v, "bottom": v, "left": v}
    if canvas_key == "story" or size == CANVAS["story"]:
        m["top"] = max(m["top"], STORY_TEXT_ZONE[0])
        m["bottom"] = max(m["bottom"], size[1] - STORY_TEXT_ZONE[1])
    return m


def level_sizes(scale: dict) -> dict:
    """One modular scale (typography 1a): h1 = the first step ≥ 2× base, display = the next one, h2 and body = base,
    h3 and pre = base ÷ ratio (never below the 30 px floor). Base 44 × 1.25 → 35 / 44 / 107 / 134."""
    base = float((scale or {}).get("base", 44))
    ratio = max(1.05, float((scale or {}).get("ratio", 1.25)))
    k = 1
    while base * ratio ** k < 2 * base - 0.5:
        k += 1
    small = max(MIN_TEXT_PX, round(base / ratio))
    return {"pre": small, "h3": small, "body": round(base), "h2": round(base),
            "h1": round(base * ratio ** k), "display": round(base * ratio ** (k + 1))}


def line_width(draw, s: str, font, tracking: float, feats) -> float:
    return draw.textlength(s, font=font, features=feats) + tracking * max(0, len(s) - 1)


def draw_line(draw, x: float, y: float, s: str, font, fill, tracking: float, feats) -> None:
    if not tracking:
        draw.text((x, y), s, font=font, fill=fill, features=feats)
        return
    for i, ch in enumerate(s):       # kerned advance of the prefix + tracking, so kerning survives letter-spacing
        dx = draw.textlength(s[:i], font=font, features=feats) + tracking * i
        draw.text((x + dx, y), ch, font=font, fill=fill, features=feats)


def wrap(draw, text: str, font, max_width: float, tracking: float, feats, max_chars: int = 0) -> list:
    lines = []
    for para in text.split("\n"):
        cur = ""
        for word in para.split():
            trial = (cur + " " + word).strip()
            fits = line_width(draw, trial, font, tracking, feats) <= max_width and (not max_chars or len(trial) <= max_chars)
            if fits or not cur:
                cur = trial
            else:
                lines.append(cur)
                cur = word
        lines.append(cur)
    return lines


def luminance(rgb) -> float:
    def ch(c):
        c = c / 255
        return c / 12.92 if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4
    r, g, b = rgb[:3]
    return 0.2126 * ch(r) + 0.7152 * ch(g) + 0.0722 * ch(b)


def contrast(a, b) -> float:
    la, lb = sorted((luminance(a), luminance(b)), reverse=True)
    return round((la + 0.05) / (lb + 0.05), 2)


class Block:
    """One text block measured before drawing, so 'below' chains and bottom anchoring know the heights."""

    def __init__(self, draw, spec: dict, sizes: dict, size: tuple, m: dict, uz: bool):
        self.spec = spec
        level = str(spec.get("level") or "").lower()
        self.level = level if level in sizes else ""
        self.size = int(spec.get("size") or sizes.get(self.level or "body"))
        weight = spec.get("weight") or DEFAULT_WEIGHT.get(self.level or "body")
        self.font, self.family, self.weight = fonts.load(str(spec.get("font") or "Inter"), weight, self.size)
        text = typo.normalize(spec.get("text", ""), uz=spec.get("uz_apostrophe", uz))
        if spec.get("uppercase"):
            text = text.upper()
        self.text, self.fallbacks = typo.fit_to_font(text, self.font)
        self.tracking = float(spec.get("tracking", 0))
        self.feats = fonts.kern_features(bool(spec.get("tabular")))
        self.m = dict(m)
        if spec.get("margin") is not None:
            self.m.update({k: max(m[k], int(spec["margin"])) if size == CANVAS["story"] and k in ("top", "bottom")
                           else int(spec["margin"]) for k in m})
        self.max_width = float(spec.get("max_width") or size[0] - self.m["left"] - self.m["right"])
        self.lines = wrap(draw, self.text, self.font, self.max_width, self.tracking, self.feats,
                          int(spec.get("max_chars") or 0))
        self.lonely = []                     # a word left alone by wrapping (a deliberate \n line is fine)
        for para in self.text.split("\n"):
            wrapped = wrap(draw, para, self.font, self.max_width, self.tracking, self.feats, int(spec.get("max_chars") or 0))
            if len(wrapped) > 1:
                self.lonely += [ln for ln in wrapped if len(ln.split()) == 1]
        longest = max((len(ln) for ln in self.lines), default=0)
        lh = spec.get("line_height") or DEFAULT_LINE_HEIGHT.get(self.level or "body")
        if lh is None:                                        # body: leading follows line length
            lh = 1.25 if longest <= 30 else 1.4
            if uz and re.search("[ʻ‘’]", self.text) and len(self.lines) > 1:
                lh += 0.05
        self.lh = round(self.size * float(lh))
        ascent, descent = self.font.getmetrics()
        self.ascent, self.descent = ascent, descent
        self.height = self.lh * (len(self.lines) - 1) + ascent + descent
        self.widths = [line_width(draw, ln, self.font, self.tracking, self.feats) for ln in self.lines]
        self.width = max(self.widths, default=0)
        self.pos = str(spec.get("pos") or "below").lower()
        self.gap = int(spec.get("gap", 24))
        self.x = self.y = 0


def place(blocks: list, size: tuple) -> None:
    """Vertical positions: top / center / bottom anchors, 'below' chains under the previous block, 'xy' is free."""
    W, H = size
    y = None
    for i, b in enumerate(blocks):
        chain = [b] + [n for n in _chain_after(blocks, i)]
        total = sum(n.height for n in chain) + sum(n.gap for n in chain[1:])
        if b.pos == "xy":
            b.x, b.y = float(b.spec.get("x", b.m["left"])), float(b.spec.get("y", b.m["top"]))
            y = b.y + b.height
            continue
        if b.pos == "below" and y is not None:
            y += b.gap
        elif b.pos.startswith("bottom"):
            y = H - b.m["bottom"] - total
        elif b.pos.startswith("center"):
            y = (H - total) / 2
        else:                                   # top-*, or the first block with no anchor
            y = b.m["top"]
        b.y = y
        y += b.height
        horiz = b.spec.get("align") or ("right" if b.pos.endswith("right") else
                                        "center" if b.pos in ("center", "top-center", "bottom-center") else
                                        "left" if b.pos != "below" else _inherit_align(blocks, i))
        b.spec["align"] = horiz
        b.x = b.m["left"] if horiz == "left" else (W - b.m["right"] - b.width if horiz == "right" else (W - b.width) / 2)


def _chain_after(blocks: list, i: int):
    for n in blocks[i + 1:]:
        if n.pos != "below":
            break
        yield n


def _inherit_align(blocks: list, i: int) -> str:
    for prev in reversed(blocks[:i]):
        if prev.pos != "xy":
            return prev.spec.get("align") or "left"
    return "left"


def render_block(size: tuple, b: Block, base: Image.Image) -> tuple:
    """Draw one block (with its box) on its own layer; returns (layer, bbox, contrast, busy)."""
    layer = Image.new("RGBA", size, (0, 0, 0, 0))
    d = ImageDraw.Draw(layer)
    align = b.spec.get("align", "left")
    xs = []
    for ln, w in zip(b.lines, b.widths):
        xs.append(b.x if align == "left" else (b.x + b.width - w if align == "right" else b.x + (b.width - w) / 2))
    bbox = [min(xs, default=b.x), b.y, max((x + w for x, w in zip(xs, b.widths)), default=b.x), b.y + b.height]
    box = b.spec.get("box")
    if isinstance(box, dict):
        pad = int(box.get("padding", 24))
        bbox = [bbox[0] - pad, bbox[1] - pad, bbox[2] + pad, bbox[3] + pad]
        d.rounded_rectangle([round(v) for v in bbox], radius=int(box.get("radius", 0)),
                            fill=rgba(box.get("color"), "#000000", box.get("opacity", 0.9)))
    behind = base.copy()
    behind.alpha_composite(layer)
    region = behind.crop(tuple(max(0, round(v)) for v in (bbox[0], bbox[1], min(size[0], bbox[2]), min(size[1], bbox[3]))))
    fill = rgba(b.spec.get("color"), "#FFFFFF")
    ratio, busy = None, False
    if region.width > 0 and region.height > 0:
        stat = ImageStat.Stat(region.convert("RGB"))
        ratio = contrast(fill, [round(v) for v in stat.mean])
        busy = ImageStat.Stat(region.convert("L")).stddev[0] > 45
    for ln, x, i in zip(b.lines, xs, range(len(b.lines))):
        draw_line(d, x, b.y + i * b.lh, ln, b.font, fill, b.tracking, b.feats)
    angle = float(b.spec.get("rotate") or 0)
    if angle:
        x0, y0, x1, y1 = (max(0, round(v)) for v in (bbox[0] - 4, bbox[1] - 4, bbox[2] + 4, bbox[3] + 4))
        piece = layer.crop((x0, y0, x1, y1)).rotate(angle, resample=Image.BICUBIC, expand=True)
        layer = Image.new("RGBA", size, (0, 0, 0, 0))
        cx, cy = (x0 + x1) / 2, (y0 + y1) / 2
        layer.alpha_composite(piece, (round(cx - piece.width / 2), round(cy - piece.height / 2)))
    return layer, [round(v) for v in bbox], ratio, busy


def text_layer(args: dict) -> dict:
    canvas_key = args.get("canvas") if isinstance(args.get("canvas"), str) else ""
    size = canvas_size(args.get("canvas"))
    W, H = size
    if args.get("image"):
        img = fit(open_image(args["image"]), size, args.get("fit", "cover"), str(args.get("focus") or "center"),
                  args.get("background") or "#000000")
    else:
        img = Image.new("RGBA", size, rgba(args.get("background"), "#FFFFFF"))
    for ov in args.get("overlays") or ([args["overlay"]] if args.get("overlay") else []):
        if ov.get("type") == "gradient":
            img.alpha_composite(gradient(size, ov.get("side", "bottom"), ov.get("strength", 0.5),
                                         ov.get("color", "#000000"), ov.get("start", 0.35)))
        elif ov.get("type") == "box":
            img.alpha_composite(panel(size, ov))
    logo = args.get("logo")
    logo_box = None
    if logo:
        lg = open_image(logo.get("file"))
        if logo.get("height"):
            lh = int(logo["height"])
            lg = lg.resize((round(lg.width * lh / lg.height), lh), Image.LANCZOS)
        else:
            lw = int(logo.get("width", 160))
            lg = lg.resize((lw, round(lg.height * lw / lg.width)), Image.LANCZOS)
        m = int(logo.get("margin", 64))
        top = max(m, STORY_TEXT_ZONE[0]) if size == CANVAS["story"] else m
        bottom = H - lg.height - (max(m, H - STORY_TEXT_ZONE[1]) if size == CANVAS["story"] else m)
        pos = {"top-left": (m, top), "top-right": (W - lg.width - m, top), "top-center": ((W - lg.width) // 2, top),
               "bottom-left": (m, bottom), "bottom-right": (W - lg.width - m, bottom),
               "bottom-center": ((W - lg.width) // 2, bottom)}.get(str(logo.get("pos", "top-left")))
        if pos is None:
            raise ValueError("logo.pos: top-left, top-center, top-right, bottom-left, bottom-center, bottom-right")
        img.alpha_composite(lg, (int(pos[0]), int(pos[1])))
        logo_box = [int(pos[0]), int(pos[1]), int(pos[0]) + lg.width, int(pos[1]) + lg.height]

    m = margins(args.get("margins") or args.get("margin"), canvas_key, size)
    sizes = level_sizes(args.get("scale"))
    uz = bool(args.get("uz_apostrophe", True))
    measure = ImageDraw.Draw(Image.new("RGBA", (8, 8)))
    blocks = [Block(measure, dict(t), sizes, size, m, uz) for t in (args.get("texts") or []) if str(t.get("text", "")).strip()]
    place(blocks, size)

    report, warnings = [], []
    for b in blocks:
        layer, bbox, ratio, busy = render_block(size, b, img)
        img.alpha_composite(layer)
        label = b.text[:40] + ("…" if len(b.text) > 40 else "")
        report.append({"text": label, "level": b.level or None, "size_px": b.size, "font": f"{b.family} {b.weight}",
                       "lines": len(b.lines), "longest_line_chars": max((len(x) for x in b.lines), default=0),
                       "line_height_px": b.lh, "bbox": bbox, "contrast": ratio})
        if b.size < MIN_TEXT_PX:
            warnings.append(f"'{label}': {b.size} px — below the {MIN_TEXT_PX} px phone floor")
        if ratio is not None and ratio < (3.0 if b.size >= 48 else 4.5):
            warnings.append(f"'{label}': contrast {ratio}:1 — need ≥ {'3' if b.size >= 48 else '4.5'}:1 "
                            "(add a gradient/box or change the colour)")
        if busy and not b.spec.get("box"):
            warnings.append(f"'{label}': busy background behind the text — a box (plashka) or gradient reads better")
        if bbox[0] < 0 or bbox[1] < 0 or bbox[2] > W or bbox[3] > H:
            warnings.append(f"'{label}': goes outside the canvas — cut off")
        if size == CANVAS["story"] and (bbox[1] < STORY_TEXT_ZONE[0] or bbox[3] > STORY_TEXT_ZONE[1]):
            warnings.append(f"'{label}': inside the Instagram story UI zone (keep text within y {STORY_TEXT_ZONE[0]}-{STORY_TEXT_ZONE[1]})")
        if b.lonely:
            warnings.append(f"'{label}': the word(s) {', '.join(repr(w) for w in b.lonely)} sit alone on a line — "
                            "change max_width or the \\n break so lines are balanced")
        if b.fallbacks:
            warnings.append(f"'{label}': {b.family} lacks {', '.join(b.fallbacks)} — replaced automatically (fine "
                            "for the brand font); Inter, Nunito, Oswald, Playfair Display, EB Garamond have ʻ")
    boxes = [(r["text"], r["bbox"]) for r in report] + ([("logo", logo_box)] if logo_box else [])
    for i, (na, a) in enumerate(boxes):
        for nb, bb in boxes[i + 1:]:
            if a[0] < bb[2] and bb[0] < a[2] and a[1] < bb[3] and bb[1] < a[3]:
                warnings.append(f"'{na}' and '{nb}' overlap")
    families = {r["font"].rsplit(" ", 1)[0] for r in report}
    if len(families) > 2:
        warnings.append(f"{len(families)} font families ({', '.join(sorted(families))}) — use at most 2")
    words = sum(len(b.text.split()) for b in blocks)
    if words > 40:
        warnings.append(f"{words} words on one image — over 40, make it a carousel")

    path = out_path(args.get("name") or (blocks[0].text if blocks else "dizayn"))
    img.convert("RGB").save(path, optimize=True)
    return {"file": str(path), "canvas": [W, H], "blocks": report, "words": words, "warnings": warnings}


def carousel_slice(args: dict) -> dict:
    """One wide background → N slides of the canvas size, cut side by side so the seams match pixel for pixel."""
    n = int(args.get("slides") or 2)
    if not 2 <= n <= 10:
        raise ValueError("slides: 2-10")
    w, h = canvas_size(args.get("canvas") or "post")
    wide = fit(open_image(args.get("image")), (w * n, h), "cover", str(args.get("focus") or "center"))
    stem = out_path(args.get("name") or "karusel-fon")
    files = []
    for i in range(n):
        p = stem.with_name(f"{stem.stem}-{i + 1}.png")
        wide.crop((i * w, 0, (i + 1) * w, h)).convert("RGB").save(p, optimize=True)
        files.append(str(p))
    return {"files": files, "canvas": [w, h], "source_used": [w * n, h]}
