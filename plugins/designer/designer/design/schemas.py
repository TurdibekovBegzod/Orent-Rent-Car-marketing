"""Schemas the LLM sees for design_text_layer, design_check and design_carousel_slice."""

_BOX = {"type": "object", "description": "Panel (plashka) behind this block",
        "properties": {"color": {"type": "string"}, "opacity": {"type": "number", "description": "0.85-0.95"},
                       "padding": {"type": "integer", "description": "px, default 24"},
                       "radius": {"type": "integer", "description": "corner radius px, default 0"}}}

_TEXT = {
    "type": "object",
    "properties": {
        "text": {"type": "string", "description": "Exactly as it should read; \\n forces a line break. o'/g' become "
                                                  "oʻ/gʻ automatically; for an apostrophe after a word ending in o/g "
                                                  "type ’ yourself (blog’da)."},
        "level": {"type": "string", "enum": ["display", "h1", "h2", "h3", "body", "pre"],
                  "description": "Size from the scale (base 44, ratio 1.25: h3/pre 35, h2/body 44, h1 107, "
                                 "display 134; ratio 1.333: 33 / 44 / 104 / 139). Use level, not size, so the "
                                 "sizes stay on one scale."},
        "size": {"type": "integer", "description": "Exact px instead of level (≥ 30)"},
        "font": {"type": "string", "description": "Inter, Manrope, Rubik, Nunito, Oswald, Bebas Neue, Playfair "
                                                  "Display, Roboto Slab, EB Garamond, Lobster — or a brand .ttf path"},
        "weight": {"type": "string", "description": "Thin … Regular, Medium, SemiBold, Bold, ExtraBold, Black "
                                                    "(default by level: h1 ExtraBold, h2 Medium, h3 Bold, body Regular)"},
        "color": {"type": "string", "description": "#RRGGBB or #RRGGBBAA"},
        "pos": {"type": "string", "enum": ["top-left", "top-center", "top-right", "center-left", "center",
                                           "center-right", "bottom-left", "bottom-center", "bottom-right",
                                           "below", "xy"],
                "description": "Anchor. 'below' (default) stacks under the previous block with `gap`; a "
                               "bottom-* block lifts its whole 'below' chain so the chain ends at the bottom "
                               "margin; 'xy' uses x, y (top-left of the block)."},
        "x": {"type": "integer"}, "y": {"type": "integer"},
        "align": {"type": "string", "enum": ["left", "center", "right"]},
        "gap": {"type": "integer", "description": "px above a 'below' block, default 24 (group gap ≥ 2× inner gap)"},
        "max_width": {"type": "integer", "description": "Line width px (default: canvas minus margins)"},
        "max_chars": {"type": "integer", "description": "Max characters per line (body 30-45)"},
        "line_height": {"type": "number", "description": "Multiplier; default by level (h1 1.05, body 1.25/1.4 by line length)"},
        "tracking": {"type": "number", "description": "Letter-spacing px: CAPS +2…+10, body 0, big lower-case display −2…−4"},
        "uppercase": {"type": "boolean"},
        "tabular": {"type": "boolean", "description": "Tabular figures — prices, columns of numbers"},
        "box": _BOX,
        "rotate": {"type": "number", "description": "Degrees — only for one 'break the grid' sticker (a discount, a date)"},
        "margin": {"type": "integer", "description": "Override the canvas margin for this block"},
    },
    "required": ["text"],
}

