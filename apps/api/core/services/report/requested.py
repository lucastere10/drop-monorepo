"""A chart that a person asked for in the chat, from the rows of a query."""

from __future__ import annotations

import re
from datetime import date

from core.services.findings import words
from core.services.findings.candidate import axis, fact
from core.services.report.query import Result

MOST = {"bar": 30, "line": 400, "scatter": 500, "heatmap": 400}
# With more than this, the facts would bury the AI, and nobody writes about thirty numbers.
MAX_FACTS = 24
FORMATS = ("integer", "decimal", "percent", "currency", "date", "text")


class ChartRefused(Exception):
    """The message goes back to the AI."""


def build(
    result: Result,
    kind: str,
    x: tuple[str, str],
    y: tuple[str, str],
    cell: tuple[str, str],
    highlight: list[str],
    sql: str,
) -> dict:
    """`x`, `y` and `cell` are label and format. The columns of the query are x, y and, only in a
    heatmap, the value of the cell."""
    rows = [r for r in result.rows if None not in r]
    width = 3 if kind == "heatmap" else 2
    if kind not in MOST:
        raise ChartRefused(f"Tipo de gráfico desconhecido. Use {', '.join(MOST)}.")
    if not {x[1], y[1], *(cell[1:] if width == 3 else ())} <= set(FORMATS):
        raise ChartRefused(f"Formato desconhecido. Use {', '.join(FORMATS)}.")
    if len(result.columns) != width:
        raise ChartRefused(f"Este gráfico precisa de {width} colunas na consulta, nesta ordem: x, y"
                           f"{', valor' if width == 3 else ''}.")
    if not rows:
        raise ChartRefused("A consulta não trouxe linhas.")
    if len(rows) > MOST[kind] or result.cut:
        raise ChartRefused(f"São linhas demais para este gráfico. O máximo é {MOST[kind]}.")
    if not all(_number(r[width - 1]) for r in rows):
        raise ChartRefused("A última coluna da consulta precisa ser um número.")
    if kind == "line" and not all(_day(r[0]) for r in rows):
        raise ChartRefused("Na linha, x é uma data, como 2026-03-01. Use date_trunc para o mês.")
    if kind == "scatter" and not all(_number(r[0]) for r in rows):
        raise ChartRefused("Na dispersão, x e y são números.")

    chosen = {words.plain(h) for h in highlight}
    data = []
    for row in rows:
        point = {"x": row[0] if kind in ("line", "scatter") else str(row[0]), "y": row[1]}
        if kind == "heatmap":
            point = {"x": str(row[0]), "y": str(row[1]), "value": row[2]}
        if chosen & {words.plain(v) for v in row[: width - 1]}:
            point["highlight"] = True
        data.append(point)
    chart = {
        "type": kind,
        "x": axis(x[0], "date" if kind == "line" else x[1]),
        "y": axis(y[0], "text" if kind == "heatmap" else y[1]),
        "data": data,
        "marks": [],
    }
    if kind == "heatmap":
        chart["cell"] = axis(*cell)
    amount = cell if kind == "heatmap" else y
    return {
        "version": 1,
        "id": f"requested:{words.slug(amount[0])}_por_{words.slug(x[0])}",
        "kind": "requested",
        "columns": [{"table": _table(sql), "name": result.columns[0], "role": _role(kind)}],
        "strength": 0,
        "p_value": None,
        "n": len(rows),
        "facts": _facts(rows, kind, x, y, cell),
        "chart": chart,
        "caveats": [],
    }


def _facts(rows: list[list], kind: str, x, y, cell) -> list[dict]:
    monthly = kind == "line" and all(str(r[0])[8:10] == "01" for r in rows)

    def name(value, format: str) -> tuple[str, str]:
        """A number or a date on the x axis keeps its format. The rest is text."""
        if monthly:
            return words.day(date.fromisoformat(value[:10]), whole_month=True), "text"
        if format == "date" and _day(value):
            return value, "date"
        return (value, format) if _number(value) and format != "text" else (str(value), "text")

    out = []
    shown = rows
    if len(rows) * 2 > MAX_FACTS:
        ranked = sorted(range(len(rows)), key=lambda i: -rows[i][-1])
        # The ends of the axis, then the largest and the smallest.
        ends = [0, len(rows) - 1, *ranked[:3], ranked[-1]]
        shown = [rows[i] for i in sorted(set(ends))]
    for i, row in enumerate(shown, start=1):
        value, format = name(row[0], "date" if kind == "line" else x[1])
        out.append(fact(f"x_{i}", x[0], value, format))
        label = f"{y[0]}: {row[0]}"
        if kind == "heatmap":
            out.append(fact(f"group_{i}", y[0], str(row[1]), "text"))
            out.append(fact(f"y_{i}", f"{cell[0]}: {row[0]}, {row[1]}", row[2], cell[1]))
        else:
            out.append(fact(f"y_{i}", label, row[1], y[1]))
    return out


def _number(value) -> bool:
    return isinstance(value, (int, float)) and not isinstance(value, bool)


def _day(value) -> bool:
    try:
        date.fromisoformat(str(value)[:10])
    except ValueError:
        return False
    return isinstance(value, str)


def _role(kind: str) -> str:
    return {"line": "time", "scatter": "measure"}.get(kind, "group")


def _table(sql: str) -> str:
    found = re.search(r'\bfrom\s+"?([a-z0-9_]+)"?', sql, re.IGNORECASE)
    return found[1] if found else "consulta"
