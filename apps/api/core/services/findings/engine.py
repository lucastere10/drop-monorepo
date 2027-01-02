"""Find what is worth telling in several linked tables. Same data, same answer.

Order of work: understand the columns and links, try every crossing, keep what is both strong and
unlikely to be chance after counting how many crossings were tried, and tell each story once.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass

import numpy as np
import pandas as pd

from core.services.findings import dataset, stats, words
from core.services.findings.candidate import Candidate, Search
from core.services.findings.concentration import concentration
from core.services.findings.dataset import Column
from core.services.findings.health import health
from core.services.findings.pairs import (
    determines,
    group_measures,
    group_pairs,
    in_bins,
    measure_pairs,
)
from core.services.findings.quality import Doubt, Issue, check, write
from core.services.findings.timeline import over_time

ALPHA = 0.01


@dataclass(frozen=True)
class Analysis:
    findings: list[dict]
    quality: list[dict]
    # How many crossings were tried. The p-values are corrected for this number.
    tests: int
    # The grade of the data, what passed and what could not be checked, as in the report contract.
    health: dict


def analyze(tables: dict[str, pd.DataFrame], manifest: dict | None = None) -> Analysis:
    """`tables` already typed. `manifest` is the protected-upload one, when there is one.

    Findings follow contracts/finding.schema.json and come ordered by strength.
    """
    data = dataset.build({t: df for t, df in tables.items() if len(df)}, manifest)
    checks = check(data)
    for name in sorted(t for t, df in tables.items() if not len(df)):
        what, why = f"a tabela {words.label(name)}", "ela veio sem linhas"
        checks.doubts.append(Doubt("empty_values", what, why, 2))
    search = Search(data)
    for detector in (measure_pairs, group_pairs, group_measures, over_time, concentration):
        detector(search)
    corrected = stats.adjust([c.p for c in search.found], search.tests)
    solid = [
        (c, float(p))
        for c, p in zip(search.found, corrected, strict=True)
        if p <= ALPHA and not _arithmetic(search, c)
    ]
    kept = _once(search, solid)
    findings, taken = [], set()
    for candidate, p in sorted(kept, key=lambda o: (-round(o[0].strength, 4), o[0].id)):
        finding = _write(data, candidate, p, checks.issues)
        if finding["id"] in taken:  # Two names that only differ in accents or symbols.
            finding["id"] += f":{len(taken)}"
        taken.add(finding["id"])
        findings.append(finding)
    quality = [write(data, issue) for issue in checks.issues]
    return Analysis(findings, quality, search.tests, health(checks))


def _write(data: dataset.Dataset, candidate: Candidate, p: float, issues: list[Issue]) -> dict:
    facts, chart = candidate.draw()
    return {
        "version": 1,
        "id": candidate.id,
        "kind": candidate.kind,
        "columns": [d for c in candidate.columns for d in c.describe()],
        "strength": round(min(candidate.strength, 1.0), 3),
        "p_value": float(f"{p:.2g}"),
        "n": candidate.n,
        "facts": facts,
        "chart": chart,
        "caveats": _caveats(data, candidate, issues),
    }


def _caveats(data: dataset.Dataset, candidate: Candidate, issues: list[Issue]) -> list[str]:
    used = {k for c in candidate.columns for k in ({c.key, *c.parts} if c.calculated else {c.key})}
    for column in candidate.columns:
        for link in data.routes[candidate.base].get(column.table, ((),))[0]:
            used |= {(link.child, link.child_column), (link.parent, link.parent_column)}
    out = []
    if candidate.n < 100:
        out.append("small_sample")
    if any(data.tables[t][n].isna().mean() >= 0.2 for t, n in used if n in data.tables[t]):
        out.append("many_empty_values")
    if candidate.kind in ("threshold", "relation"):
        out.append("not_a_cause")
    if any(
        i.code != "empty_values" and i.level and used & set(i.columns) and i.share >= 0.05
        for i in issues
    ):
        out.append("depends_on_quality_issue")
    return out


def _arithmetic(search: Search, c: Candidate) -> bool:
    """Cost follows price, and price is part of revenue: true, and it says nothing."""
    if c.kind not in ("threshold", "relation"):
        return False
    for whole, other in ((c.measure, c.subject), (c.subject, c.measure)):
        for part in whole.parts:
            part = search.copies.get(part, part)
            if abs(search.together.get(frozenset((part, other.key)), 0)) >= 0.9:
                return True
    return False


# --- each story once --------------------------------------------------------------------------------


def _once(search: Search, solid: list[tuple[Candidate, float]]) -> list[tuple[Candidate, float]]:
    """Among findings that tell the same story, keep the closest and broadest of the strong ones."""
    left = sorted(solid, key=lambda o: (-o[0].strength, o[0].id))
    hierarchy = _Hierarchy(search)
    kept = []
    while left:
        strongest = left[0][0]
        same = [
            o for o in left if o[0] is strongest or _repeats(search, hierarchy, strongest, o[0])
        ]
        good = [o for o in same if o[0].strength >= 0.85 * strongest.strength]
        kept.append(
            min(
                good,
                key=lambda o: (
                    search.data.distance(o[0].base, *o[0].columns),
                    o[0].breadth,
                    -o[0].strength,
                    o[0].id,
                ),
            )
        )
        left = [o for o in left if not any(o is s for s in same)]
    return kept


def _repeats(search: Search, same_group: Callable, a: Candidate, b: Candidate) -> bool:
    if {a.kind, b.kind} <= {"threshold", "relation"}:
        return _same_pair(search, (a.subject, a.measure), (b.subject, b.measure))
    if a.kind != b.kind:
        return False
    if a.kind == "category_cross":
        straight = same_group(a.subject, b.subject) and same_group(a.measure, b.measure)
        crossed = same_group(a.subject, b.measure) and same_group(a.measure, b.subject)
        return straight or crossed or _echoes(search.data, a, b)
    if a.kind == "concentration":
        return same_group(a.subject, b.subject)
    if a.kind == "group_difference":
        if same_group(a.subject, b.subject):
            alike = search.near(a.measure, b.measure, 0.95)
            return alike or _explains(search.data, a.measure, b)
        return a.measure.key == b.measure.key and _explains(search.data, a.subject, b)
    if (a.when is None) != (b.when is None) or (a.when and abs((a.when - b.when).days) > 31):
        return False
    if a.kind == "before_after":
        return same_group(a.subject, b.subject) and search.near(a.measure, b.measure, 0.4)
    if a.subject and b.subject:
        return same_group(a.subject, b.subject)
    if a.subject or b.subject:
        return False
    sums = [c.measure is None or c.measure.adds_up for c in (a, b)]
    return all(sums) or bool(a.measure and b.measure and search.near(a.measure, b.measure, 0.4))


def _echoes(data: dataset.Dataset, a: Candidate, b: Candidate) -> bool:
    """Whether `b` only repeats `a` through a third group.

    The Northeast buys more from one supplier because that supplier makes the category it prefers.
    If buyers elsewhere, with the same mix of categories, would show most of the contrast of `b`,
    then `b` says nothing new.
    """
    shared = {c.key for c in a.columns} & {c.key for c in b.columns}
    if len(shared) != 1:
        return False
    group = next(c for c in a.columns if c.key in shared)
    via = next(c for c in a.columns if c.key not in shared)
    other = next(c for c in b.columns if c.key not in shared)
    for base in data.bases((group.table, via.table, other.table)):
        g, v, o = (data.at(base, c) for c in (group, via, other))
        use = (g >= 0) & (v >= 0) & (o >= 0)
        size = [len(data.levels[c.key]) for c in (group, via, other)]
        cube = np.bincount(
            np.ravel_multi_index((g[use], v[use], o[use]), size), minlength=np.prod(size)
        )
        cube = cube.reshape(size).astype(float)
        mine = cube / np.maximum(cube.sum((1, 2), keepdims=True), 1)
        rest = cube.sum(0) - cube
        elsewhere = rest.sum(1) / np.maximum(rest.sum((1, 2)), 1)[:, None]
        by_mix = rest / np.maximum(rest.sum(2, keepdims=True), 1)
        gap = mine.sum(1) - elsewhere
        left = gap - ((mine.sum(2, keepdims=True) * by_mix).sum(1) - elsewhere)
        at = np.unravel_index(np.abs(gap * (cube.sum((1, 2)) >= 30)[:, None]).argmax(), gap.shape)
        return bool(abs(left[at]) <= 0.5 * abs(gap[at]))
    return False


def _explains(data: dataset.Dataset, via: Column, b: Candidate) -> bool:
    """Whether the difference in `b` is there only because of the column `via`.

    The North rates lower because it waits longer. If customers elsewhere, with the same waits,
    would give most of that difference, then the rating by region says nothing new.
    """
    for base in data.bases((via.table, b.subject.table, b.measure.table)):
        code, group = data.at(base, via), data.at(base, b.subject)
        values = data.at(base, b.measure)
        use = (group >= 0) & np.isfinite(values)
        use &= np.isfinite(code) if via.role == "measure" else code >= 0
        code, size = in_bins(code[use])
        mine, values = group[use] == b.level, values[use]
        if not mine.any() or mine.all():
            continue
        seen = np.bincount(code[~mine], minlength=size)
        usual = np.bincount(code[~mine], values[~mine], size) / np.maximum(seen, 1)
        known = mine & (seen[code] > 0)
        if known.sum() < 0.5 * mine.sum():
            continue
        gap = values[known].mean() - values[~mine].mean()
        return bool(abs(values[known].mean() - usual[code[known]].mean()) <= 0.5 * abs(gap))
    return False


def _same_pair(search: Search, a: tuple[Column, Column], b: tuple[Column, Column]) -> bool:
    """One column in common, and the other two almost the same, as price and cost are."""
    for one, two in (a, a[::-1]):
        for same, other in (b, b[::-1]):
            if search.sources(one) & search.sources(same) and search.near(two, other, 0.95):
                return True
    return False


class _Hierarchy:
    """Whether two groups say the same, as a city and its region do."""

    def __init__(self, search: Search):
        self.data = search.data
        self.known: dict[frozenset, bool] = {}

    def __call__(self, a, b) -> bool:
        if a.key == b.key:
            return True
        pair = frozenset((a.key, b.key))
        if pair not in self.known:
            self.known[pair] = any(
                self._same(base, a, b) for base in self.data.bases((a.table, b.table))
            )
        return self.known[pair]

    def _same(self, base: str, a, b) -> bool:
        x, y = self.data.at(base, a), self.data.at(base, b)
        use = (x >= 0) & (y >= 0)
        if not use.any():
            return False
        joint = np.bincount(
            x[use] * (y.max() + 1) + y[use], minlength=(x.max() + 1) * (y.max() + 1)
        ).reshape(x.max() + 1, y.max() + 1)
        return determines(joint) or determines(joint.T)
