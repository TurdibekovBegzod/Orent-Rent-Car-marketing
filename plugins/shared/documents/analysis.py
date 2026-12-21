"""Shared analysis for reports and dashboards: the agent passes raw data, the numbers are computed here
(LLMs get arithmetic wrong).

  data      [{name, columns, rows}]                       raw tables (numbers given as text are converted)
  derived   [{table, name, expr}]                         new column, expr like "({likes}+{comments})/{plays}*100"
  kpis      [{label, table, column, agg, format}]         one number each (or a literal value)
  summaries [{title, table, group_by, metrics, sort_by, desc, top}]   grouped tables
  charts    [{title, type, table | summary, x, y}]        bar / hbar / line / pie / scatter

The same spec feeds the Word/PDF report (computed values, chart images) and the Excel dashboard (live
formulas over the data sheets)."""

import ast
import math
import operator
import re
import statistics
from pathlib import Path

from .render import _libs, _number

AGGS = ["sum", "avg", "median", "min", "max", "count"]
FORMATS = ["number", "decimal", "percent", "text"]
_REF = re.compile(r"\{([^{}]+)\}")
_OPS = {ast.Add: operator.add, ast.Sub: operator.sub, ast.Mult: operator.mul, ast.Div: operator.truediv,
        ast.Pow: operator.pow, ast.USub: operator.neg, ast.UAdd: operator.pos}
PALETTE = ["#2F6DB5", "#E8833A", "#3BA272", "#C9483E", "#8B5FBF", "#D4A62A", "#4AA3C8", "#7A7A7A"]


# --- tables -------------------------------------------------------------------

def tables(spec: dict) -> dict:
    out = {}
    for t in spec.get("data") or []:
        name = str(t.get("name") or f"Ma'lumot {len(out) + 1}")
        columns = [str(c) for c in t.get("columns") or []]
        rows = [list(r) for r in t.get("rows") or []]
        if not columns and rows:
            columns, rows = [str(c) for c in rows[0]], rows[1:]
        rows = [[_number(r[j]) if j < len(r) else None for j in range(len(columns))] for r in rows]
        out[name] = {"name": name, "columns": columns, "rows": rows, "derived": {}}
    for d in spec.get("derived") or []:
        t = _table(out, d.get("table"))
        name, expr = str(d.get("name") or "Yangi ustun"), str(d.get("expr") or "")
        refs = _REF.findall(expr)
        missing = [r for r in refs if r not in t["columns"]]
        if missing:
            raise ValueError(f"derived '{name}': columns not found: {', '.join(missing)} (available: {', '.join(t['columns'])})")
        tree = _compile(expr)
        idx = [t["columns"].index(r) for r in refs]
        t["columns"].append(name)
        t["derived"][name] = expr
        for row in t["rows"]:
            values = [row[i] for i in idx]
            row.append(_eval(tree, values))
    return out


def _table(tabs: dict, name) -> dict:
    if name in tabs:
        return tabs[name]
    if not name and len(tabs) == 1:
        return next(iter(tabs.values()))
    raise ValueError(f"Table not found: {name} (available: {', '.join(tabs) or 'none'})")


def _compile(expr: str):
    n = [0]

    def sub(_):
        n[0] += 1
        return f"v{n[0] - 1}"
    tree = ast.parse(_REF.sub(sub, expr), mode="eval")
    for node in ast.walk(tree):
        if not isinstance(node, (ast.Expression, ast.BinOp, ast.UnaryOp, ast.Constant, ast.Name, ast.Load,
                                 *_OPS.keys())):
            raise ValueError(f"Operation not allowed in the formula: {expr}")
    return tree


def _eval(tree, values):
    def ev(node):
        if isinstance(node, ast.Expression):
            return ev(node.body)
        if isinstance(node, ast.Constant):
            return node.value
        if isinstance(node, ast.Name):
            v = values[int(node.id[1:])]
            if not isinstance(v, (int, float)):
                raise TypeError
            return v
        if isinstance(node, ast.UnaryOp):
            return _OPS[type(node.op)](ev(node.operand))
        return _OPS[type(node.op)](ev(node.left), ev(node.right))
    try:
        v = ev(tree)
        return round(v, 4) if isinstance(v, float) and math.isfinite(v) else (v if isinstance(v, int) else None)
    except (TypeError, ZeroDivisionError, OverflowError, ValueError):
        return None


def column(t: dict, name: str) -> list:
    if name not in t["columns"]:
        raise ValueError(f"Column not found: {name} (available: {', '.join(t['columns'])})")
    i = t["columns"].index(name)
    return [r[i] for r in t["rows"]]


def aggregate(values: list, how: str):
    nums = [v for v in values if isinstance(v, (int, float)) and not isinstance(v, bool)]
    how = (how or "sum").lower()
    if how == "count":
        return sum(1 for v in values if v not in (None, ""))
    if not nums:
        return None
    return {"sum": sum, "avg": statistics.fmean, "median": statistics.median, "min": min, "max": max}[how](nums)


