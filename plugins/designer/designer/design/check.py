"""design_check — the format tests from the design-review skill on one sheet the agent then looks at with vision:
300 px thumbnail (feed scroll), 1:1 profile-grid crop, the image inside a 9:16 story with Instagram's UI zones,
the reference next to the result, the logo at 32 px on white / black / the image. Plus measured numbers: exact
canvas, the palette with shares and HSB, the count of distinct hues."""

import colorsys
from pathlib import Path

from PIL import Image, ImageDraw, ImageFilter, ImageFont

from .layer import CANVAS, STORY_TEXT_ZONE, contrast, open_image, out_path

LABEL = "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"
GAP, PAD = 24, 40


def palette(img: Image.Image, colors: int = 8) -> list:
    small = img.convert("RGB")
    small.thumbnail((240, 240))
    q = small.quantize(colors=colors, method=Image.Quantize.MEDIANCUT)
    pal = q.getpalette()
    total = small.width * small.height
    out = []
    for count, idx in sorted(q.getcolors(), reverse=True):
        r, g, b = pal[idx * 3: idx * 3 + 3]
        h, s, v = colorsys.rgb_to_hsv(r / 255, g / 255, b / 255)
        out.append({"hex": f"#{r:02X}{g:02X}{b:02X}", "share_pct": round(100 * count / total, 1),
                    "hsb": [round(h * 360), round(s * 100), round(v * 100)]})
    return out


def hue_count(pal: list) -> int:
    """Distinct chromatic hues (S ≥ 25, B ≥ 20, ≥ 3% of the image), hues within 25° counted once."""
    hues = sorted(c["hsb"][0] for c in pal if c["hsb"][1] >= 25 and c["hsb"][2] >= 20 and c["share_pct"] >= 3)
    groups = []
    for h in hues:
        if not any(min(abs(h - g), 360 - abs(h - g)) <= 25 for g in groups):
            groups.append(h)
    return len(groups)


def _label(draw, xy, text, size=22):
    draw.text(xy, text, font=ImageFont.truetype(LABEL, size), fill=(30, 30, 30))


def _scaled(img: Image.Image, width: int) -> Image.Image:
    return img.resize((width, round(img.height * width / img.width)), Image.LANCZOS)


