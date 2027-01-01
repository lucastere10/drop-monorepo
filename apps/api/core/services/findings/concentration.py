"""Findings about a total that depends on a few products, clients or places."""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np

from core.services.findings import stats, words
from core.services.findings.candidate import Candidate, Search, axis, fact, rounded
from core.services.findings.dataset import Column

MIN_OWNERS = 10
MIN_SHARE = 0.45
MIN_LIFT = 0.2
TOP = 0.2
MAX_SHOWN = 60


@dataclass(frozen=True)
class Owners:
    column: Column
    title: str
    names: np.ndarray
    # For each row of `home`, who owns it. -1 is nobody.
    home: str
    codes: np.ndarray


def concentration(search: Search) -> None:
    for owners in _owners(search):
        _add(search, owners)


def _owners(search: Search) -> list[Owners]:
    data, out = search.data, []
    linked = set()
    for link in data.links:
        linked.add((link.child, link.child_column))
        key = data.columns[link.parent, link.parent_column]
        rows = data.routes[link.child][link.parent][1]
        names = data.label_of(link.parent, link.parent_column)
        # Every owner counts, also the ones that never sold.
        out.append(Owners(key, words.label(link.parent), names, link.child, rows))
    for column in data.columns.values():
        if column.key in linked or column.role not in ("identifier", "group", "place"):
            continue
        names = np.array(data.levels[column.key], dtype=object)
        if len(names) <= 0.5 * data.size(column.table):
            out.append(Owners(column, column.label, names, column.table, data.values[column.key]))
    return [o for o in out if len(o.names) >= MIN_OWNERS]


def _amount(search: Search, owners: Owners) -> tuple[str, Column | None]:
    """What to add up: money first, then quantity, then just the rows."""
    data = search.data
    reach = [t for t in data.tables if owners.home in data.routes[t]]
    reach.sort(key=lambda t: (len(data.routes[t][owners.home][0]), t))
    options = [(t, c) for t in reach for c in data.of(t, "measure") if c.adds_up]
    options = [o for o in options if np.nanmin(data.values[o[1].key]) >= 0]
    options.sort(key=lambda o: (o[1].format != "currency", not o[1].parts))
    return options[0] if options else (owners.home, None)


def _add(search: Search, owners: Owners) -> None:
    data, size = search.data, len(owners.names)
    base, measure = _amount(search, owners)
    rows = data.routes[base][owners.home][1]
    values = np.ones(len(rows)) if measure is None else data.values[measure.key]
    use = (rows >= 0) & np.isfinite(values)
    # A client is drawn for a whole order, not for each of its items.
    amounts = np.bincount(rows[use], values[use], data.size(owners.home))
    known = owners.codes >= 0
    amounts, codes = amounts[known], owners.codes[known]
    if len(amounts) < 3 * size or not amounts.sum():
        return
    search.tests += 1
    totals = np.bincount(codes, amounts, size)
    top = int(TOP * size + 0.5)
    share = float(stats.top_share(totals, top))
    if share < MIN_SHARE:
        return
    rng = stats.seeded(f"concentration:{owners.column.id}>{measure.id if measure else 'rows'}")
    chance = stats.top_chance(amounts, size, top, rng)
    strength = (share - chance.mean()) / (1 - chance.mean())
    if strength < MIN_LIFT:
        return
    p = stats.p_value(share, chance, len(amounts))
    n = int((use & (owners.codes[rows] >= 0)).sum())
    title, format = (measure.label, measure.format) if measure else (words.label(base), "integer")

    def draw():
        name = words.inline(title)
        facts = [
            fact("top", f"{owners.title}: quantos concentram {name}", top, "integer"),
            fact("total", f"{owners.title}: quantos existem", size, "integer"),
            fact("share", f"Parte do total de {name}", 100 * share, "percent"),
        ]
        order = np.argsort(-totals, kind="stable")
        running = 100 * np.cumsum(totals[order]) / totals.sum()
        label = words.label(words.singular(words.plain(owners.title)))
        if size > MAX_SHOWN:
            label = f"{label} ({MAX_SHOWN} maiores de {words.number(size)})"
        points = [
            {
                "x": str(owners.names[k]),
                "y": rounded(totals[k], format),
                "value": rounded(running[i], "percent"),
                "highlight": i < top,
            }
            for i, k in enumerate(order[:MAX_SHOWN])
        ]
        return facts, {
            "type": "pareto",
            "x": axis(label, "text"),
            "y": axis(title, format),
            "data": points,
            "marks": [],
        }

    columns = [owners.column, *([measure] if measure else [])]
    search.found.append(
        Candidate(
            "concentration",
            base,
            columns,
            strength,
            p,
            n,
            draw,
            subject=owners.column,
            measure=measure,
            breadth=size,
        )
    )
