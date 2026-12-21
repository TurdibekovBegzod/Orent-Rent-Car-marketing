"""Handlers: document_create (Word/PDF report), spreadsheet_create (Excel with dashboard), content_export
(saved content plans / scripts / notes -> Word, PDF or Excel)."""

import json
import logging
import time

from ..common.client import default_client
from . import analysis, excel, reader, render

logger = logging.getLogger(__name__)

DELIVER = ("REQUIRED to deliver the file: end your reply with this exact line, on its own line, not in a code block "
           "or quote: MEDIA:{path}  — without it the user gets no file (Telegram sends it as a document). In the web "
           "dashboard it can also be downloaded from Files → exports. If the user asks for another look (columns, "
           "grouping, colours, sections), make it again with those options and save their preference "
           "(content_note_save, kind client_brief).")


def _embeds(spec: dict, path_stem) -> tuple:
    """Compute the analysis once: (tables, kpis, summaries, embeds for Word/PDF)."""
    tabs = analysis.tables(spec)
    kpis = analysis.kpis(spec, tabs)
    sums = analysis.summaries(spec, tabs)
    embeds = {}
    if kpis:
        embeds["kpis"] = {"kind": "kpis", "items": [
            {"label": k["label"], "text": analysis.fmt(k["value"], k.get("format")), "note": k.get("note")}
            for k in kpis]}
    for n, s in enumerate(sums, 1):
        rows = [s["columns"]] + [[analysis.fmt(v, f) if isinstance(v, (int, float)) else v
                                  for v, f in zip(r, s["formats"])] for r in s["rows"]]
        embeds[f"summary:{n}"] = {"kind": "table", "title": s["title"], "rows": rows}
    for n, c in enumerate(spec.get("charts") or [], 1):
        png = path_stem.parent / f"{path_stem.stem}-chart{n}.png"
        analysis.chart_png(c, tabs, sums, png)
        embeds[f"chart:{n}"] = {"kind": "image", "path": png}
    embeds.update(_cards(spec))
    for name, t in tabs.items():
        if spec.get("show_tables") or f"[[table:{name}]]" in (spec.get("content") or ""):
            rows = [t["columns"]] + [[analysis.fmt(v) if isinstance(v, (int, float)) else v for v in r]
                                     for r in t["rows"][:200]]
            embeds[f"table:{name}"] = {"kind": "table", "title": name, "rows": rows}
    return tabs, kpis, sums, embeds


MAX_CARDS = 90


def _cards(spec: dict) -> dict:
    """Video cards grouped by account, in the order given: [[cards]] places them all, [[cards:<group>]] one group;
    cards not placed go at the end. A picture outside /opt/data or missing is left out (the card stays)."""
    groups = {}
    for c in [c for c in spec.get("cards") or [] if isinstance(c, dict)][:MAX_CARDS]:
        name = str(c.get("group") or "").strip()
        g = groups.setdefault(name, {"name": name, "note": "", "highlight": False, "cards": []})
        g["note"] = g["note"] or str(c.get("group_note") or "").strip()
        g["highlight"] = g["highlight"] or bool(c.get("highlight"))
        lines = c.get("lines") or []
        g["cards"].append({"image": render.image_path(c.get("image")) if c.get("image") else None,
                           "title": str(c.get("title") or "").strip(), "link": str(c.get("link") or "").strip(),
                           "meta": str(c.get("meta") or "").strip(),
                           "lines": [str(x) for x in (lines if isinstance(lines, list) else [lines]) if x]})
    if not groups:
        return {}
    content = spec.get("content") or ""
    if "[[cards]]" in content or not any(f"[[cards:{name}]]" in content for name in groups):
        return {"cards": {"kind": "cards", "groups": list(groups.values())}}
    return {f"cards:{name}": {"kind": "cards", "groups": [g]} for name, g in groups.items()}


def _result(path, extra: dict = None) -> str:
    out = {"success": True, "file": str(path), "size_kb": round(path.stat().st_size / 1024, 1),
           "next_step": DELIVER.format(path=path)}
    out.update(extra or {})
    return json.dumps(out, ensure_ascii=False)


def _fail(exc) -> str:
    return json.dumps({"success": False, "error": str(exc)}, ensure_ascii=False)