def fmt(value, kind: str = None) -> str:
    if value is None:
        return "—"
    if not isinstance(value, (int, float)):
        return str(value)
    kind = kind or ("number" if float(value).is_integer() else "decimal")
    if kind == "percent":
        return f"{value:.1f}%".replace(".", ",")
    if kind == "decimal":
        return f"{value:,.1f}".replace(",", " ").replace(".", ",")
    return f"{round(value):,}".replace(",", " ")


# --- kpis & summaries ---------------------------------------------------------

def kpis(spec: dict, tabs: dict) -> list:
    out = []
    for k in spec.get("kpis") or []:
        item = {"label": str(k.get("label") or k.get("column") or "KPI"), "format": k.get("format")}
        if k.get("value") is not None and not k.get("column"):
            item["value"] = _number(k["value"])
        else:
            t = _table(tabs, k.get("table"))
            item.update(table=t["name"], column=k["column"], agg=(k.get("agg") or "sum").lower(),
                        value=aggregate(column(t, k["column"]), k.get("agg")))
        if k.get("note"):
            item["note"] = str(k["note"])
        out.append(item)
    return out


_YES = {"ha", "bor", "yes", "y", "true", "+", "✓", "✔", "●", "x", "1", "да", "есть"}
_NO = {"yo'q", "yo‘q", "yo’q", "yoq", "no", "n", "false", "-", "–", "—", "✗", "0", "нет"}


def _flag(value):
    """'ha' / 'bor' / '●' / 1 -> True, "yo'q" / '–' / 0 -> False, anything else -> None (left out)."""
    if isinstance(value, bool):
        return value
    if isinstance(value, (int, float)):
        return value != 0
    v = str(value or "").strip().lower()
    return True if v in _YES else False if v in _NO else None


def _flags_summary(s: dict, t: dict) -> dict:
    """One row per yes/no column: the metric over the rows that have it, over the rows that don't, and how many
    times bigger — e.g. median views of videos with humour vs without."""
    flags = [str(f) for f in s["flags"]]
    metric = (s.get("metrics") or [{}])[0]
    if not metric.get("column"):
        raise ValueError(f"summary '{s.get('title') or 'flags'}': metrics[0].column is required with flags")
    how = (metric.get("agg") or "median").lower()
    values = column(t, metric["column"])
    rows = []
    for f in flags:
        marks = [_flag(v) for v in column(t, f)]
        yes = [v for v, m in zip(values, marks) if m is True]
        no = [v for v, m in zip(values, marks) if m is False]
        a, b = aggregate(yes, how), aggregate(no, how)
        ratio = a / b if isinstance(a, (int, float)) and isinstance(b, (int, float)) and a and b else None
        rows.append([f, a, len(yes), b, len(no), ratio])
    label = s.get("label") or "Belgi"
    columns = [label, "bor", "videolar (bor)", "yo'q", "videolar (yo'q)", "farq"]
    sort_by = s.get("sort_by")
    if sort_by in columns or str(sort_by or "").startswith("farq"):
        j = columns.index(sort_by) if sort_by in columns else 5
        rows.sort(key=lambda r: (r[j] is None, -(r[j] or 0) if s.get("desc", True) else (r[j] or 0)))
    for r in rows:                       # 14,2× ko'p / 20,7× kam — readable both ways
        x = r[5]
        r[5] = None if x is None else (f"{x:.1f}× ko'p" if x >= 1 else f"{1 / x:.1f}× kam").replace(".", ",")
    fm = metric.get("format") or "number"
    return {"title": str(s.get("title") or f"{metric['column']}: bor / yo'q"), "table": t["name"], "group_by": label,
            "flags": flags, "metrics": [metric], "columns": columns, "rows": rows,
            "formats": [None, fm, "number", fm, "number", "text"]}


def summaries(spec: dict, tabs: dict) -> list:
    out = []
    for s in spec.get("summaries") or []:
        t = _table(tabs, s.get("table"))
        if s.get("flags"):
            out.append(_flags_summary(s, t))
            continue
        group = s.get("group_by")
        keys = column(t, group)
        metrics = s.get("metrics") or [{"column": c, "agg": "sum"} for c in t["columns"]
                                       if c != group and any(isinstance(v, (int, float)) for v in column(t, c))][:3]
        order = []
        for k in keys:
            if k not in order:
                order.append(k)
        rows = []
        for g in order:
            idx = [i for i, k in enumerate(keys) if k == g]
            row = [g]
            for m in metrics:
                vals = [t["rows"][i][t["columns"].index(m["column"])] for i in idx] if m.get("column") else idx
                row.append(aggregate(vals, m.get("agg") or ("count" if not m.get("column") else "sum")))
            rows.append(row)
        labels = [m.get("label") or f"{m.get('column') or 'soni'} ({_AGG_UZ[(m.get('agg') or 'sum').lower()]})"
                  for m in metrics]
        columns = [group] + labels
        sort_by = s.get("sort_by")
        if sort_by in columns:
            j = columns.index(sort_by)
            rows.sort(key=lambda r: (r[j] is None, r[j] if isinstance(r[j], (int, float)) else str(r[j])),
                      reverse=s.get("desc", True))
            if s.get("desc", True):     # keep None last after reverse
                rows = [r for r in rows if r[j] is not None] + [r for r in rows if r[j] is None]
        if s.get("top"):
            rows = rows[:int(s["top"])]
        out.append({"title": str(s.get("title") or f"{group} bo'yicha"), "table": t["name"], "group_by": group,
                    "metrics": metrics, "columns": columns, "rows": rows,
                    "formats": [None] + [m.get("format") for m in metrics]})
    return out


