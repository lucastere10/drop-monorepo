"""A possible finding, before the correction for the number of tests and the removal of repeats."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import date
from functools import cached_property
from typing import Any

import numpy as np

from core.services.findings import words
from core.services.findings.dataset import Column, Dataset

_DECIMALS = {"integer": 0, "decimal": 2, "percent": 1, "currency": 2}


def rounded(value: float, format: str) -> float | int:
    out = round(float(value), _DECIMALS.get(format, 2))
    return int(out) if out == int(out) else out


def mean_format(column: Column) -> str:
    """The mean of a whole number is not a whole number."""
    return "decimal" if column.format in ("integer", "text") else column.format


def fact(id: str, label: str, value: Any, format: str) -> dict[str, Any]:
    if format not in ("text", "date"):
        value = rounded(value, format)
    elif isinstance(value, date):
        value = value.isoformat()
    return {"id": id, "label": label, "value": value, "format": format}


def axis(label: str, format: str) -> dict[str, str]:
    return {"label": label, "format": format}


def mark(at: float | str, label: str) -> dict[str, Any]:
    return {"axis": "x", "at": at, "label": label}


def with_unit(value: float, column: Column) -> str:
    text = words.number(value)
    if column.format == "currency":
        return f"R$ {text}"
    if column.format == "percent":
        return f"{text}%"
    unit = next((words.UNITS[t] for t in column.tokens if t in words.UNITS), "")
    return f"{text} {unit}".strip()


@dataclass
class Candidate:
    kind: str
    base: str
    columns: list[Column]
    strength: float
    p: float
    n: int
    # Facts and chart, made only for what survives.
    draw: Callable[[], tuple[list[dict], dict]]
    # What the finding is about, to recognise a repeat.
    subject: Column | None = None
    measure: Column | None = None
    when: date | None = None
    breadth: int = 0
    # Which level of the group stands out, in a difference between groups.
    level: int = -1

    @property
    def id(self) -> str:
        names = [c.id for c in self.columns]
        if self.kind == "before_after":
            return f"{self.kind}:{names[0]}>{names[1]}:{names[2]}"
        return f"{self.kind}:{'>'.join(names)}"


@dataclass
class Search:
    """What the detectors share: the data, how many tests were made, and what they found."""

    data: Dataset
    tests: int = 0
    found: list[Candidate] = field(default_factory=list)
    # Rank correlation of every pair of measures seen together.
    together: dict[frozenset, float] = field(default_factory=dict)

    @cached_property
    def copies(self) -> dict[tuple[str, str], tuple[str, str]]:
        """Measures a table repeats from a linked one, such as the price in each sale."""
        out = {}
        for base in self.data.tables:
            for own in self.data.of(base, "measure"):
                mine = self.data.at(base, own)
                for table in self.data.routes[base]:
                    for other in self.data.of(table, "measure") if table != base else ():
                        theirs = self.data.at(base, other)
                        both = np.isfinite(mine) & np.isfinite(theirs)
                        if both.sum() > 20 and (mine[both] == theirs[both]).mean() > 0.9:
                            out.setdefault(own.key, other.key)
        return out

    def measures(self, table: str) -> list[Column]:
        return [c for c in self.data.of(table, "measure") if c.key not in self.copies]

    def sources(self, column: Column) -> set[tuple[str, str]]:
        """The column and everything it is calculated from."""
        keys = {column.key, *column.parts}
        return keys | {self.copies[k] for k in keys if k in self.copies}

    def near(self, a: Column, b: Column, least: float) -> bool:
        if self.sources(a) & self.sources(b):
            return True
        return abs(self.together.get(frozenset((a.key, b.key)), 0)) >= least
