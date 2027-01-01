"""Findings about two columns: a turning point, a relation, two groups that go together, or a
measure that differs between groups."""

from __future__ import annotations

import math
from collections.abc import Iterator
from itertools import combinations

import numpy as np

from core.services.findings import stats, words
from core.services.findings.candidate import (
    Candidate,
    Search,
    axis,
    fact,
    mark,
    mean_format,
    rounded,
    with_unit,
)
from core.services.findings.dataset import MAX_COLUMNS, Column

MIN_ROWS = 30
MIN_CORRELATION = 0.3
MIN_CROSS = 0.12
MIN_GAP = 0.10
MAX_BINS = 40
MAX_SHOWN = 12


def _pairs(search: Search, columns: list[Column]) -> Iterator[tuple[str, Column, Column]]:
    for a, b in combinations(columns, 2):
        for base in search.data.bases((a.table, b.table)):
            yield base, a, b


def _units(search: Search, base: str, a: Column, b: Column, use: np.ndarray):
    """What to shuffle on each side: the rows of the linked table that owns the column."""
    data, far = search.data, []
    for c in (a, b):
        home, path = c.table, data.routes[base][c.table][0]
        # Each supplier has its own name, so there is nothing to shuffle among suppliers. What
        # could have been otherwise is which supplier each product has.
        if path and c.role != "measure" and len(data.levels[c.key]) >= 0.9 * data.size(home):
            home = path[-1].child
        far.append(None if home == base else data.routes[base][home][1][use])
    if all(units is None for units in far):
        far[1] = np.flatnonzero(use)
    return far


# --- two measures -----------------------------------------------------------------------------------


def measure_pairs(search: Search) -> None:
    data = search.data
    columns = [c for t in data.tables for c in search.measures(t)[:MAX_COLUMNS]]
    ranks: dict[tuple, np.ndarray] = {}
    for base, a, b in _pairs(search, columns):
        if search.sources(a) & search.sources(b):
            continue
        for c in (a, b):
            if (base, c.key) not in ranks:
                ranks[base, c.key] = stats.ranks(data.at(base, c))
        use = np.isfinite(ranks[base, a.key]) & np.isfinite(ranks[base, b.key])
        if use.sum() < MIN_ROWS:
            continue
        search.tests += 3  # One relation, and one turning point in each direction.
        rho = stats.correlation(ranks[base, a.key][use], ranks[base, b.key][use])
        search.together[frozenset((a.key, b.key))] = rho
        best = max(
            (_turning_point(search, base, x, y, use) for x, y in _directions(a, b)),
            key=lambda o: o[0],
        )
        share, x, y = best
        linear = max(rho**2, stats.correlation(data.at(base, x)[use], data.at(base, y)[use]) ** 2)
        if share >= MIN_CORRELATION**2 and share > 1.15 * linear:
            _add_threshold(search, base, x, y, use, math.sqrt(share))
        elif abs(rho) >= MIN_CORRELATION and abs(rho) < 0.9999:
            x, y = _directions(a, b)[0]
            _add_relation(search, base, x, y, use, rho, ranks)


def _directions(a: Column, b: Column) -> list[tuple[Column, Column]]:
    """What a business wants to explain goes on the vertical axis. If unclear, try both."""
    a_out, b_out = (bool(set(c.tokens) & words.OUTCOME_WORDS) or bool(c.parts) for c in (a, b))
    if a_out != b_out:
        return [(b, a)] if a_out else [(a, b)]
    return [(a, b), (b, a)]


def in_bins(x: np.ndarray) -> tuple[np.ndarray, int]:
    edges = np.unique(x)
    if len(edges) > MAX_BINS:
        edges = np.unique(np.quantile(x, np.linspace(0, 1, MAX_BINS + 1)[1:], method="lower"))
    return np.minimum(np.searchsorted(edges, x), len(edges) - 1), len(edges)


def _smallest(n: int) -> int:
    return max(15, int(0.05 * n))