_AGG_UZ = {"sum": "jami", "avg": "o'rtacha", "median": "mediana", "min": "min", "max": "maks", "count": "soni"}


def top_rows(t: dict, sort_by: str, n: int = 10, desc: bool = True, columns: list = None) -> dict:
    j = t["columns"].index(sort_by)
    rows = sorted([r for r in t["rows"] if isinstance(r[j], (int, float))], key=lambda r: r[j], reverse=desc)[:n]
    cols = columns or t["columns"]
    idx = [t["columns"].index(c) for c in cols]
    return {"columns": cols, "rows": [[r[i] for i in idx] for r in rows]}


# --- charts -------------------------------------------------------------------

def chart_series(c: dict, tabs: dict, sums: list) -> tuple:
    """(labels, [(name, values)]) for a chart spec."""
    if c.get("labels") and c.get("series"):
        return [str(x) for x in c["labels"]], [(s.get("name") or "", [_number(v) for v in s.get("values") or []])
                                                for s in c["series"]]
    if c.get("summary"):
        s = sums[int(c["summary"]) - 1]
        cols, rows = s["columns"], s["rows"]
        ys = c.get("y") or cols[1:2]
        ys = [ys] if isinstance(ys, str) else ys
        return [str(r[0]) for r in rows], [(y, [r[cols.index(y)] for r in rows]) for y in ys if y in cols]
    t = _table(tabs, c.get("table"))
    x = c.get("x") or t["columns"][0]
    ys = c.get("y") or []
    ys = [ys] if isinstance(ys, str) else ys
    return [str(v) for v in column(t, x)], [(y, column(t, y)) for y in ys]


def chart_png(c: dict, tabs: dict, sums: list, path: Path) -> Path:
    _libs()
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    labels, series = chart_series(c, tabs, sums)
    kind = (c.get("type") or "bar").lower()
    plt.rcParams.update({"font.family": "DejaVu Sans", "font.size": 9})
    fig, ax = plt.subplots(figsize=(8, 4.2), dpi=150)
    short = [lb if len(lb) <= 18 else lb[:17] + "…" for lb in labels]
    if kind == "pie" and series:
        vals = [v if isinstance(v, (int, float)) and v > 0 else 0 for v in series[0][1]]
        ax.pie(vals, labels=short, autopct="%1.0f%%", colors=PALETTE[:len(vals)], startangle=90,
               wedgeprops={"linewidth": 1, "edgecolor": "white"})
        ax.axis("equal")
    elif kind == "scatter" and len(series) >= 2:
        ax.scatter(series[0][1], series[1][1], color=PALETTE[0], alpha=0.8)
        ax.set_xlabel(series[0][0])
        ax.set_ylabel(series[1][0])
    else:
        n = max(len(series), 1)
        width = 0.8 / n
        pos = list(range(len(labels)))
        for k, (name, vals) in enumerate(series):
            vals = [v if isinstance(v, (int, float)) else 0 for v in vals]
            color = PALETTE[k % len(PALETTE)]
            if kind == "line":
                ax.plot(pos, vals, marker="o", color=color, label=name, linewidth=2)
            elif kind == "hbar":
                ax.barh([p + k * width for p in pos], vals, height=width, color=color, label=name)
            else:
                ax.bar([p + k * width - 0.4 + width / 2 for p in pos], vals, width=width, color=color, label=name)
        if kind == "hbar":
            ax.set_yticks([p + (n - 1) * width / 2 for p in pos], short)
            ax.invert_yaxis()
        else:
            ax.set_xticks(pos, short, rotation=30 if len(labels) > 6 else 0, ha="right" if len(labels) > 6 else "center")
        if len(series) > 1:
            ax.legend(frameon=False)
        ax.grid(axis="x" if kind == "hbar" else "y", alpha=0.25)
        for side in ("top", "right"):
            ax.spines[side].set_visible(False)
    ax.set_title(c.get("title") or "", fontsize=11, fontweight="bold", loc="left")
    fig.tight_layout()
    fig.savefig(path)
    plt.close(fig)
    return path