def document_create(args: dict, **kwargs) -> str:
    fmt = str(args.get("format") or "docx").lower()
    if fmt not in ("docx", "pdf"):
        return _fail("format: docx or pdf")
    title = str(args.get("title") or "Hujjat")
    embeds = {}
    try:
        path = render.out_path(title, fmt)
        _, kpis, sums, embeds = _embeds(args, path)
        writer = render.to_docx if fmt == "docx" else render.to_pdf
        writer(title, args.get("content") or "", path, args.get("subtitle"), embeds, _style(args))
        return _result(path, {"computed": _computed(kpis, sums)} if (kpis or sums) else None)
    except ValueError as exc:
        return _fail(exc)
    except Exception as exc:
        logger.warning("document_create failed: %r", exc, exc_info=True)
        return _fail(f"Could not create the document: {type(exc).__name__}: {exc}")
    finally:
        for e in embeds.values():               # chart pictures are inside the file now (or it failed)
            if e["kind"] == "image":
                e["path"].unlink(missing_ok=True)


def spreadsheet_create(args: dict, **kwargs) -> str:
    title = str(args.get("title") or "Jadval")
    try:
        if not args.get("data"):
            return _fail("data is required: [{name, columns, rows}]")
        path = render.out_path(title, "xlsx")
        tabs = analysis.tables(args)
        kpis = analysis.kpis(args, tabs)
        sums = analysis.summaries(args, tabs)
        excel.build(title, args, tabs, kpis, sums, path, args.get("subtitle"), _style(args))
        return _result(path, {"sheets": (["Dashboard"] if (kpis or sums or args.get("charts")) else []) + list(tabs),
                              "computed": _computed(kpis, sums)} if (kpis or sums) else
                       {"sheets": list(tabs)})
    except ValueError as exc:
        return _fail(exc)
    except Exception as exc:
        logger.warning("spreadsheet_create failed: %s", exc)
        return _fail(f"Could not create the Excel file: {exc}")


def _style(args: dict) -> dict:
    return {k: args.get(k) for k in ("accent_color", "font_size", "orientation") if args.get(k)}


def _computed(kpis: list, sums: list) -> dict:
    """The numbers the file shows, so the agent quotes them exactly in its reply."""
    return {"kpis": {k["label"]: analysis.fmt(k["value"], k.get("format")) for k in kpis},
            "summaries": [{"title": s["title"], "columns": s["columns"],
                           "rows": [[analysis.fmt(v, f) if isinstance(v, (int, float)) else v
                                     for v, f in zip(r, s["formats"])] for r in s["rows"][:15]]} for s in sums]}


# --- content plans ------------------------------------------------------------

ITEM_COLUMNS = [("date", "Sana"), ("format", "Format"), ("style", "Shablon"), ("pillar", "Rukn"), ("topic", "Mavzu"), ("hook", "Hook"),
                ("idea", "G'oya"), ("goal", "Maqsad"), ("service", "Xizmat"), ("cta", "CTA"), ("status", "Holat"),
                ("url", "Havola"), ("result", "Natija"), ("notes", "Izoh")]
FIELD_NAMES = {k: h for k, h in ITEM_COLUMNS}
DEFAULT_DOC_COLUMNS = ["date", "format", "style", "pillar", "topic", "hook", "idea", "goal", "service", "cta"]
SECTIONS = ["header", "strategy", "plan", "scripts", "notes"]
STATUS_UZ = {"idea": "g'oya", "scripted": "ssenariy bor", "approved": "tasdiqlangan", "published": "chiqarilgan",
             "dropped": "bekor"}


def _columns(args: dict, default: list) -> list:
    """Client-chosen columns in the client's order: field keys or their Uzbek names; 'Nomi=Yangi nom' renames."""
    out = []
    for raw in args.get("columns") or default:
        key, _, label = str(raw).partition("=")
        key = key.strip()
        field = key if key in FIELD_NAMES else next((k for k, h in ITEM_COLUMNS if h.lower() == key.lower()), None)
        if field:
            out.append((field, label.strip() or FIELD_NAMES[field]))
    return out or [(k, FIELD_NAMES[k]) for k in default]