def _turning_point(search: Search, base: str, x: Column, y: Column, use):
    """Share of `y` explained by a single cut of `x`, or 0 when a cut does not tell the story."""
    bins, size = in_bins(search.data.at(base, x)[use])
    values = search.data.at(base, y)[use]
    values = values - values.mean()
    sums, counts = np.bincount(bins, values, size), np.bincount(bins, minlength=size)
    square = float((values**2).sum())
    if size < 3 or not square:
        return 0.0, x, y
    share = float(stats.best_step(sums, counts, square, _smallest(len(values)))[0])
    free = float((sums**2 / np.maximum(counts, 1)).sum()) / square
    noise = (size - 1) / len(values)
    return (share if share >= 0.7 * (free - noise) else 0.0), x, y


def _add_threshold(search: Search, base: str, x: Column, y: Column, use, strength: float) -> None:
    data = search.data
    xs, ys = data.at(base, x)[use], data.at(base, y)[use]
    bins, size = in_bins(xs)
    units = _units(search, base, x, y, use)
    rng = stats.seeded(f"threshold:{x.id}>{y.id}")
    p = stats.step_chance(bins, ys, *units, size, _smallest(len(ys)), rng)

    def draw():
        cut = _exact_cut(xs, ys)
        after = xs > cut
        name, title = words.inline(x.label), words.inline(y.label)
        facts = [
            fact("cut", f"Limite de {name}", cut, x.format),
            fact("until", f"Média de {title} até o limite", ys[~after].mean(), mean_format(y)),
            fact("after", f"Média de {title} acima do limite", ys[after].mean(), mean_format(y)),
            fact("rows_after", f"{words.label(base)} acima do limite", int(after.sum()), "integer"),
        ]
        whole = x.format in ("integer", "percent") and bool((xs % 1 == 0).all())
        points = _points(xs, ys, x, y, cut)
        for point, side in points:
            point["highlight"] = bool(side)
        return facts, {
            "type": "strip",
            "x": axis(x.label, x.format),
            "y": axis(y.label, y.format),
            "data": [point for point, _ in points],
            "marks": [mark(cut + 0.5 if whole else cut, f"mais de {with_unit(cut, x)}")],
        }

    search.found.append(
        Candidate("threshold", base, [x, y], strength, p, len(xs), draw, subject=x, measure=y)
    )


def _exact_cut(x: np.ndarray, y: np.ndarray) -> float:
    edges, bins = np.unique(x, return_inverse=True)
    sums, counts = np.bincount(bins, y), np.bincount(bins)
    at = int(stats.best_step(sums, counts, float((y**2).sum()), _smallest(len(y)))[1])
    low, high = float(edges[at]), float(edges[at + 1])
    if (edges % 1 == 0).all():
        return int(low)
    for digits in range(-6, 8):  # The roundest number between the two sides.
        value = math.ceil(low * 10**digits) / 10**digits
        if low <= value < high:
            return value
    return low


