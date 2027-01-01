"""The statistics behind a finding. Only numpy, which pandas already brings.

Every p-value comes from shuffling. `units` are what gets shuffled: rows, or the products, clients
or months that own the value. A product attribute repeated in 7,000 sales is 40 facts, not 7,000.
"""

from __future__ import annotations

import math
import zlib

import numpy as np

SHUFFLES = 400
MIN_UNITS = 8
_CELLS = 4_000_000


def seeded(key: str) -> np.random.Generator:
    """The same finding always gets the same shuffles."""
    return np.random.default_rng(zlib.crc32(key.encode()))


def _shuffles(n_units: int, rng: np.random.Generator):
    """Index matrices of shape (some shuffles, n_units), in pieces that fit in memory."""
    left = SHUFFLES
    while left:
        size = min(left, max(1, _CELLS // n_units))
        yield rng.permuted(np.tile(np.arange(n_units, dtype=np.int32), (size, 1)), axis=1)
        left -= size


def p_value(observed: float, chance: np.ndarray, n_units: int) -> float:
    """How often chance does as well as the data.

    With 400 shuffles the smallest countable p is 1/401, too coarse to correct for hundreds of
    tests. Beyond that, a gamma curve with the mean and variance of the shuffles gives the tail
    (Wilson-Hilferty), which errs on the side of a larger p.
    """
    if n_units < MIN_UNITS:
        return 1.0
    beaten = int((chance >= observed - 1e-12).sum())
    counted = (beaten + 1) / (len(chance) + 1)
    if beaten >= 5:
        return counted
    mean, var = float(chance.mean()), float(chance.var())
    if mean <= 0 or var <= 0:
        return counted
    shape, scale = mean**2 / var, var / mean
    spread = 1 / (9 * shape)
    z = ((observed / (shape * scale)) ** (1 / 3) - (1 - spread)) / math.sqrt(spread)
    tail = 0.5 * math.erfc(z / math.sqrt(2))
    orders = math.factorial(n_units) if n_units < 15 else 1e12
    return float(min(counted, max(tail, 1 / orders, 1e-9)))


def adjust(p_values: list[float], n_tests: int) -> np.ndarray:
    """Benjamini-Hochberg. Tests left out of the list count as p = 1."""
    p = np.asarray(p_values, dtype=float)
    if not len(p):
        return p
    order = np.argsort(p, kind="stable")
    scaled = p[order] * n_tests / np.arange(1, len(p) + 1)
    out = np.empty(len(p))
    out[order] = np.minimum.accumulate(scaled[::-1])[::-1]
    return np.minimum(out, 1.0)


def one_hot(codes: np.ndarray, size: int) -> np.ndarray:
    out = np.zeros((len(codes), size), dtype=np.float32)
    out[np.arange(len(codes)), codes] = 1
    return out


# --- a step: one mean up to a cut, another after it ---------------------------------------------


def best_step(sums, counts, square, smallest: int):
    """Best cut between ordered bins. Returns the share of variance it explains and its index.

    `sums` and `counts` have the bins in the last axis; `square` is the sum of y².
    """
    left_n, left_s = np.cumsum(counts, -1)[..., :-1], np.cumsum(sums, -1)[..., :-1]
    n, s = np.sum(counts, -1)[..., None], np.sum(sums, -1)[..., None]
    right_n, right_s = n - left_n, s - left_s
    with np.errstate(divide="ignore", invalid="ignore"):
        between = left_s**2 / left_n + right_s**2 / right_n - s**2 / n
        share = between / (np.asarray(square)[..., None] - s**2 / n)
    share = np.where((left_n >= smallest) & (right_n >= smallest), np.nan_to_num(share), 0.0)
    return share.max(-1), share.argmax(-1)


def step_chance(bins, y, units_x, units_y, n_bins: int, smallest: int, rng) -> float:
    """Shuffle test for `best_step`."""

    def share(sums, counts, square):
        return best_step(sums, counts, square, smallest)[0]

    return _bins_chance(share, bins, y, units_x, units_y, n_bins, rng)


# --- a measure that differs between groups ------------------------------------------------------


def share_between(sums, counts, square):
    """Share of variance explained by the groups, which are in the last axis."""
    n, s = np.sum(counts, -1), np.sum(sums, -1)
    with np.errstate(divide="ignore", invalid="ignore"):
        between = np.nan_to_num(sums**2 / counts).sum(-1) - s**2 / n
        return np.nan_to_num(between / (square - s**2 / n))


def difference_chance(codes, y, units_x, units_y, n_groups: int, rng) -> float:
    """Shuffle test for `share_between`."""
    return _bins_chance(share_between, codes, y, units_x, units_y, n_groups, rng)


def _bins_chance(share, bins, y, units_x, units_y, n_bins: int, rng) -> float:
    """The worst p over what can be shuffled: who owns the value, and who owns the bin."""
    y = y - y.mean()
    square, worst = (y**2).sum(), 0.0
    observed = float(
        share(np.bincount(bins, y, n_bins), np.bincount(bins, minlength=n_bins), square)
    )
    if units_y is not None:
        ids, unit = np.unique(units_y, return_inverse=True)
        value = np.zeros(len(ids), dtype=np.float32)
        value[unit] = y
        table = np.bincount(unit * n_bins + bins, minlength=len(ids) * n_bins)
        table = table.reshape(len(ids), n_bins).astype(np.float32)
        weight, counts = table.sum(1), table.sum(0).astype(float)
        chance = []
        for index in _shuffles(len(ids), rng):
            drawn = value[index]
            chance.append(share((drawn @ table).astype(float), counts, drawn**2 @ weight))
        worst = max(worst, p_value(observed, np.concatenate(chance), len(ids)))
    if units_x is not None:
        ids, unit = np.unique(units_x, return_inverse=True)
        place = np.zeros(len(ids), dtype=int)
        place[unit] = bins
        slots = one_hot(place, n_bins)
        total = np.bincount(unit, y).astype(np.float32)
        weight, chance = np.bincount(unit).astype(np.float32), []
        for index in _shuffles(len(ids), rng):
            sums = (total[index] @ slots).astype(float)
            counts = (weight[index] @ slots).astype(float)
            chance.append(share(sums, counts, np.full(len(index), square)))
        worst = max(worst, p_value(observed, np.concatenate(chance), len(ids)))
    return worst


# --- two measures that move together ------------------------------------------------------------


def ranks(values: np.ndarray) -> np.ndarray:
    """Average ranks; empty stays empty."""
    out = np.full(len(values), np.nan)
    ok = np.isfinite(values)
    _, unit, counts = np.unique(values[ok], return_inverse=True, return_counts=True)
    out[ok] = (np.cumsum(counts) - (counts - 1) / 2)[unit]
    return out


def correlation(x: np.ndarray, y: np.ndarray) -> float:
    x, y = x - x.mean(), y - y.mean()
    size = math.sqrt(float((x @ x) * (y @ y)))
    return float(x @ y) / size if size > 0 else 0.0


def correlation_chance(x, y, units_x, units_y, rng) -> float:
    """Shuffle test for the squared correlation of `x` and `y` (ranks)."""
    observed, worst = correlation(x, y) ** 2, 0.0
    for own, other, units in ((x, y, units_x), (y, x, units_y)):
        if units is None:
            continue
        ids, unit = np.unique(units, return_inverse=True)
        other = other - other.mean()
        value = np.zeros(len(ids))
        value[unit] = own - own.mean()
        value, pull = value.astype(np.float32), np.bincount(unit, other).astype(np.float32)
        weight, chance = np.bincount(unit).astype(np.float32), []
        for index in _shuffles(len(ids), rng):
            drawn = value[index]
            spread = drawn**2 @ weight - (drawn @ weight) ** 2 / len(x)
            size = np.maximum(spread * float(other @ other), 1e-12)
            chance.append((drawn @ pull).astype(float) ** 2 / size)
        worst = max(worst, p_value(observed, np.concatenate(chance), len(ids)))
    return worst


# --- two groups ---------------------------------------------------------------------------------


def chi_square(table: np.ndarray) -> np.ndarray:
    rows, cols = table.sum(-1, keepdims=True), table.sum(-2, keepdims=True)
    expected = rows * cols / table.sum((-1, -2), keepdims=True)
    with np.errstate(divide="ignore", invalid="ignore"):
        return np.nan_to_num((table - expected) ** 2 / expected).sum((-1, -2))


def cross_chance(a, b, n_a: int, n_b: int, units_a, units_b, rng) -> float:
    """Shuffle test for the chi-square of two groups."""
    joint = np.bincount(a * n_b + b, minlength=n_a * n_b).reshape(n_a, n_b).astype(float)
    observed, worst = float(chi_square(joint)), 0.0
    for own, n_own, other, n_other, units in (
        (a, n_a, b, n_b, units_a),
        (b, n_b, a, n_a, units_b),
    ):
        if units is None:
            continue
        ids, unit = np.unique(units, return_inverse=True)
        code = np.zeros(len(ids), dtype=int)
        code[unit] = own
        profile = np.bincount(unit * n_other + other, minlength=len(ids) * n_other)
        profile = profile.reshape(len(ids), n_other).astype(np.float32)
        chance = []
        for index in _shuffles(len(ids), rng):
            drawn = code[index]
            tables = np.stack([(drawn == k).astype(np.float32) @ profile for k in range(n_own)], 1)
            chance.append(chi_square(tables.astype(float)))
        worst = max(worst, p_value(observed, np.concatenate(chance), len(ids)))
    return worst


# --- a few owners of most of the total ------------------------------------------------------------


def top_share(totals: np.ndarray, top: int) -> np.ndarray:
    ordered = -np.sort(-totals, -1)
    return ordered[..., :top].sum(-1) / np.maximum(ordered.sum(-1), 1e-12)


def top_chance(amounts: np.ndarray, n_owners: int, top: int, rng) -> np.ndarray:
    """Share of the top owners when each amount goes to an owner drawn at random."""
    return np.array(
        [
            float(
                top_share(
                    np.bincount(rng.integers(0, n_owners, len(amounts)), amounts, n_owners), top
                )
            )
            for _ in range(SHUFFLES)
        ]
    )