DESIGN_TEXT_LAYER = {
    "name": "design_text_layer",
    "description": (
        "Put exact text, panels, a gradient and the logo over a background image (from image_generate, the client or "
        "the task) or over a flat colour, at the exact Instagram size — the 'two layers' method of the text-layer "
        "skill: the image model draws no text, this tool draws all of it. Fixes Uzbek apostrophes (oʻ gʻ ’ “ ”), "
        "keeps kerning, uses the installed Google Fonts. With no texts it only fits the image to the canvas. Returns "
        "the PNG path and a measured report (size, lines, contrast per block) with warnings: small text, low "
        "contrast, busy background, overlaps, story UI zones, missing glyphs, too many fonts or words. Fix every "
        "warning, then look at the file (vision_analyze) and run design_check before delivering."
    ),
    "parameters": {
        "type": "object",
        "properties": {
            "image": {"type": "string", "description": "Local path of the background (omit for a flat colour)"},
            "background": {"type": "string", "description": "Canvas colour when there is no image (or fit=contain)"},
            "canvas": {"type": "string", "description": "post (1080x1350, default), square (1080x1080), story "
                                                        "(1080x1920), landscape (1200x628) or 'WIDTHxHEIGHT'"},
            "fit": {"type": "string", "enum": ["cover", "contain"], "description": "cover crops to fill (default)"},
            "focus": {"type": "string", "enum": ["center", "top", "bottom", "left", "right"],
                      "description": "Which part of the image stays when cover crops (default center)"},
            "overlays": {"type": "array", "description": "In order. Gradient: {\"type\": \"gradient\", \"side\": "
                                                        "\"bottom\", \"strength\": 0.5, \"color\": \"#000000\", "
                                                        "\"start\": 0.35}. Panel: {\"type\": \"box\", \"rect\": "
                                                        "[x0, y0, x1, y1], \"color\", \"opacity\", \"radius\"}.",
                         "items": {"type": "object"}},
            "logo": {"type": "object", "description": "{\"file\": path, \"pos\": \"top-left\", \"width\": 160 or "
                                                      "\"height\": 48, \"margin\": 64}"},
            "margin": {"type": "integer", "description": "px on all sides (default 72 / 72 / 96 / 72 — top, right, "
                                                         "bottom, left); story keeps text out of the top 250 / bottom "
                                                         "340 px automatically"},
            "margins": {"type": "object", "description": "Asymmetric margins instead: {\"top\": 72, \"right\": 72, "
                                                         "\"bottom\": 96, \"left\": 72}"},
            "scale": {"type": "object", "description": "{\"base\": 44, \"ratio\": 1.25} (1.333 for loud ads)"},
            "texts": {"type": "array", "items": _TEXT, "description": "In reading order = the hierarchy"},
            "uz_apostrophe": {"type": "boolean", "description": "Uzbek apostrophe fixing, default true"},
            "name": {"type": "string", "description": "File name hint, e.g. 'brand-post-topic-v1'"},
        },
    },
}

DESIGN_CHECK = {
    "name": "design_check",
    "description": (
        "Format tests before delivery (design-review skill): one sheet with the result, a 300 px thumbnail, the "
        "profile-grid centre crop, the image inside a 9:16 story with Instagram's UI zones in red, the reference "
        "beside it (if given) and the logo at 32 px on white, black and the image. Also measures the canvas, the "
        "palette (HEX, share %, HSB) and the number of distinct hues. Then open the sheet with vision_analyze and "
        "score the design."
    ),
    "parameters": {
        "type": "object",
        "properties": {
            "image": {"type": "string", "description": "Local path of the finished design"},
            "reference": {"type": "string", "description": "Local path of the reference post, if there is one"},
            "logo": {"type": "string", "description": "Local path of the logo, to test it at 32 px"},
        },
        "required": ["image"],
    },
}

DESIGN_CAROUSEL_SLICE = {
    "name": "design_carousel_slice",
    "description": (
        "Cut one wide background into 2-10 carousel slides of the canvas size, side by side, so the seams match "
        "pixel for pixel (a line or object can run across slides). Generate the background as one landscape image "
        "with nothing important on the cut lines, slice it, then put each slide's text with design_text_layer."
    ),
    "parameters": {
        "type": "object",
        "properties": {
            "image": {"type": "string", "description": "Local path of the wide background"},
            "slides": {"type": "integer", "description": "2-10"},
            "canvas": {"type": "string", "enum": ["post", "square"], "description": "Default post (1080x1350)"},
            "focus": {"type": "string", "enum": ["center", "top", "bottom"]},
            "name": {"type": "string"},
        },
        "required": ["image", "slides"],
    },
}