def _add_relation(search: Search, base: str, x: Column, y: Column, use, rho: float, ranks) -> None:
    data = search.data
    xs, ys = data.at(base, x)[use], data.at(base, y)[use]
    units = _units(search, base, x, y, use)
    rng = stats.seeded(f"relation:{x.id}>{y.id}")
    p = stats.correlation_chance(ranks[base, x.key][use], ranks[base, y.key][use], *units, rng)

    def draw():
        name, title = words.inline(x.label), words.inline(y.label)
        edges, counts = np.unique(xs, return_counts=True)
        enough = edges[counts >= max(5, 0.01 * len(xs))]
        if len(edges) <= MAX_SHOWN and len(enough) > 1:
            low, high = enough[0], enough[-1]
            ends = (xs == low, xs == high)
            where = (f"no menor valor de {name}", f"no maior valor de {name}")
            names = (f"Menor valor de {name}", f"Maior valor de {name}")
        else:
            low, high = np.quantile(xs, 0.25), np.quantile(xs, 0.75)
            ends = (xs <= low, xs >= high)
            where = (f"na faixa mais baixa de {name}", f"na faixa mais alta de {name}")
            names = (f"Faixa mais baixa de {name}: até", f"Faixa mais alta de {name}: a partir de")
        facts = [
            fact(
                "direction",
                f"Quando {name} aumenta, {title}",
                "aumenta" if rho > 0 else "diminui",
                "text",
            ),
            fact("low", names[0], low, x.format),
            fact("mean_low", f"Média de {title} {where[0]}", ys[ends[0]].mean(), mean_format(y)),
            fact("high", names[1], high, x.format),
            fact("mean_high", f"Média de {title} {where[1]}", ys[ends[1]].mean(), mean_format(y)),
        ]
        return facts, {
            "type": "scatter",
            "x": axis(x.label, x.format),
            "y": axis(y.label, y.format),
            "data": [point for point, _ in _points(xs, ys, x, y, None)],
            "marks": [],
        }

    search.found.append(
        Candidate("relation", base, [x, y], abs(rho), p, len(xs), draw, subject=x, measure=y)
    )


def _points(xs, ys, x: Column, y: Column, cut: float | None) -> list[tuple[dict, int]]:
    """Rows grouped by position, at most 500 points. Each point says how many rows it holds."""
    side = np.zeros(len(xs), dtype=int) if cut is None else (xs > cut).astype(int)
    x_cell, y_cell = (np.unique(v, return_inverse=True)[1] for v in (xs, ys))
    cells = np.unique(np.column_stack((x_cell, y_cell)), axis=0, return_inverse=True)
    exact = len(cells[0]) <= 500
    if not exact:
        x_cell, y_cell = _grid(xs, 24), _grid(ys, 19)
        cells = np.unique(np.column_stack((x_cell, y_cell, side)), axis=0, return_inverse=True)
    which = cells[1].ravel()
    counts = np.bincount(which)
    mean_x, mean_y = np.bincount(which, xs) / counts, np.bincount(which, ys) / counts
    sides = np.bincount(which, side) / counts

    def place(value: float, column: Column) -> float | int:
        format = column.format if exact and column.format != "text" else mean_format(column)
        return rounded(value, format)

    return [
        (
            {"x": place(mean_x[i], x), "y": place(mean_y[i], y), "value": int(counts[i])},
            round(sides[i]),
        )
        for i in np.lexsort((mean_y, mean_x))
    ]