def _cell(item: dict, field: str):
    v = item.get(field)
    if field == "format":
        return FORMAT_UZ.get(v, v)
    if field == "status":
        return STATUS_UZ.get(v, v)
    return v


def _group_key(item: dict, how: str) -> str:
    if how == "week":
        import datetime
        try:
            d = datetime.date.fromisoformat(str(item.get("date"))[:10])
        except ValueError:
            return "Sanasiz"
        start = d - datetime.timedelta(days=d.weekday())
        return f"{start:%d.%m} — {start + datetime.timedelta(days=6):%d.%m.%Y}"
    return str(_cell(item, how) or "—")


def _items(plan: dict, args: dict) -> list:
    items = list(plan["items"])
    if args.get("formats"):
        items = [i for i in items if i.get("format") in args["formats"]]
    sort_by = args.get("sort_by")
    if sort_by in FIELD_NAMES:
        items.sort(key=lambda i: str(i.get(sort_by) or ""), reverse=bool(args.get("desc")))
    return items
FORMAT_UZ = {"reels": "Reels", "carousel": "Karusel", "poster": "Poster", "story": "Story", "post": "Post",
             "youtube": "YouTube", "other": "Boshqa"}


def content_export(args: dict, **kwargs) -> str:
    from ..content import store

    fmt = str(args.get("format") or "docx").lower()
    if fmt not in ("docx", "pdf", "xlsx"):
        return _fail("format: docx, pdf or xlsx")
    try:
        plans = [store.find({"plan_id": int(p)})["plan"] for p in (args.get("plan_ids") or
                                                                    ([args["plan_id"]] if args.get("plan_id") else []))]
        script_ids = list(args.get("script_ids") or [])
        if args.get("include_scripts", True):
            for p in plans:
                script_ids += [i["script"]["id"] for i in p["items"] if i.get("script")]
        scripts = [store.find({"script_id": int(s)})["script"] for s in dict.fromkeys(script_ids)]
        notes = [store.find({"note_id": int(n)})["note"] for n in args.get("note_ids") or []]
        if not (plans or scripts or notes):
            return _fail("plan_id, script_ids or note_ids is required (find them with content_find)")
        title = args.get("title") or (plans[0]["title"] if len(plans) == 1 else
                                      scripts[0]["title"] if scripts and not plans else "Content plan")
        if fmt == "xlsx":
            return _export_xlsx(title, plans, scripts if "scripts" in (args.get("sections") or SECTIONS) else [],
                                notes, args)
        sections = [x for x in (args.get("sections") or SECTIONS) if x in SECTIONS]
        cols = _columns(args, DEFAULT_DOC_COLUMNS)
        group = args.get("group_by") if args.get("group_by") in ("week", "format", "style", "pillar", "status", "service") else None
        md = []
        for p in plans:
            if len(plans) > 1:
                md.append(f"# {p['title']}")
            items = _items(p, args)
            meta = [f"- **Davr:** {p.get('period_start', '?')} — {p.get('period_end', '?')}" if p.get("period_start") else "",
                    f"- **Maqsad:** {p['goal']}" if p.get("goal") else "",
                    f"- **Auditoriya:** {p['audience']}" if p.get("audience") else "",
                    f"- **Holat:** {p.get('status', 'draft')} · versiya {p.get('version', 1)}"]
            if "header" in sections:
                md += [m for m in meta if m] + [""]
            if p.get("notes") and "strategy" in sections:
                md += ["## Strategiya", p["notes"], ""]
            if "plan" in sections:
                shown = [c for c in cols if args.get("columns") or any(i.get(c[0]) for i in items)]
                groups = {}
                for i in items:
                    groups.setdefault(_group_key(i, group) if group else "", []).append(i)
                md.append(f"## {args.get('plan_heading') or 'Reja'}")
                for name, rows in groups.items():
                    if name:
                        md.append(f"### {name}")
                    md += ["| " + " | ".join(h for _, h in shown) + " |", "|" + "---|" * len(shown)]
                    for i in rows:
                        md.append("| " + " | ".join(str(_cell(i, k) or "").replace("|", "/").replace("\n", " ")
                                                    for k, _ in shown) + " |")
                    md.append("")
        if "scripts" not in sections:
            scripts = []
        if "notes" not in sections:
            notes = []
        for s in scripts:
            md += ["<pagebreak>", f"# {s['title']}",
                   f"*{FORMAT_UZ.get(s.get('format'), s.get('format') or '')} · {s.get('status', 'draft')} · "
                   f"versiya {s.get('version', 1)}*", "", s["body"], ""]
        for n in notes:
            md += ["<pagebreak>", f"# {n['title']}", n["body"], ""]
        path = render.out_path(title, fmt)
        subtitle = f"{plans[0].get('client') or default_client()} · {time.strftime('%Y-%m-%d')}" if plans else None
        (render.to_docx if fmt == "docx" else render.to_pdf)(title, "\n".join(md), path, subtitle, None, _style(args))
        return _result(path, {"plans": [p["id"] for p in plans], "scripts": [s["id"] for s in scripts]})
    except ValueError as exc:
        return _fail(exc)
    except Exception as exc:
        logger.warning("content_export failed: %s", exc)
        return _fail(f"Could not export: {exc}")


