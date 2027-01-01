"""The masked tables as the chat sees them: what each column holds, and only a part of the rows."""

from __future__ import annotations

from datetime import date

import pandas as pd

from core.services.findings import dataset, words

MAX_LEVELS = 15


def describe_tables(tables: dict[str, pd.DataFrame], manifest: dict | None = None) -> dict:
    """Enough to write a query without seeing the rows."""
    data = dataset.build({t: df for t, df in tables.items() if len(df)}, manifest)
    masked = {
        (t["id"], c["name"])
        for t in (manifest or {}).get("tables", [])
        for c in t["columns"]
        if c["protection"]
    }
    return {
        "tables": [
            {
                "name": name,
                "rows": len(df),
                "columns": [_column(name, c, df[c], (name, c) in masked) for c in df.columns],
            }
            for name, df in tables.items()
        ],
        "links": [
            f"{link.child}.{link.child_column} = {link.parent}.{link.parent_column}"
            for link in data.links
        ],
    }


def _column(table: str, name: str, values: pd.Series, masked: bool) -> dict:
    kind = values.dtype.kind
    out: dict = {"name": name}
    if pd.api.types.is_datetime64_any_dtype(values):
        out["type"] = "data"
        if values.notna().any():
            out["from"], out["to"] = (v.date().isoformat() for v in (values.min(), values.max()))
    elif pd.api.types.is_bool_dtype(values):
        out["type"] = "verdadeiro ou falso"
    elif kind in "iuf" or pd.api.types.is_numeric_dtype(values):
        out["type"] = "número"
    else:
        out["type"] = "texto"
        levels = values.dropna().unique()
        if masked:
            out["masked"] = True
        elif 0 < len(levels) <= MAX_LEVELS:
            out["values"] = sorted(str(v)[:40] for v in levels)
    if values.isna().any():
        out["empty"] = int(values.isna().sum())
    return out


def only(
    tables: dict[str, pd.DataFrame],
    manifest: dict | None,
    table: str,
    column: str,
    *,
    value: str | None = None,
    since: date | None = None,
    until: date | None = None,
) -> dict[str, pd.DataFrame]:
    """The rows of one value or period, in that table and in every table that points to it."""
    data = dataset.build({t: df for t, df in tables.items() if len(df)}, manifest)
    column_values = tables[table][column]
    if value is not None:
        keep = column_values.map(words.plain, na_action="ignore") == words.plain(value)
    else:
        keep = column_values.notna()
        if since is not None:
            keep &= column_values >= pd.Timestamp(since)
        if until is not None:
            keep &= column_values < pd.Timestamp(until) + pd.Timedelta(days=1)
    out = {**tables, table: tables[table][keep.fillna(False).astype(bool)]}
    queue = [table]
    while queue:
        parent = queue.pop(0)
        for link in data.links:
            if link.parent == parent:
                known = set(dataset.keys(out[parent][link.parent_column]).dropna())
                child = out[link.child]
                out[link.child] = child[dataset.keys(child[link.child_column]).isin(known)]
                queue.append(link.child)
    return {name: df.reset_index(drop=True) for name, df in out.items()}