def _grid(values: np.ndarray, size: int) -> np.ndarray:
    """Equal steps over almost all rows. A few extreme ones share the first and last step."""
    low, high = np.quantile(values, [0.005, 0.995])
    step = (high - low) / size or 1
    return np.clip((values - low) // step, 0, size - 1).astype(int)


# --- two groups -------------------------------------------------------------------------------------


def group_pairs(search: Search) -> None:
    data = search.data
    columns = [c for t in data.tables for c in data.of(t, "group", "place")[:MAX_COLUMNS]]
    for base, a, b in _pairs(search, columns):
        codes_a, codes_b = data.at(base, a), data.at(base, b)
        use = (codes_a >= 0) & (codes_b >= 0)
        for codes in (codes_a, codes_b):
            counts = np.bincount(codes[codes >= 0], minlength=1)
            use &= counts[np.maximum(codes, 0)] >= max(20, 0.01 * len(codes))
        if use.sum() < MIN_ROWS or min(len(np.unique(c[use])) for c in (codes_a, codes_b)) < 2:
            continue
        joint = _table(codes_a[use], codes_b[use], len(data.levels[a.key]), len(data.levels[b.key]))
        if determines(joint) or determines(joint.T):
            continue
        search.tests += 1
        _add_cross(search, base, a, b, use, joint)


def _table(a: np.ndarray, b: np.ndarray, n_a: int, n_b: int) -> np.ndarray:
    return np.bincount(a * n_b + b, minlength=n_a * n_b).reshape(n_a, n_b)


def determines(joint: np.ndarray) -> bool:
    """Each row level has one column level, as each city has one region."""
    return joint.max(1).sum() >= 0.95 * joint.sum() and (joint.sum(0) > 0).sum() > 1


def _cell_correlation(joint: np.ndarray) -> np.ndarray:
    """For each cell, the correlation between "is this row level" and "is this column level"."""
    n, rows, cols = joint.sum(), joint.sum(1, keepdims=True), joint.sum(0, keepdims=True)
    with np.errstate(divide="ignore", invalid="ignore"):
        size = np.sqrt(rows * (n - rows) * cols * (n - cols).astype(float))
        return np.nan_to_num((joint * n - rows * cols) / size)


def _gap(joint: np.ndarray, row: int, col: int) -> tuple[float, float]:
    inside = joint[row, col] / joint[row].sum()
    rest = np.delete(joint, row, 0)
    return float(inside), float(rest[:, col].sum() / rest.sum())


def _add_cross(search: Search, base: str, a: Column, b: Column, use, joint: np.ndarray) -> None:
    data = search.data
    link = _cell_correlation(joint)
    row, col = max(
        np.ndindex(link.shape), key=lambda i: (round(abs(link[i]), 6), link[i] > 0, -i[0], -i[1])
    )
    sides = {"a": _gap(joint, row, col), "b": _gap(joint.T, col, row)}
    gaps = {k: abs(v[0] - v[1]) for k, v in sides.items()}
    # A place describes who; otherwise the side with the larger contrast reads better.
    swap = a.role != "place" and (b.role == "place" or gaps["b"] > gaps["a"] + 1e-9)
    if swap:
        a, b, joint, row, col = b, a, joint.T, col, row
    inside, outside = sides["b" if swap else "a"]
    expected = joint[row].sum() * joint[:, col].sum() / joint.sum()
    strength = abs(float(link.T[row, col] if swap else link[row, col]))
    if strength < MIN_CROSS or abs(inside - outside) < MIN_GAP or expected < 5:
        return

    codes = [data.at(base, c)[use] for c in (a, b)]
    units = _units(search, base, a, b, use)
    rng = stats.seeded(f"category_cross:{a.id}>{b.id}")
    p = stats.cross_chance(*codes, *joint.shape, *units, rng)

    def draw():
        rows, cols = data.levels[a.key], data.levels[b.key]
        facts = [
            fact("group", a.label, rows[row], "text"),
            fact("category", b.label, cols[col], "text"),
            fact("share", f"Parte de {cols[col]} em {rows[row]}", 100 * inside, "percent"),
            fact("elsewhere", f"Parte de {cols[col]} no restante", 100 * outside, "percent"),
            fact("rows", f"{words.label(base)} em {rows[row]}", int(joint[row].sum()), "integer"),
        ]
        share = 100 * joint / np.maximum(joint.sum(1, keepdims=True), 1)
        shown_rows = _shown(joint.sum(1), row)
        shown_cols = sorted(_shown(joint.sum(0), col))
        shown_rows.sort(key=lambda r: (-share[r, col], rows[r]))
        cells = [
            {
                "x": cols[c],
                "y": rows[r],
                "value": rounded(share[r, c], "percent"),
                "highlight": (r, c) == (row, col),
            }
            for r in shown_rows
            for c in shown_cols
        ]
        return facts, {
            "type": "heatmap",
            "x": axis(b.label, "text"),
            "y": axis(a.label, "text"),
            "data": cells,
            "marks": [],
        }

    search.found.append(
        Candidate(
            "category_cross",
            base,
            [a, b],
            strength,
            p,
            int(joint.sum()),
            draw,
            subject=a,
            measure=b,
            breadth=len(data.levels[a.key]) + len(data.levels[b.key]),
        )
    )


def _shown(counts: np.ndarray, *always: int) -> list[int]:
    """The most common levels, and the ones the finding is about."""
    order = [int(i) for i in np.argsort(-counts, kind="stable") if counts[i] > 0]
    first = [i for i in order if i in always]
    return (first + [i for i in order if i not in always])[:MAX_SHOWN]


# --- a measure by group -----------------------------------------------------------------------------


def group_measures(search: Search) -> None:
    data = search.data
    groups = [c for t in data.tables for c in data.of(t, "group", "place")[:MAX_COLUMNS]]
    measures = [c for t in data.tables for c in search.measures(t)[:MAX_COLUMNS]]
    for group in groups:
        for measure in measures:
            for base in data.bases((group.table, measure.table)):
                _add_difference(search, base, group, measure)


def _add_difference(search: Search, base: str, group: Column, measure: Column) -> None:
    data = search.data
    codes, values = data.at(base, group), data.at(base, measure)
    use, size = (codes >= 0) & np.isfinite(values), len(data.levels[group.key])
    counts = np.bincount(codes[use], minlength=size)
    use &= counts[np.maximum(codes, 0)] >= max(10, 0.01 * use.sum())
    counts = np.bincount(codes[use], minlength=size)
    n, levels = int(counts.sum()), np.flatnonzero(counts)
    if n < MIN_ROWS or len(levels) < 2:
        return
    search.tests += 1
    codes, values = codes[use], values[use]
    center = values - values.mean()
    sums = np.bincount(codes, center, size)
    share = float(stats.share_between(sums, counts, (center**2).sum()))
    # Many groups explain something by chance. This takes that part out.
    share = 1 - (1 - share) * (n - 1) / max(n - len(levels), 1)
    if share < MIN_CORRELATION**2:
        return
    rng = stats.seeded(f"group_difference:{group.id}>{measure.id}")
    p = stats.difference_chance(
        codes, values, *_units(search, base, group, measure, use), size, rng
    )
    # The group furthest from the others, and the one at the other end.
    means = values.mean() + sums[levels] / counts[levels]
    rest = values.mean() - sums[levels] / (n - counts[levels])
    # Two groups are equally far from each other: then it is the last one, as in Não and Sim.
    distance = np.round(np.abs(means - rest), 9)
    far = int(np.flatnonzero(distance == distance.max())[-1])
    top, rest_mean = int(levels[far]), float(rest[far])
    end = int(means.argmin() if means[far] > rest_mean else means.argmax())
    other = int(levels[end])

    def draw():
        names, title = data.levels[group.key], words.inline(measure.label)
        format = mean_format(measure)
        facts = [
            fact("group", group.label, names[top], "text"),
            fact("mean", f"Média de {title} em {names[top]}", means[far], format),
            fact("elsewhere", f"Média de {title} no restante", rest_mean, format),
            fact("other_end", f"{group.label} na outra ponta", names[other], "text"),
            fact("mean_other_end", f"Média de {title} em {names[other]}", means[end], format),
            fact("overall", f"Média geral de {title}", values.mean(), format),
        ]
        points = []
        for k in _shown(counts, top, other):
            low, high = np.quantile(values[codes == k], [0.25, 0.75])
            points.append(
                {
                    "x": names[k],
                    "y": rounded(values[codes == k].mean(), format),
                    "low": rounded(low, format),
                    "high": rounded(high, format),
                    "value": int(counts[k]),
                    "highlight": k == top,
                }
            )
        points.sort(key=lambda point: (-point["y"], point["x"]))
        overall = rounded(values.mean(), format)
        return facts, {
            "type": "interval",
            "x": axis(group.label, "text"),
            "y": axis(measure.label, format),
            "data": points,
            "marks": [
                {"axis": "y", "at": overall, "label": f"média geral: {with_unit(overall, measure)}"}
            ],
        }

    search.found.append(
        Candidate(
            "group_difference",
            base,
            [group, measure],
            math.sqrt(share),
            p,
            n,
            draw,
            subject=group,
            measure=measure,
            breadth=size,
            level=top,
        )
    )
