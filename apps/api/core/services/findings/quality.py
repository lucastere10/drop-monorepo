"""Problems in the data, with exact counts."""

from __future__ import annotations

import math
from dataclasses import dataclass, field

import numpy as np

from core.services.findings import words
from core.services.findings.dataset import Column, Dataset, keys

# Values that should appear once in a register. Names repeat by chance, so they are not here.
_UNIQUE = ("cpf", "cnpj", "email", "phone")
MOSTLY = 0.95


@dataclass(frozen=True)
class Issue:
    code: str
    columns: list[tuple[str, str]]
    total: int
    message: str
    # Rows with the problem, in the first column's table. Kept so tests can check which ones.
    rows: np.ndarray = field(repr=False)

    @property
    def count(self) -> int:
        return len(self.rows)

    def write(self) -> dict:
        return {
            "code": self.code,
            "columns": [f"{t}.{c}" for t, c in self.columns],
            "count": self.count,
            "total": self.total,
            "message": self.message,
        }


def find_issues(data: Dataset) -> list[Issue]:
    found = [
        *_missing_match(data),
        *_wrong_values(data),
        *_duplicates(data),
        *_empty(data),
        *_spelling(data),
    ]
    return [issue for issue in found if issue.count]


def _name(data: Dataset, column: tuple[str, str]) -> str:
    return data.columns[column].label


def _missing_match(data: Dataset) -> list[Issue]:
    out = []
    for link in data.links:
        child, parent = (link.child, link.child_column), (link.parent, link.parent_column)
        met = data.routes[link.child][link.parent][1]
        if data.routes[link.child][link.parent][0] != (link,):
            continue
        filled = data.tables[link.child][link.child_column].notna().to_numpy()
        size = data.size(link.child)
        here, there = words.label(link.child), words.label(link.parent)
        out.append(
            Issue(
                "missing_match",
                [child, parent],
                size,
                f"{here} com {words.inline(_name(data, child))} que não existe em {there}",
                np.flatnonzero(filled & (met < 0)),
            )
        )
        # A client may never have bought, but an order should have a payment. If far fewer rows
        # are left out than chance would leave, having a match is the rule.
        owners = data.size(link.parent)
        alone = np.setdiff1d(np.arange(owners), met[met >= 0])
        by_chance = owners * math.exp(-(met >= 0).sum() / owners)
        if len(alone) < 0.25 * by_chance:
            out.append(
                Issue(
                    "missing_match",
                    [parent, child],
                    owners,
                    f"{there} sem registro em {here}",
                    alone,
                )
            )
    return out


def _duplicates(data: Dataset) -> list[Issue]:
    out = []
    linked = {(k.child, k.child_column) for k in data.links} | {
        (k.parent, k.parent_column) for k in data.links
    }
    for table, df in data.tables.items():
        options = []
        for column in data.of(table, "identifier"):
            kind = column.protected or next((t for t in column.tokens if t in _UNIQUE), None)
            if column.key not in linked and kind not in _UNIQUE:
                continue
            values = keys(df[column.name])
            again = np.flatnonzero((values.duplicated() & values.notna()).to_numpy())
            if len(again) and len(again) <= (1 - MOSTLY) * values.notna().sum():
                rank = -1 if column.key in linked else _UNIQUE.index(kind)
                options.append((rank, column, again))
        seen: set[int] = set()
        for _, column, again in sorted(options, key=lambda o: (o[0], o[1].name)):
            # The same client twice repeats the CPF, the email and the phone: one problem.
            if not set(again) <= seen:
                message = f"{column.label} repetido em {words.label(table)}"
                out.append(Issue("duplicate", [column.key], len(df), message, again))
            seen |= set(again)
        if not any(table in (k.child, k.parent) for k in data.links) and not seen:
            again = np.flatnonzero(df.duplicated().to_numpy())
            columns = [
                c.key for c in data.columns.values() if c.table == table and not c.calculated
            ]
            if columns:
                message = f"Linhas inteiras repetidas em {words.label(table)}"
                out.append(Issue("duplicate", columns, len(df), message, again))
    return out


def _empty(data: Dataset) -> list[Issue]:
    out = []
    for column in data.columns.values():
        if not column.calculated:
            df = data.tables[column.table]
            message = f"{words.label(column.table)} sem {words.inline(column.label)}"
            rows = np.flatnonzero(df[column.name].isna().to_numpy())
            out.append(Issue("empty_values", [column.key], len(df), message, rows))
    return out


def _spelling(data: Dataset) -> list[Issue]:
    return [
        Issue(
            "different_spelling",
            [(s.table, s.column)],
            data.size(s.table),
            f"{_name(data, (s.table, s.column))} com grafias diferentes em {words.label(s.table)}",
            s.rows,
        )
        for s in data.spellings
    ]


# --- amounts that should agree ----------------------------------------------------------------------


def _wrong_values(data: Dataset) -> list[Issue]:
    out = []
    for key, amount in data.expected.items():
        gap = np.abs(data.values[key] - amount)
        columns = [key, *data.columns[key].parts]
        message = f"{_name(data, key)} diferente de quantidade vezes preço em {words.label(key[0])}"
        out.append(Issue("value_mismatch", columns, len(gap), message, np.flatnonzero(gap > 0.02)))
    for lines in [c for c in data.columns.values() if c.parts]:
        for link in data.links:
            if link.child == lines.table:
                out += _against_lines(data, lines, link.parent)
    return out


def _against_lines(data: Dataset, lines: Column, owner: str) -> list[Issue]:
    """Compare the sum of the lines of each order with its total and with what was paid."""
    rows = data.routes[lines.table][owner][1]
    amount = data.values[lines.key]
    use = (rows >= 0) & np.isfinite(amount)
    size = data.size(owner)
    count = np.bincount(rows[use], minlength=size)
    total = np.bincount(rows[use], np.round(amount[use], 2), size)
    total[count == 0] = np.nan
    # Rounding each line or only the total gives a difference of up to half a cent per line.
    slack = 0.005 * count + 0.006
    out = []
    for other in data.columns.values():
        direct = [k for k in data.links if k.child == other.table and k.parent == owner]
        if not other.adds_up or other.format != "currency" or other.calculated:
            continue
        if other.table == lines.table or (other.table != owner and not direct):
            continue
        at = data.routes[other.table][owner][1]
        value = data.values[other.key]
        known = (at >= 0) & np.isfinite(value) & np.isfinite(total[at])
        each = known & (np.abs(value - total[at]) > slack[at])
        # A purchase paid in parts only agrees when the parts are added up.
        paid = np.bincount(at[known], value[known], size)
        some = np.bincount(at[known], minlength=size) > 0
        summed = some & (np.abs(paid - total) > slack)
        by_row, by_sum = each.sum() / max(known.sum(), 1), summed.sum() / max(some.sum(), 1)
        wrong, n = (each, len(value)) if by_row <= by_sum else (summed[at] & known, len(value))
        if known.sum() < 20 or min(by_row, by_sum) > 0.2:
            continue
        message = (
            f"{words.label(other.table)} com valor diferente da soma de {words.label(lines.table)}"
        )
        out.append(
            Issue("value_mismatch", [other.key, *lines.parts], n, message, np.flatnonzero(wrong))
        )
    return out
