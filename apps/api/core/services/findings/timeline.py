"""Findings about time: a series that changes, or one group that changes and the others do not."""

from __future__ import annotations

import calendar
import math
from dataclasses import dataclass
from datetime import date, timedelta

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
)
from core.services.findings.dataset import Column

MIN_PERIODS = 8
MAX_PERIODS = 240
MIN_SIDE = 3
MIN_CHANGE = 0.25
MIN_FIT = 0.5
MIN_GROUP_STEP = 0.3
MAX_SHOWN = 12


@dataclass(frozen=True)
class Periods:
    """Whole months, or whole weeks when there are few months. Broken ends are left out."""

    of_row: np.ndarray  # Position of each row, -1 when outside.
    starts: list[date]
    monthly: bool

    @property
    def name(self) -> str:
        return "mês" if self.monthly else "semana"

    def text(self, at: int) -> str:
        return words.day(self.starts[at], whole_month=self.monthly)


def periods(days: np.ndarray) -> Periods | None:
    filled = days[days >= 0]
    if len(filled) < 30:
        return None
    first, last = (date.fromordinal(int(d)) for d in (filled.min(), filled.max()))
    monthly = (last.year - first.year) * 12 + last.month - first.month + 1 >= MIN_PERIODS
    if monthly:
        when = (np.maximum(days, 1) - 719163).astype("datetime64[D]").astype("datetime64[M]")
        number = when.astype(int)
        low = (first.year - 1970) * 12 + first.month - 1
        high = (last.year - 1970) * 12 + last.month - 1
        # A month that starts late or ends early would look like a drop.
        low += first.day > 3
        high -= last.day < calendar.monthrange(last.year, last.month)[1] - 2
        starts = [date(1970 + m // 12, m % 12 + 1, 1) for m in range(low, high + 1)]
    else:
        number = (days - 1) // 7  # Day 1 of year 1 is a Monday.
        low = (first.toordinal() - 1) // 7 + (first.weekday() > 0)
        high = (last.toordinal() - 1) // 7 - (last.weekday() < 6)
        starts = [date.fromordinal(1) + timedelta(weeks=w) for w in range(low, high + 1)]
    if not MIN_PERIODS <= len(starts) <= MAX_PERIODS:
        return None
    inside = (days >= 0) & (number >= low) & (number <= high)
    return Periods(np.where(inside, number - low, -1), starts, monthly)


def over_time(search: Search) -> None:
    data = search.data
    calendars = {}
    for table in data.tables:
        for time in data.of(table, "time")[:1]:
            if found := periods(data.values[time.key]):
                calendars[table] = (time, found)
    for table, (time, when) in calendars.items():
        _rows_series(search, table, time, when)
    for base in data.tables:
        near = sorted(
            (t for t in data.routes[base] if t in calendars),
            key=lambda t: (len(data.routes[base][t][0]), t),
        )
        if not near:
            continue
        time, when = calendars[near[0]]
        rows = data.rows(base, time)
        at = np.where(rows < 0, -1, when.of_row[rows])
        for measure in search.measures(base):
            _measure_series(search, base, time, when, at, measure)
            for table in data.routes[base]:
                for group in data.of(table, "group", "place"):
                    _one_group(search, base, time, when, at, measure, group)


# --- a series ---------------------------------------------------------------------------------------


def _rows_series(search: Search, home: str, time: Column, when: Periods) -> None:
    """How many rows there are in each period, in total and for each group."""
    data, size = search.data, len(when.starts)
    counts = np.bincount(when.of_row[when.of_row >= 0], minlength=size).astype(float)
    _add_series(search, home, [time], when, counts, words.label(home), "integer", int(counts.sum()))
    groups = [c for t in data.tables for c in data.of(t, "group", "place")]
    for group in groups:
        for base in data.bases((home, group.table)):
            rows, codes = data.rows(base, time), data.at(base, group)
            at = np.where(rows < 0, -1, when.of_row[rows])
            use = (at >= 0) & (codes >= 0)
            levels = data.levels[group.key]
            table = np.bincount(codes[use] * size + at[use], minlength=len(levels) * size)
            table = table.reshape(-1, size).astype(float)
            for code, (level, series) in enumerate(zip(levels, table, strict=True)):
                if series.sum() >= max(30, 2 * size):
                    title, n = f"{words.label(base)}: {level}", int((codes == code).sum())
                    rest = table.sum(0) - series
                    _add_series(
                        search, base, [time, group], when, series, title, "integer", n, level, rest
                    )


def _measure_series(search, base: str, time: Column, when: Periods, at, measure: Column) -> None:
    values = search.data.at(base, measure)
    use, size = (at >= 0) & np.isfinite(values), len(when.starts)
    counts = np.bincount(at[use], minlength=size)
    if counts.min() < 5:
        return
    series = np.bincount(at[use], values[use], size)
    title, format = f"Total de {words.inline(measure.label)}", measure.format
    if not measure.adds_up:
        series = series / counts
        title, format = f"Média de {words.inline(measure.label)}", mean_format(measure)
    _add_series(search, base, [time, measure], when, series, title, format, int(use.sum()))


def _add_series(
    search: Search, base: str, columns: list[Column], when: Periods, series: np.ndarray,
    title: str, format: str, n: int, level: str | None = None, rest: np.ndarray | None = None,
) -> None:  # fmt: skip
    search.tests += 2  # A step and a trend.
    size = len(series)
    square = float(((series - series.mean()) ** 2).sum())
    if not square or series.min() < 0:
        return
    order = np.arange(size)
    step, cut = stats.best_step(series, np.ones(size), float((series**2).sum()), MIN_SIDE)
    step, cut = float(step), int(cut) + 1
    line = stats.correlation(order.astype(float), series) ** 2
    trend = line >= step
    end = max(MIN_SIDE, size // 4)
    sides = (slice(None, end), slice(-end, None)) if trend else (slice(None, cut), slice(cut, None))
    before, after = (series[side] for side in sides)
    change = _change(before, after)
    fit = max(step, line)
    if fit < MIN_FIT or abs(change) < MIN_CHANGE:
        return
    # When all groups move together, the total tells it once.
    if rest is not None and _change(*(rest[side] for side in sides)) / change > 0.5:
        return
    rng = stats.seeded(f"change:{'>'.join(c.id for c in columns)}:{base}:{level}")
    if trend:
        p = stats.correlation_chance(order.astype(float), series, None, order, rng)
    else:
        p = stats.step_chance(order, series, None, order, size, MIN_SIDE, rng)

    def draw():
        mean = "decimal" if format == "integer" else format
        per = f"{title} por {when.name}"
        facts = [fact("group", columns[1].label, level, "text")] if level is not None else []
        if trend:
            facts += [
                fact("from", "Primeiro período", when.starts[0], "date"),
                fact("to", "Último período", when.starts[-1], "date"),
                fact("before", f"{per}, no começo", before.mean(), mean),
                fact("after", f"{per}, no fim", after.mean(), mean),
            ]
        else:
            facts += [
                fact("since", "Desde", when.starts[cut], "date"),
                fact("before", f"{per}, antes", before.mean(), mean),
                fact("after", f"{per}, depois", after.mean(), mean),
            ]
        marks = [] if trend else [mark(when.starts[cut].isoformat(), when.text(cut))]
        data = [
            {
                "x": day.isoformat(),
                "y": rounded(value, format),
                "highlight": bool(not trend and i >= cut),
            }
            for i, (day, value) in enumerate(zip(when.starts, series, strict=True))
        ]
        return facts, {
            "type": "line",
            "x": axis(when.name.capitalize(), "date"),
            "y": axis(title, format),
            "data": data,
            "marks": marks,
        }

    other = columns[1] if len(columns) > 1 else None
    search.found.append(
        Candidate(
            "change_over_time",
            base,
            columns,
            math.sqrt(fit) * abs(change),
            p,
            n,
            draw,
            subject=other if level is not None else None,
            measure=None if level is not None else other,
            when=None if trend else when.starts[cut],
        )
    )


def _change(before: np.ndarray, after: np.ndarray) -> float:
    """From -1 to 1: -0.5 is half of what it was, 0.5 is twice as much."""
    return float(after.mean() - before.mean()) / max(before.mean(), after.mean(), 1e-12)


# --- one group changes ------------------------------------------------------------------------------


def _one_group(search, base: str, time: Column, when: Periods, at, measure: Column, group: Column):
    data, size = search.data, len(when.starts)
    values, codes = data.at(base, measure), data.at(base, group)
    levels, use = data.levels[group.key], (at >= 0) & (codes >= 0) & np.isfinite(values)
    if use.sum() < 60 or len(levels) < 2:
        return
    cell, n_cells = codes[use] * size + at[use], len(levels) * size
    sums = np.bincount(cell, values[use], n_cells).reshape(-1, size)
    counts = np.bincount(cell, minlength=n_cells).reshape(-1, size)
    square = np.bincount(codes[use], values[use] ** 2, len(levels))
    big = counts.sum(1) >= 60
    search.tests += int(big.sum())
    shares, cuts = stats.best_step(sums, counts, square, 20)
    best = None
    for i in np.flatnonzero(big & (shares >= MIN_GROUP_STEP**2)):
        cut = int(cuts[i]) + 1
        if not MIN_SIDE <= cut <= size - MIN_SIDE:
            continue
        with np.errstate(divide="ignore", invalid="ignore"):
            before = sums[:, :cut].sum(1) / counts[:, :cut].sum(1)
            after = sums[:, cut:].sum(1) / counts[:, cut:].sum(1)
        seen = np.minimum(counts[:, :cut].sum(1), counts[:, cut:].sum(1)) >= 5
        rest = np.delete(np.arange(len(levels)), i)
        others = [sums[rest][:, part].sum() / max(counts[rest][:, part].sum(), 1)
                  for part in (slice(None, cut), slice(cut, None))]  # fmt: skip
        change = after[i] - before[i]
        # When everyone changes alike, it is a change over time and not of this group.
        if seen[rest].sum() == 0 or abs(others[1] - others[0]) > 0.5 * abs(change):
            continue
        if best is None or shares[i] > best[0]:
            best = (float(shares[i]), i, cut, before, after, seen, others)
    if best is None:
        return
    share, i, cut, before, after, seen, others = best
    inside = np.flatnonzero(use & (codes == i))
    rng = stats.seeded(f"before_after:{time.id}>{measure.id}:{group.id}")
    p = stats.step_chance(at[inside], values[inside], None, inside, size, 20, rng)

    def draw():
        title, format = words.inline(measure.label), mean_format(measure)
        facts = [
            fact("group", group.label, levels[i], "text"),
            fact("since", "Desde", when.starts[cut], "date"),
            fact("before", f"Média de {title} antes", before[i], format),
            fact("after", f"Média de {title} depois", after[i], format),
            fact("others_before", f"Média de {title} antes, no restante", others[0], format),
            fact("others_after", f"Média de {title} depois, no restante", others[1], format),
        ]
        order = [k for k in np.argsort(-counts.sum(1), kind="stable") if seen[k]][:MAX_SHOWN]
        if i not in order:
            order[-1] = i
        points = [
            {
                "x": levels[k],
                "y": rounded(before[k], format),
                "value": rounded(after[k], format),
                "highlight": bool(k == i),
            }
            for k in sorted(order, key=lambda k: (-before[k], levels[k]))
        ]
        return facts, {
            "type": "dumbbell",
            "x": axis(group.label, "text"),
            "y": axis(f"Média de {title}", format),
            "data": points,
            "marks": [],
        }

    search.found.append(
        Candidate(
            "before_after",
            base,
            [time, measure, group],
            math.sqrt(share),
            p,
            int(use.sum()),
            draw,
            subject=group,
            measure=measure,
            when=when.starts[cut],
            breadth=len(levels),
        )
    )
