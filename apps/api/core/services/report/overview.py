"""The size of things: how much, how many, from when to when. Always from all the rows."""

from __future__ import annotations

from datetime import date

import numpy as np
import pandas as pd

from core.services.findings import dataset, words
from core.services.findings.candidate import axis, rounded
from core.services.findings.dataset import Column, Dataset
from core.services.findings.timeline import periods

# A column called only "valor" says little without the name of its table.
_VAGUE = {"valor", "value", "total", "amount"}
_UNNAMED = {"planilha", "plan", "sheet", "tabela", "table", "dados", "data", "export"}


def overview(tables: dict[str, pd.DataFrame], manifest: dict | None = None) -> dict | None:
    """As `overview` in contracts/report.schema.json. None when there are no rows."""
    data = dataset.build({t: df for t, df in tables.items() if len(df)}, manifest)
    if not data.tables:
        return None
    measure = _measure(data)
    events = _events(data, measure)
    figures = [_total(data, measure)] if measure else []
    figures.append(_count(data, events))
    if owner := _owner(data, [events, *([measure.table] if measure else [])]):
        figures.append(_count(data, owner))
    if len(figures) == 1:
        size = sum(len(df.columns) for df in tables.values())
        figures.append({"label": "colunas", "value": size, "format": "integer"})
    out = {"figures": figures[:3]}
    for time in data.of(events, "time")[:1]:
        days = data.values[time.key]
        if (days >= 0).any():
            first, last = days[days >= 0].min(), days.max()
            out["period"] = {"from": _day(first), "to": _day(last)}
        if chart := _chart(data, measure, events, time):
            out["chart"] = chart
    return out


def _day(number: int) -> str:
    return date.fromordinal(int(number)).isoformat()


# --- what to show -----------------------------------------------------------------------------------


def _measure(data: Dataset) -> Column | None:
    """Revenue, or the largest amount of money, or something else that can be added up."""
    options = []
    for column in data.columns.values():
        total = np.nansum(data.values[column.key]) if column.adds_up else 0
        if total > 0:
            options.append(((bool(column.parts), column.format == "currency", total), column))
    return max(options, key=lambda o: o[0], default=(None, None))[1]


def _events(data: Dataset, measure: Column | None) -> str:
    """The table of what happens: the closest to the measure that has a date, such as the orders."""
    dated = [t for t in data.tables if data.of(t, "time")]
    if measure:
        routes = data.routes[measure.table]
        near = sorted((t for t in dated if t in routes), key=lambda t: (len(routes[t][0]), t))
        if near:
            return near[0]
    return max(dated or data.tables, key=lambda t: (data.size(t), t))


def _owner(data: Dataset, bases: list[str]) -> str | None:
    """Who the rows belong to: people first, such as the clients of the orders."""
    for base in bases:
        linked = [t for t in data.routes[base] if t not in bases]
        if linked:
            return max(linked, key=lambda t: (bool(_people(data, t)), data.size(t), t))
    return None


def _people(data: Dataset, table: str) -> list[Column]:
    return [c for c in data.of(table, "identifier") if c.protected]


def _total(data: Dataset, measure: Column) -> dict:
    label = words.inline(measure.label)
    if set(measure.tokens) <= _VAGUE and len(data.tables) > 1:
        label = f"{label} em {words.inline(words.label(measure.table))}"
    value = rounded(np.nansum(data.values[measure.key]), measure.format)
    return {"label": label, "value": value, "format": measure.format}


def _count(data: Dataset, table: str) -> dict:
    """A client registered twice is one client, when a document or the code of the table says so."""
    documents = [c for c in _people(data, table) if c.protected in ("cpf", "cnpj")]
    codes = [data.columns[link.parent, link.parent_column] for link in data.links if link.parent == table]
    value = data.size(table)
    for column in [*documents, *codes][:1]:
        filled = data.values[column.key]
        value = len(np.unique(filled[filled >= 0])) + int((filled < 0).sum())
    return {"label": _rows_of(data, table), "value": value, "format": "integer"}


def _rows_of(data: Dataset, table: str) -> str:
    """One file alone is usually called after the report, and not after what each row is."""
    vague = set(words.tokens(table)) & _UNNAMED or any(c.isdigit() for c in table)
    return "linhas" if len(data.tables) == 1 or vague else words.inline(words.label(table))


# --- over time --------------------------------------------------------------------------------------


def _chart(data: Dataset, measure: Column | None, events: str, time: Column) -> dict | None:
    when = periods(data.values[time.key])
    if when is None:
        return None
    size = len(when.starts)
    if measure and events in data.routes[measure.table]:
        rows = data.rows(measure.table, time)
        at = np.where(rows < 0, -1, when.of_row[rows])
        values = data.values[measure.key]
        use = (at >= 0) & np.isfinite(values)
        series = np.bincount(at[use], values[use], size)
        label, format = measure.label, measure.format
    else:
        series = np.bincount(when.of_row[when.of_row >= 0], minlength=size)
        label, format = _rows_of(data, events), "integer"
    highest = int(np.argmax(series))
    days = data.values[time.key]
    cut = (when.of_row[days >= 0] < 0).any()
    name = when.name.capitalize() + (" completa" if when.name == "semana" else " completo") * bool(cut)
    return {
        "type": "line",
        "x": axis(name, "date"),
        "y": axis(label[:1].upper() + label[1:], format),
        "data": [
            {"x": day.isoformat(), "y": rounded(value, format), "highlight": i == highest}
            for i, (day, value) in enumerate(zip(when.starts, series, strict=True))
        ],
        "marks": [],
    }
