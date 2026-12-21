"""Excel workbook from an analysis spec: one sheet per data table (derived columns as live formulas, colour
scales on numbers) and, when there are KPIs, summaries or charts, a Dashboard sheet in front — KPI cards and
summary tables are Excel formulas over the data sheets, so editing the data updates the dashboard."""

import re
from pathlib import Path

from . import analysis
from .render import _libs, theme

NUMBER_FORMATS = {"percent": '0.0"%"', "decimal": "#,##0.0", "number": "#,##0", "text": "@"}
XL_AGG = {"sum": "SUM", "avg": "AVERAGE", "median": "MEDIAN", "min": "MIN", "max": "MAX", "count": "COUNTA"}
XL_IFS = {"sum": "SUMIFS", "avg": "AVERAGEIFS", "min": "MINIFS", "max": "MAXIFS"}


def _sheet_name(name: str, used: set) -> str:
    base = re.sub(r"[\[\]:*?/\\]", "", name)[:31] or "Ma'lumot"
    out, n = base, 2
    while out in used:
        out = f"{base[:28]} {n}"
        n += 1
    used.add(out)
    return out


def _q(sheet: str) -> str:
    return "'" + sheet.replace("'", "''") + "'"


def build(title: str, spec: dict, tabs: dict, kpis: list, sums: list, path: Path, subtitle: str = None,
          style: dict = None) -> Path:
    _libs()
    from openpyxl import Workbook
    from openpyxl.chart import BarChart, LineChart, PieChart, Reference, ScatterChart, Series
    from openpyxl.formatting.rule import ColorScaleRule
    from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
    from openpyxl.utils import get_column_letter as L

    wb = Workbook()
    wb.remove(wb.active)
    used = {"Dashboard", "Grafik ma'lumoti"}
    th = theme(style)
    head_fill = PatternFill("solid", fgColor=th["accent"])
    card_fill = PatternFill("solid", fgColor=th["card"])
    thin = Side(style="thin", color="D0D7E2")
    box = Border(top=thin, bottom=thin, left=thin, right=thin)
    derived_formats = {(d.get("table"), d.get("name")): d.get("format") for d in spec.get("derived") or []}
    where = {}   # table name -> (sheet, {column: letter}, first row, last row)

    # data sheets
    for t in tabs.values():
        sheet = _sheet_name(t["name"], used)
        ws = wb.create_sheet(sheet)
        cols = t["columns"]
        letters = {c: L(j + 1) for j, c in enumerate(cols)}
        for j, c in enumerate(cols, 1):
            cell = ws.cell(1, j, c)
            cell.font, cell.fill = Font(bold=True, color="FFFFFF"), head_fill
            cell.alignment = Alignment(vertical="center", wrap_text=True)
        last = len(t["rows"]) + 1
        for i, row in enumerate(t["rows"], 2):
            for j, c in enumerate(cols, 1):
                if c in t["derived"]:
                    expr = analysis._REF.sub(lambda m: f"{letters[m.group(1)]}{i}", t["derived"][c])
                    value = f'=IFERROR({expr},"")'
                else:
                    value = row[j - 1]
                cell = ws.cell(i, j, value)
                cell.border = box
                fmt = derived_formats.get((t["name"], c)) or derived_formats.get((None, c))
                if fmt in NUMBER_FORMATS:
                    cell.number_format = NUMBER_FORMATS[fmt]
                elif c in t["derived"]:
                    cell.number_format = "#,##0.0"
                elif isinstance(value, (int, float)) and abs(value) >= 1000:
                    cell.number_format = "#,##0"
                if isinstance(value, str) and len(value) > 40 and not value.startswith("="):
                    cell.alignment = Alignment(wrap_text=True, vertical="top")
        for j, c in enumerate(cols, 1):
            vals = [r[j - 1] for r in t["rows"]]
            width = max([len(c)] + [len(str(v)) for v in vals[:300] if v is not None])
            ws.column_dimensions[L(j)].width = max(9, min(width + 2, 55))
            numeric = sum(isinstance(v, (int, float)) for v in vals) >= max(3, len(vals) * 0.6)
            if numeric and j > 1 and last >= 4:
                ws.conditional_formatting.add(f"{L(j)}2:{L(j)}{last}", ColorScaleRule(
                    start_type="min", start_color="FFFFFF", end_type="max", end_color="7FB3E6"))
        ws.freeze_panes = "B2"
        if t["rows"]:
            ws.auto_filter.ref = f"A1:{L(len(cols))}{last}"
        where[t["name"]] = (sheet, letters, 2, last)

    def rng(table: str, col: str) -> str:
        sheet, letters, first, last = where[table]
        return f"{_q(sheet)}!${letters[col]}${first}:${letters[col]}${last}"

    charts = spec.get("charts") or []
    if not (kpis or sums or charts):
        wb.properties.title = title
        wb.save(path)
        return path

    ws = wb.create_sheet("Dashboard", 0)
    ws.sheet_view.showGridLines = False
    ws.column_dimensions["A"].width = 2
    ws["B1"] = title
    ws["B1"].font = Font(bold=True, size=18, color=th["accent"])
    if subtitle:
        ws["B2"] = subtitle
        ws["B2"].font = Font(size=10, color="777777")
    row = 4

    # KPI cards: 4 per line, each 2 columns wide
    for k, item in enumerate(kpis):
        if k and k % 4 == 0:
            row += 4
        col = 2 + (k % 4) * 3
        for c in (col, col + 1):
            ws.column_dimensions[L(c)].width = 15
            for r in (row, row + 1, row + 2):
                ws.cell(r, c).fill = card_fill
        ws.merge_cells(start_row=row, start_column=col, end_row=row, end_column=col + 1)
        ws.merge_cells(start_row=row + 1, start_column=col, end_row=row + 1, end_column=col + 1)
        ws.merge_cells(start_row=row + 2, start_column=col, end_row=row + 2, end_column=col + 1)
        ws.cell(row, col, item["label"]).font = Font(size=9, color="555555", bold=True)
        if item.get("column"):
            value = f"={XL_AGG[item['agg']]}({rng(item['table'], item['column'])})"
        else:
            value = item.get("value")
        cell = ws.cell(row + 1, col, value)
        cell.font = Font(size=20, bold=True, color=th["accent"])
        cell.alignment = Alignment(horizontal="left")
        fmt = item.get("format") or ("number" if item.get("agg") in ("sum", "count", None) else "decimal")
        cell.number_format = NUMBER_FORMATS.get(fmt, "#,##0")
        if item.get("note"):
            ws.cell(row + 2, col, item["note"]).font = Font(size=8, color="777777")
    if kpis:
        row += 5

    # summary tables (formulas) with their charts beside them
    chart_col = None
    placed = {}
    for n, s in enumerate(sums, 1):
        ws.cell(row, 2, s["title"]).font = Font(bold=True, size=12, color=th["accent"])
        head = row + 1
        for j, c in enumerate(s["columns"]):
            cell = ws.cell(head, 2 + j, c)
            cell.font, cell.fill, cell.border = Font(bold=True, color="FFFFFF"), head_fill, box
            cell.alignment = Alignment(wrap_text=True, vertical="center")
            ws.column_dimensions[L(2 + j)].width = max(ws.column_dimensions[L(2 + j)].width or 0, min(len(c) + 4, 30))
        if s.get("flags"):                     # bor / yo'q per column: computed values, no formula for it
            for i, r in enumerate(s["rows"], head + 1):
                for j, v in enumerate(r):
                    cell = ws.cell(i, 2 + j, v)
                    cell.border = box
                    if j:
                        cell.number_format = NUMBER_FORMATS.get(s["formats"][j] or "number", "#,##0")
            end = head + len(s["rows"])
            placed[n] = (head, end, len(s["columns"]))
            chart_col = max(chart_col or 0, 2 + len(s["columns"]) + 1)
            row = end + 3
            continue
        group_rng = rng(s["table"], s["group_by"])
        for i, r in enumerate(s["rows"], head + 1):
            ws.cell(i, 2, r[0]).border = box
            for j, m in enumerate(s["metrics"], 1):
                how = (m.get("agg") or ("count" if not m.get("column") else "sum")).lower()
                key = f"$B{i}"
                if how == "count":
                    value = f"=COUNTIFS({group_rng},{key})"
                elif how in XL_IFS:
                    value = f"=IFERROR({XL_IFS[how]}({rng(s['table'], m['column'])},{group_rng},{key}),\"\")"
                else:
                    value = r[j]          # median: no MEDIANIFS in Excel — computed value
                cell = ws.cell(i, 2 + j, value)
                cell.border = box
                cell.number_format = NUMBER_FORMATS.get(m.get("format") or ("decimal" if how in ("avg", "median")
                                                                             else "number"), "#,##0")
        end = head + len(s["rows"])
        placed[n] = (head, end, len(s["columns"]))
        chart_col = max(chart_col or 0, 2 + len(s["columns"]) + 1)
        row = end + 3

    # charts
    chart_col = max(chart_col or 0, 9)
    chart_row = 4 + (5 * ((len(kpis) + 3) // 4) if kpis else 0)
    data_ws, data_row = None, 1
    for c in charts:
        kind = (c.get("type") or "bar").lower()
        chart = {"line": LineChart, "pie": PieChart, "scatter": ScatterChart}.get(kind, BarChart)()
        if kind == "hbar":
            chart.type = "bar"
        chart.title = c.get("title") or None
        chart.height, chart.width = 8, 16
        if c.get("summary") and int(c["summary"]) in placed:
            head, end, ncols = placed[int(c["summary"])]
            s = sums[int(c["summary"]) - 1]
            ys = c.get("y") or s["columns"][1:2]
            ys = [ys] if isinstance(ys, str) else ys
            cats = Reference(ws, min_col=2, min_row=head + 1, max_row=end)
            for y in ys if kind != "pie" else ys[:1]:
                if y in s["columns"]:
                    j = 2 + s["columns"].index(y)
                    chart.add_data(Reference(ws, min_col=j, min_row=head, max_row=end), titles_from_data=True)
            chart.set_categories(cats)
            anchor = f"{L(chart_col)}{head - 1}"
        else:
            labels, series = analysis.chart_series(c, tabs, sums)
            if data_ws is None:
                data_ws = wb.create_sheet("Grafik ma'lumoti")
            top = data_row
            data_ws.cell(top, 1, "")
            for k, (name, _) in enumerate(series, 2):
                data_ws.cell(top, k, name)
            for i, lb in enumerate(labels, top + 1):
                data_ws.cell(i, 1, lb)
                for k, (_, vals) in enumerate(series, 2):
                    data_ws.cell(i, k, vals[i - top - 1] if i - top - 1 < len(vals) else None)
            end = top + len(labels)
            if kind == "scatter" and len(series) >= 2:
                xs = Reference(data_ws, min_col=2, min_row=top + 1, max_row=end)
                ys_ref = Reference(data_ws, min_col=3, min_row=top, max_row=end)
                chart.series.append(Series(ys_ref, xs, title_from_data=True))
            else:
                for k in range(2, 2 + (1 if kind == "pie" else len(series))):
                    chart.add_data(Reference(data_ws, min_col=k, min_row=top, max_row=end), titles_from_data=True)
                chart.set_categories(Reference(data_ws, min_col=1, min_row=top + 1, max_row=end))
            data_row = end + 2
            anchor = f"{L(chart_col)}{chart_row}"
            chart_row += 17
        ws.add_chart(chart, anchor)
    wb.properties.title = title
    wb.save(path)
    return path
