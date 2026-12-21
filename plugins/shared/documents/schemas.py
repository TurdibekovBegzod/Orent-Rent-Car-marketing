"""Schemas the LLM sees for document_create, spreadsheet_create and content_export."""

from .analysis import AGGS, FORMATS

_STYLE = {
    "orientation": {"type": "string", "enum": ["auto", "portrait", "landscape"],
                    "description": "Page orientation (auto: landscape for wide tables)"},
    "accent_color": {"type": "string", "description": "Hex colour for headings, table headers and KPI values, "
                                                      "e.g. the client's brand colour '#E30613'"},
    "font_size": {"type": "number", "description": "Body font size in pt, 8-16 (default 10)"},
}

_DATA = {
    "type": "array",
    "description": "Raw tables. Numbers may be given as numbers or text ('12 400', '4,5%'). Example: "
                   "[{\"name\": \"Reels\", \"columns\": [\"Sana\", \"Format\", \"plays\", \"likes\", \"comments\"], "
                   "\"rows\": [[\"2026-10-06\", \"keys\", 2329, 73, 10], ...]}]",
    "items": {"type": "object", "properties": {
        "name": {"type": "string"}, "columns": {"type": "array", "items": {"type": "string"}},
        "rows": {"type": "array", "items": {"type": "array"}}}},
}
_DERIVED = {
    "type": "array",
    "description": "Computed columns, column names in braces: {\"table\": \"Reels\", \"name\": \"ER %\", "
                   "\"expr\": \"({likes}+{comments})/{plays}*100\", \"format\": \"percent\"}. + - * / and numbers only.",
    "items": {"type": "object", "properties": {
        "table": {"type": "string"}, "name": {"type": "string"}, "expr": {"type": "string"},
        "format": {"type": "string", "enum": FORMATS}}},
}
_KPIS = {
    "type": "array",
    "description": "Headline numbers (cards): {\"label\": \"O'rtacha ko'rish\", \"table\": \"Reels\", \"column\": "
                   "\"plays\", \"agg\": \"avg\"} — or a literal {\"label\", \"value\"}. Computed by the tool.",
    "items": {"type": "object", "properties": {
        "label": {"type": "string"}, "table": {"type": "string"}, "column": {"type": "string"},
        "agg": {"type": "string", "enum": AGGS}, "value": {}, "format": {"type": "string", "enum": FORMATS},
        "note": {"type": "string"}}},
}
_SUMMARIES = {
    "type": "array",
    "description": "Grouped tables: {\"title\": \"Formatlar bo'yicha\", \"table\": \"Reels\", \"group_by\": \"Format\", "
                   "\"metrics\": [{\"column\": \"plays\", \"agg\": \"avg\", \"label\": \"O'rtacha ko'rish\"}, "
                   "{\"agg\": \"count\", \"label\": \"Soni\"}], \"sort_by\": \"O'rtacha ko'rish\", \"top\": 10}. "
                   "Yes/no marks instead of group_by — flags: columns holding ha/yo'q (bor, ●, –, 1, 0): "
                   "{\"title\": \"Belgi bor / yo'q\", \"table\": \"Videolar\", \"flags\": [\"Hazil\", \"1-soniyada yozuv\"], "
                   "\"metrics\": [{\"column\": \"Ko'rish\", \"agg\": \"median\"}]} — one row per mark: the metric "
                   "with it (bor), without it (yo'q), how many rows each, and farq (×). Chart it with "
                   "{\"summary\": n, \"type\": \"hbar\", \"y\": [\"bor\", \"yo'q\"]}.",
    "items": {"type": "object", "properties": {
        "title": {"type": "string"}, "table": {"type": "string"}, "group_by": {"type": "string"},
        "flags": {"type": "array", "items": {"type": "string"}}, "label": {"type": "string"},
        "metrics": {"type": "array", "items": {"type": "object", "properties": {
            "column": {"type": "string"}, "agg": {"type": "string", "enum": AGGS}, "label": {"type": "string"},
            "format": {"type": "string", "enum": FORMATS}}}},
        "sort_by": {"type": "string"}, "desc": {"type": "boolean"}, "top": {"type": "integer"}}},
}
_CHARTS = {
    "type": "array",
    "description": "Charts: from a summary {\"title\", \"type\": \"bar\", \"summary\": 1, \"y\": [\"O'rtacha ko'rish\"]}, "
                   "from a table {\"table\": \"Reels\", \"x\": \"Sana\", \"y\": [\"plays\"], \"type\": \"line\"}, or literal "
                   "{\"labels\": [...], \"series\": [{\"name\", \"values\"}]}. Types: bar, hbar, line, pie, scatter.",
    "items": {"type": "object", "properties": {
        "title": {"type": "string"}, "type": {"type": "string", "enum": ["bar", "hbar", "line", "pie", "scatter"]},
        "summary": {"type": "integer"}, "table": {"type": "string"}, "x": {"type": "string"},
        "y": {"type": "array", "items": {"type": "string"}},
        "labels": {"type": "array", "items": {"type": "string"}},
        "series": {"type": "array", "items": {"type": "object", "properties": {
            "name": {"type": "string"}, "values": {"type": "array", "items": {"type": "number"}}}}}}},
}