def _story(img: Image.Image) -> Image.Image:
    """The image as Instagram shows it in a story (9:16): a post sits on its own blurred copy; UI zones in red."""
    W, H = CANVAS["story"]
    if abs(img.width / img.height - W / H) < 0.01:
        frame = img.resize((W, H), Image.LANCZOS)
    else:
        frame = img.resize((W, round(img.height * W / img.width)), Image.LANCZOS) if img.width / img.height > W / H \
            else img.resize((round(img.width * H / img.height), H), Image.LANCZOS)
        bg = img.resize((W, H), Image.LANCZOS).filter(ImageFilter.GaussianBlur(40))
        bg.alpha_composite(frame, ((W - frame.width) // 2, (H - frame.height) // 2))
        frame = bg
    zones = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(zones)
    d.rectangle([0, 0, W, STORY_TEXT_ZONE[0]], fill=(255, 0, 0, 90))
    d.rectangle([0, STORY_TEXT_ZONE[1], W, H], fill=(255, 0, 0, 90))
    d.rectangle([round(W * 0.85), round(H * 0.45), W, STORY_TEXT_ZONE[1]], fill=(255, 0, 0, 50))   # reply/like icons
    frame.alpha_composite(zones)
    return frame


def _grid_crop(img: Image.Image) -> Image.Image:
    """Profile grid: Instagram shows the centre of a 4:5 post (3:4 crop in the new grid, 1:1 in the old one)."""
    side = min(img.width, img.height)
    sq = img.crop(((img.width - side) // 2, (img.height - side) // 2, (img.width + side) // 2, (img.height + side) // 2))
    return sq


def _logo_strip(logo: Image.Image, img: Image.Image) -> tuple:
    lg = logo.resize((round(logo.width * 32 / logo.height), 32), Image.LANCZOS)
    cell = (lg.width + 48, 80)
    cx, cy = img.width // 2, img.height // 2          # the middle of the picture, away from the placed logo
    corner = img.crop((cx - cell[0] * 2, cy - cell[1] * 2, cx + cell[0] * 2, cy + cell[1] * 2)).resize(cell, Image.LANCZOS)
    bgs = [Image.new("RGBA", cell, (255, 255, 255, 255)), Image.new("RGBA", cell, (0, 0, 0, 255)), corner]
    strip = Image.new("RGBA", (cell[0] * 3 + GAP * 2, cell[1]), (0, 0, 0, 0))
    opaque = [p for p in lg.getdata() if p[3] > 200]
    ink = tuple(round(sum(p[i] for p in opaque) / len(opaque)) for i in range(3)) if opaque else (0, 0, 0)
    ratios = []
    for i, bg in enumerate(bgs):
        tile = bg.copy()
        tile.alpha_composite(lg, (24, (cell[1] - 32) // 2))
        strip.alpha_composite(tile, (i * (cell[0] + GAP), 0))
        mean = tile.convert("RGB").resize((1, 1), Image.BOX).getpixel((0, 0))
        ratios.append(contrast(ink, bg.convert("RGB").resize((1, 1), Image.BOX).getpixel((0, 0))) if i < 2
                      else contrast(ink, mean))
    return strip, ratios


def design_check(args: dict) -> dict:
    img = open_image(args.get("image"))
    W, H = img.size
    panels = [("300 px (feed scroll)", _scaled(img, 300))]
    if H > W:
        panels.append(("Grid crop (centre)", _scaled(_grid_crop(img), 300)))
    panels.append(("Story 9:16 — red = UI", _scaled(_story(img), 300)))
    ref = args.get("reference")
    if ref:
        panels.insert(0, ("Reference", _scaled(open_image(ref), 300)))
    big = ("Result", _scaled(img, 480))
    height = max(p.height for _, p in panels + [big])
    logo_strip, logo_ratios = (None, None)
    if args.get("logo"):
        logo_strip, logo_ratios = _logo_strip(open_image(args["logo"]), img)
    sheet_w = PAD * 2 + big[1].width + sum(p.width + GAP for _, p in panels)
    if logo_strip:
        sheet_w = max(sheet_w, PAD * 2 + logo_strip.width)
    sheet_h = PAD * 2 + 40 + height + ((logo_strip.height + 80) if logo_strip else 0)
    sheet = Image.new("RGBA", (sheet_w, sheet_h), (242, 242, 242, 255))
    d = ImageDraw.Draw(sheet)
    x = PAD
    for title, p in [big] + panels:
        _label(d, (x, PAD), title)
        sheet.alpha_composite(p, (x, PAD + 40))
        x += p.width + GAP
    if logo_strip:
        y = PAD + 40 + height + 20
        _label(d, (PAD, y), "Logo 32 px: white · black · the image")
        sheet.alpha_composite(logo_strip, (PAD, y + 36))

    pal = palette(img)
    hues = hue_count(pal)
    warnings = []
    exact = [k for k, v in CANVAS.items() if v == (W, H)]
    if not exact:
        warnings.append(f"canvas {W}x{H} is not an Instagram size (post 1080x1350, square 1080x1080, story 1080x1920)")
    if hues > 3:
        warnings.append(f"{hues} distinct hues — over 3 reads as noise on a phone (color skill)")
    if logo_ratios and min(logo_ratios) < 3:
        warnings.append(f"logo contrast {logo_ratios} — below 3:1 on some background: keep a light and a dark version")
    path = out_path(Path(str(args.get("image"))).stem + "-check")
    sheet.convert("RGB").save(path, optimize=True)
    return {"sheet": str(path), "image_size": [W, H], "canvas": exact[0] if exact else None, "palette": pal,
            "distinct_hues": hues, "logo_contrast": logo_ratios, "warnings": warnings}