def _export_xlsx(title, plans, scripts, notes, args) -> str:
    cols = _columns(args, [k for k, _ in ITEM_COLUMNS])
    group = args.get("group_by") if args.get("group_by") in ("week", "format", "style", "pillar", "status", "service") else None
    rows = []
    for p in plans:
        for i in _items(p, args):
            rows.append(([p["title"]] if len(plans) > 1 else []) + ([_group_key(i, "week")] if group == "week" else [])
                        + [_cell(i, k) for k, _ in cols] + [("bor" if i.get("script") else "")])
    head = (["Reja"] if len(plans) > 1 else []) + (["Hafta"] if group == "week" else []) + [h for _, h in cols]
    data = [{"name": "Reja", "columns": head + ["Ssenariy"], "rows": rows}]
    fmt_label = next((h for k, h in cols if k == "format"), None)
    status_label = next((h for k, h in cols if k == "status"), None)
    count_label = next((h for k, h in cols if k in ("topic", "date", "hook")), head[0])
    if scripts:
        data.append({"name": "Ssenariylar", "columns": ["ID", "Nomi", "Format", "Holat", "Versiya", "Matn"],
                     "rows": [[s["id"], s["title"], FORMAT_UZ.get(s.get("format"), s.get("format")), s.get("status"),
                               s.get("version"), s["body"]] for s in scripts]})
    if notes:
        data.append({"name": "Eslatmalar", "columns": ["ID", "Turi", "Akkaunt", "Nomi", "Matn"],
                     "rows": [[n["id"], n["kind"], n.get("account"), n["title"], n["body"]] for n in notes]})
    spec = {"data": data}
    if rows and args.get("dashboard", True):
        by = [("Hafta" if group == "week" else next((h for k, h in cols if k == group), None)), fmt_label, status_label]
        spec["summaries"] = [{"title": f"{b} bo'yicha", "table": "Reja", "group_by": b,
                              "metrics": [{"agg": "count", "label": "Postlar soni"}]} for b in dict.fromkeys(by) if b]
        spec["kpis"] = [{"label": "Jami postlar", "table": "Reja", "column": count_label, "agg": "count"}]
        if spec["summaries"]:
            spec["charts"] = [{"title": spec["summaries"][0]["title"], "type": "pie" if fmt_label and not group else "bar",
                               "summary": 1}]
    tabs = analysis.tables(spec)
    kpis, sums = analysis.kpis(spec, tabs), analysis.summaries(spec, tabs)
    path = render.out_path(title, "xlsx")
    excel.build(title, spec, tabs, kpis, sums, path, time.strftime("%Y-%m-%d"), _style(args))
    return _result(path, {"plans": [p["id"] for p in plans], "scripts": [s["id"] for s in scripts]})


def document_read(args: dict, **kwargs) -> str:
    try:
        return json.dumps({"success": True, **reader.read(args)}, ensure_ascii=False, default=str)
    except ValueError as exc:
        return _fail(exc)
    except Exception as exc:
        logger.warning("document_read failed: %s", exc)
        return _fail(f"Could not read the file: {exc}")