_CARDS = {
    "type": "array",
    "description": "Video cards (watched Reels): a dark band per group (account), then cards three to a row — "
                   "the picture (video_watch's first_second_frame), the title as a link, a grey meta line and a few "
                   "short lines with **bold** labels. Place all with [[cards]] or one account with [[cards:<group>]]; "
                   "not placed — at the end. highlight: true paints the client's own group in the accent colour. "
                   "Example: {\"group\": \"rentcar_grand\", \"group_note\": \"32,5 ming obunachi · odatiy video 8,9 ming\", "
                   "\"image\": \"/opt/data/profiles/analitik/workspace/video_watch/…/first_second.jpg\", "
                   "\"title\": \"12.12 · 46,6 ming\", \"link\": \"https://www.instagram.com/reel/…\", "
                   "\"meta\": \"1 847 layk · 37 s\", \"lines\": [\"**1-soniya:** …\", \"**Nima bor:** …\", \"**Olamiz:** …\"]}",
    "items": {"type": "object", "properties": {
        "group": {"type": "string"}, "group_note": {"type": "string"}, "highlight": {"type": "boolean"},
        "image": {"type": "string"}, "title": {"type": "string"}, "link": {"type": "string"},
        "meta": {"type": "string"}, "lines": {"type": "array", "items": {"type": "string"}}}},
}

DOCUMENT_CREATE = {
    "name": "document_create",
    "description": (
        "Create a Word (.docx) or PDF report — for anything the user wants as a document: an analysis, research "
        "summary, brief, plan, report with numbers. Write the text in Markdown (# headings, lists, | tables |, "
        "**bold**). For analysis pass the raw data and let the tool compute: data + derived columns + kpis + "
        "summaries + charts — the tool calculates every number (never compute them yourself), draws the charts "
        "and places them where you write [[kpis]], [[summary:1]], [[chart:1]], [[table:<name>]] in the text "
        "(KPIs not placed go on top, other items at the end). Watched videos: cards + [[cards]]. The result's "
        "'computed' holds the exact numbers — quote those. Saved content plans/scripts: use content_export instead. Returns the file path: send it with "
        "MEDIA:<path>."
    ),
    "parameters": {
        "type": "object",
        "properties": {
            "format": {"type": "string", "enum": ["docx", "pdf"]},
            "title": {"type": "string", "description": "Short, in the client's language, without the company's name (\"30 kunlik kontent reja\", not \"Orient Rent Car 30 kunlik kontent reja 22.12.2026–20.01.2027\") — the file is named after it and Telegram shows about 30 characters of a file name."},
            "subtitle": {"type": "string", "description": "e.g. client · date · source"},
            "content": {"type": "string", "description": "The report text in Markdown, with [[...]] placeholders. A picture: a line of its own ![caption](/opt/data/…/file.png) — a finished design, a photo the client sent (files under /opt/data; kept in its own proportions)"},
            "data": _DATA, "derived": _DERIVED, "kpis": _KPIS, "summaries": _SUMMARIES, "charts": _CHARTS,
            "cards": _CARDS,
            "show_tables": {"type": "boolean", "description": "Also print the raw data tables (first 200 rows)"},
            **_STYLE,
        },
        "required": ["format", "title"],
    },
}

SPREADSHEET_CREATE = {
    "name": "spreadsheet_create",
    "description": (
        "Create an Excel (.xlsx) workbook — statistics, tables, analysis, dashboards. Each data table becomes a "
        "sheet (header, filters, frozen header, colour scale on numbers; derived columns are live Excel formulas). "
        "With kpis / summaries / charts a 'Dashboard' sheet comes first: KPI cards and grouped tables are Excel "
        "formulas over the data sheets (they update when the data changes) and native Excel charts. Pass raw "
        "data — the tool computes. Example for Instagram stats: data = posts with plays/likes/comments, derived "
        "ER %, kpis = total and average plays, summaries = by format (avg plays, avg ER, count), charts = bar of "
        "that summary + line of plays by date. Returns the file path: send it with MEDIA:<path>."
    ),
    "parameters": {
        "type": "object",
        "properties": {
            "title": {"type": "string", "description": "Short, in the client's language, without the company's name (\"30 kunlik kontent reja\", not \"Orient Rent Car 30 kunlik kontent reja 22.12.2026–20.01.2027\") — the file is named after it and Telegram shows about 30 characters of a file name."},
            "subtitle": {"type": "string"},
            "data": _DATA, "derived": _DERIVED, "kpis": _KPIS, "summaries": _SUMMARIES, "charts": _CHARTS,
            "accent_color": _STYLE["accent_color"],
        },
        "required": ["title", "data"],
    },
}

