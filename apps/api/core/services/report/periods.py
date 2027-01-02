"""Periods that the data covers only in part.

Six months of 2025 against all of 2026 gives a right sum and a wrong idea. Code finds the periods
that are not complete and does the same sum again with the days that all of them have. An answer that
compares one of them has to say so.
"""

from __future__ import annotations

import calendar
import re
from collections.abc import Iterable
from dataclasses import dataclass
from datetime import date
from typing import Any

import pandas as pd

from core.services.findings.words import MONTHS

# A first sale on January 4 does not make the year incomplete.
MISSING = 0.1
# Two days of each month say nothing about the month.
LEAST = 0.25
# Next to this many others, a period that is not complete hardly changes which one is the largest.
FEW = 4

_ORDER = ("primeiro", "segundo", "terceiro", "quarto")
# How many months each kind has, from the longest.
_KINDS = {"year": 12, "half": 6, "quarter": 3, "month": 1}


@dataclass(frozen=True, order=True)
class Period:
    kind: str
    start: date

    @classmethod
    def around(cls, kind: str, day: date) -> Period:
        size = _KINDS[kind]
        return cls(kind, date(day.year, (day.month - 1) // size * size + 1, 1))

    @property
    def end(self) -> date:
        month = self.start.month + _KINDS[self.kind] - 1
        return date(self.start.year, month, calendar.monthrange(self.start.year, month)[1])

    @property
    def number(self) -> int:
        """1 to 12 for a month, 1 or 2 for a half, and 1 for any year."""
        return (self.start.month - 1) // _KINDS[self.kind] + 1

    @property
    def label(self) -> str:
        year = self.start.year
        if self.kind == "year":
            return str(year)
        if self.kind == "month":
            return f"{MONTHS[self.number - 1]} de {year}"
        name = {"half": "semestre", "quarter": "trimestre"}[self.kind]
        return f"{_ORDER[self.number - 1]} {name} de {year}"


@dataclass(frozen=True)
class Coverage:
    """The first and the last day of a date column."""

    first: date
    last: date

    def incomplete(self) -> list[Period]:
        ends = {Period.around(kind, day) for kind in _KINDS for day in (self.first, self.last)}
        return sorted(
            (p for p in ends if self._share(p) < 1 - MISSING),
            key=lambda p: (-_KINDS[p.kind], p.start),
        )

    def _share(self, period: Period) -> float:
        days = (min(period.end, self.last) - max(period.start, self.first)).days + 1
        return days / ((period.end - period.start).days + 1)

    def notice(self, period: Period) -> str:
        """What is missing, ready to read."""
        first, last = (f"{day:%d/%m/%Y}" for day in (self.first, self.last))
        late, early = self.first > period.start, self.last < period.end
        when = (
            f"vão de {first} a {last}"
            if late and early
            else f"começam em {first}"
            if late
            else f"vão até {last}"
        )
        return f"os dados de {period.label} só {when}"


@dataclass(frozen=True)
class SameDays:
    """The days that every year, or every month, has in the data."""

    kind: str
    # Month and day for a year, and 1 and the day for a month.
    since: tuple[int, int]
    until: tuple[int, int]

    @property
    def label(self) -> str:
        if self.kind == "month":
            return f"do dia {self.since[1]} ao dia {self.until[1]} de cada mês"
        first, last = (
            f"{'1º' if day == 1 else day} de {MONTHS[month - 1]}"
            for month, day in (self.since, self.until)
        )
        return f"de {first} a {last} de cada ano"

    def where(self, column: str) -> str:
        """The same, in SQL."""
        name = _quoted(column)
        if self.kind == "month":
            return f"day({name}) BETWEEN {self.since[1]} AND {self.until[1]}"
        first, last = (f"'{month:02d}-{day:02d}'" for month, day in (self.since, self.until))
        return f"strftime({name}, '%m-%d') BETWEEN {first} AND {last}"


def _quoted(name: str) -> str:
    return '"' + name.replace('"', '""') + '"'


def only_same_days(sql: str, days: dict[str, SameDays]) -> str:
    """The query with each of these tables, as in "pedidos.data", cut to the days in common."""
    filters: dict[str, list[str]] = {}
    for name, same in days.items():
        table, column = name.rsplit(".", 1)
        filters.setdefault(table, []).append(same.where(column))
    cut = ", ".join(
        f"{_quoted(table)} AS (\n  SELECT * FROM {_quoted(table)}\n  WHERE {' AND '.join(parts)}\n)"
        for table, parts in filters.items()
    )
    # A query that already starts with WITH gets one more part in front.
    rest = re.sub(r"^\s*with\b\s*", "", sql, count=1, flags=re.IGNORECASE)
    return f"WITH {cut}{', ' if rest != sql else chr(10)}{rest.strip()}"


def same_days(cover: Coverage, kind: str) -> SameDays | None:
    """None when there is nothing to compare, or too little in common."""
    if kind not in ("year", "month"):
        return None
    first, last = (Period.around(kind, day) for day in (cover.first, cover.last))
    partial = {p for p in cover.incomplete() if p.kind == kind}
    if first == last or not partial:
        return None

    def place(day: date) -> tuple[int, int]:
        return (day.month if kind == "year" else 1, day.day)

    since = place(cover.first) if first in partial else (1, 1)
    until = place(cover.last) if last in partial else (12 if kind == "year" else 1, 31)
    days = (until[0] - since[0]) * 30.4 + until[1] - since[1] + 1
    whole = 365 if kind == "year" else 30.4
    return SameDays(kind, since, until) if days >= LEAST * whole else None


def compared_kind(sql: str, rows: list[list[Any]]) -> str:
    """What a query puts side by side: "year", "month" or something else."""
    shown = in_rows(rows)
    if shown and (kind := next(iter(shown)).kind) in ("year", "month"):
        return kind
    # Without a column of periods, as in sum(case when year = 2025 ...). A query that only goes from
    # one year to another has the two years as well, and compares nothing.
    years = set(re.findall(r"(?<!\d)(?:19|20)\d\d(?!\d)", sql))
    apart = re.search(r"\b(?:case|filter|if)\b", sql, re.IGNORECASE) or (
        len(re.findall(r"\bselect\b", sql, re.IGNORECASE)) > 1
    )
    return "year" if len(years) > 1 and apart else ""


def coverage(sql: str, tables: dict[str, pd.DataFrame]) -> dict[str, Coverage]:
    """The date columns that a query uses."""

    def used(name: str) -> bool:
        return re.search(rf"(?<!\w){re.escape(name)}(?!\w)", sql, re.IGNORECASE) is not None

    out = {}
    for table, df in tables.items():
        if not used(table):
            continue
        for column in df.select_dtypes("datetime").columns:
            days = df[column].dropna()
            if used(str(column)) and len(days):
                out[f"{table}.{column}"] = Coverage(days.min().date(), days.max().date())
    return out


# --- which periods are compared ---------------------------------------------------------------------


def in_rows(rows: Iterable[Iterable[Any]]) -> set[Period]:
    """The periods that a query put side by side: years, or the first day of each month."""
    return set(_side_by_side(rows))


def _side_by_side(rows: Iterable[Iterable[Any]]) -> list[Period]:
    """The period of each row, or nothing when the rows are about something else. The first column
    that has them counts: the others may be the first and the last day of each period."""
    for column in zip(*rows, strict=True):
        found = [_period(cell) for cell in column]
        if None in found or len(set(found)) < 2:
            continue
        if all(p.kind == "day" for p in found):
            starts = [p.start for p in found]
            kind = next((k for k in _KINDS if all(Period.around(k, d).start == d for d in starts)), "")
            if not kind:
                continue
            found = [Period(kind, d) for d in starts]
        if len({p.kind for p in found}) == 1:
            return found
    return []


def relevant(cover: Coverage, rows: list[list[Any]]) -> list[Period]:
    """The incomplete periods that matter for these rows. When the rows show their periods, only
    those: a year that starts in July says nothing about two months of spring."""
    shown = in_rows(rows)
    return [p for p in cover.incomplete() if not shown or p in shown]


def largest(columns: list[str], rows: list[list[Any]]) -> dict[str, str]:
    """Which period has the largest value of each column, so nobody has to compare the numbers."""
    shown = _side_by_side(rows)
    if len(shown) != len(set(shown)):  # Several rows for each period: there is no single winner.
        return {}
    out = {}
    for name, values in zip(columns, zip(*rows, strict=True), strict=True):
        numbers = [v for v in values if isinstance(v, (int, float)) and not isinstance(v, bool)]
        if shown and len(numbers) == len(shown) and not all(_period(v) for v in values):
            out[name] = shown[max(range(len(numbers)), key=numbers.__getitem__)].label
    return out


def _period(cell: Any) -> Period | None:
    """ "day" is a date whose kind depends on the others of the same column."""
    if isinstance(cell, float) and cell.is_integer():
        cell = int(cell)
    if isinstance(cell, bool) or not isinstance(cell, (int, str)):
        return None
    text = str(cell)
    if re.fullmatch(r"(?:19|20)\d\d", text):
        return Period("year", date(int(text), 1, 1))
    if re.fullmatch(r"(?:19|20)\d\d-(?:0[1-9]|1[0-2])", text):
        return Period("month", date(int(text[:4]), int(text[5:]), 1))
    try:
        return Period("day", date.fromisoformat(text[:10]))
    except ValueError:
        pass
    # As an AI writes it in a query: "2º semestre de 2025".
    for kind, names in in_text(text).items():
        number, year = next(iter(names))
        if len(names) == 1 and year and kind != "year":
            return Period(kind, date(year, (number - 1) * _KINDS[kind] + 1, 1))
    return None


_DATES = re.compile(r"\d{1,2}/\d{1,2}/\d{2,4}|\d{4}-\d{2}-\d{2}")
_NUMBERED = r"(?:primeir[oa]|segund[oa]|terceir[oa]|quart[oa]|[1-4][ºo°])"
_NAMED = {
    "half": re.compile(rf"({_NUMBERED})\s+semestre(?:\s+de\s+(\d{{4}}))?", re.IGNORECASE),
    "quarter": re.compile(rf"({_NUMBERED})\s+trimestre(?:\s+de\s+(\d{{4}}))?", re.IGNORECASE),
    "month": re.compile(rf"\b({'|'.join(MONTHS)})\b(?:\s+de\s+(\d{{4}}))?", re.IGNORECASE),
}
_YEAR = re.compile(r"(?<![\d.,])(?:19|20)\d\d(?![\d.,]*\d)")


def in_text(text: str) -> dict[str, set[tuple[int, int | None]]]:
    """For each kind, the number of the period and its year, when the text says it."""
    text = _DATES.sub(" ", text)
    out: dict[str, set[tuple[int, int | None]]] = {}
    for kind, pattern in _NAMED.items():
        for name, year in pattern.findall(text):
            out.setdefault(kind, set()).add((_number(kind, name), int(year) if year else None))
        text = pattern.sub(" ", text)
    for year in _YEAR.findall(text):
        out.setdefault("year", set()).add((1, int(year)))
    return out


def _number(kind: str, name: str) -> int:
    name = name.lower()
    if kind == "month":
        return MONTHS.index(name) + 1
    return int(name[0]) if name[0].isdigit() else [o[:5] for o in _ORDER].index(name[:5]) + 1


# The answer already says that something is missing, or compares only what can be compared.
_SAID = re.compile(
    r"incomplet|parcia(?:l|is)|só\s+(?:começ|t[eê]m|h[áa]|v[ãa]o|vai|cobre|inclu|exist)"
    r"|(?:começ|termin)[^.]{0,40}\b(?:em|no|na)\b|mesm[oa]s?\s+(?:meses|mês|período|intervalo)"
    r"|(?:só|apenas|somente)[^.]{0,40}(?:meses|mês|semestre|trimestre|dias|metade)",
    re.IGNORECASE,
)


def unfair(
    answer: str, queries: Iterable[tuple[dict[str, Coverage], list[list[Any]]]]
) -> list[tuple[Period, Coverage]]:
    """The incomplete periods that the answer compares with others, without saying so."""
    if _SAID.search(answer):
        return []
    said = in_text(answer)
    out: dict[Period, Coverage] = {}
    for covered, rows in queries:
        shown = in_rows(rows)
        for cover in covered.values():
            for period in cover.incomplete():
                names = said.get(period.kind, set())
                named = names & {(period.number, period.start.year), (period.number, None)}
                beside = period in shown and len(shown) <= FEW
                if (named and (len(names) > 1 or period in shown)) or (names and beside):
                    out.setdefault(period, cover)
    # A year that is not complete explains its halves and quarters too.
    longest = max((_KINDS[p.kind] for p in out), default=0)
    return [(p, c) for p, c in out.items() if _KINDS[p.kind] == longest]


def notice(found: list[tuple[Period, Coverage]]) -> str:
    said = "; ".join(cover.notice(period) for period, cover in found)
    return f"{said[0].upper()}{said[1:]}, então a comparação não é entre períodos iguais."


def compares_incomplete(rows: Iterable[Iterable[Any]], covered: dict[str, Coverage]) -> bool:
    """For a chart: one of its periods has less data than the others."""
    shown = in_rows(rows)
    return any(p in shown for cover in covered.values() for p in cover.incomplete())