CONTENT_EXPORT = {
    "name": "content_export",
    "description": (
        "Export saved content plans, scripts and notes from the database (find their ids with content_find) to "
        "Word, PDF or Excel in one call: plan header and strategy, the plan table, then every linked script on its "
        "own page; Excel gets a plan sheet, a scripts sheet and a small dashboard (posts by format and status). "
        "Use it when the user says 'send the plan as a doc / PDF / Excel'. The layout follows the client: choose "
        "and order the columns (and rename them), group by week / format / pillar / status / service, sort, keep "
        "only some formats, pick the sections, orientation and brand colour. If the client wants a form this "
        "cannot give, read the data with content_find and build it yourself with document_create or "
        "spreadsheet_create. Save the client's chosen form with content_note_save (kind client_brief) and use it "
        "next time. Returns the file path: send it with MEDIA:<path>."
    ),
    "parameters": {
        "type": "object",
        "properties": {
            "format": {"type": "string", "enum": ["docx", "pdf", "xlsx"]},
            "plan_id": {"type": "integer"},
            "plan_ids": {"type": "array", "items": {"type": "integer"}},
            "script_ids": {"type": "array", "items": {"type": "integer"}},
            "note_ids": {"type": "array", "items": {"type": "integer"}},
            "include_scripts": {"type": "boolean", "description": "Add the plans' scripts (default true)"},
            "title": {"type": "string", "description": "Short, in the client's language, without the company's name (\"30 kunlik kontent reja\", not \"Orient Rent Car 30 kunlik kontent reja 22.12.2026–20.01.2027\") — the file is named after it and Telegram shows about 30 characters of a file name."},
            "columns": {"type": "array", "items": {"type": "string"},
                        "description": "Plan table columns in this order. Fields: date, format, style, pillar, topic, hook, "
                                       "idea, goal, service, cta, status, url, result, notes (or their Uzbek names: "
                                       "Sana, Format, Shablon, Rukn, Mavzu, Hook, G'oya, Maqsad, Xizmat, CTA, Holat, Havola, "
                                       "Natija, Izoh). Rename with 'hook=Birinchi gap'."},
            "group_by": {"type": "string", "enum": ["week", "format", "style", "pillar", "status", "service"],
                         "description": "A separate table per group (Excel: a column and a dashboard summary)"},
            "sort_by": {"type": "string", "description": "Field to sort the items by (default: date)"},
            "desc": {"type": "boolean"},
            "formats": {"type": "array", "items": {"type": "string"}, "description": "Only these formats, e.g. ['reels']"},
            "sections": {"type": "array", "items": {"type": "string", "enum": ["header", "strategy", "plan", "scripts", "notes"]},
                         "description": "Which parts to include, in the document's fixed order (default: all)"},
            "plan_heading": {"type": "string", "description": "Heading above the plan table (default 'Reja')"},
            "dashboard": {"type": "boolean", "description": "Excel: add the Dashboard sheet (default true)"},
            **_STYLE,
        },
        "required": ["format"],
    },
}


DOCUMENT_READ = {
    "name": "document_read",
    "description": (
        "Open a file the user sent (Telegram or dashboard attachment — use the path given in the message) or any "
        "file under /opt/data, and read it: Excel (.xlsx) and CSV as tables per sheet, plus `as_data` ready to pass "
        "to spreadsheet_create / document_create for analysis and dashboards; Word (.docx) as Markdown with its "
        "tables; PDF text page by page; PowerPoint (.pptx) slide by slide with notes. Use it whenever the user "
        "sends a document and asks to look at, analyse, summarise, rewrite or continue it. Books and long manuals "
        "for the knowledge library go to book_ingest instead. Scanned PDFs have no text — the result says so."
    ),
    "parameters": {
        "type": "object",
        "properties": {
            "path": {"type": "string", "description": "File path (or just the file name of a recent attachment)"},
            "sheets": {"type": "array", "items": {"type": "string"}, "description": "Excel: only these sheets"},
            "max_rows": {"type": "integer", "description": "Excel/CSV: rows per sheet (default 300, max 5000)"},
            "pages": {"type": "string", "description": "PDF: pages to read, e.g. '1-5' or '2,4,7-9'"},
            "offset": {"type": "integer", "description": "Long text: continue from this character (next_offset)"},
        },
        "required": ["path"],
    },
}
