"""Several tables seen as one: what each column is, and how the tables link."""

from __future__ import annotations

import re
from collections.abc import Iterable
from dataclasses import dataclass, field, replace
from datetime import date
from functools import cached_property

import numpy as np
import pandas as pd

from core.services.findings import words

MAX_LEVELS = 30
MAX_PLACES = 60
MAX_COLUMNS = 40
_MASKED = re.compile(r"^(pessoa|nome|cpf|cnpj|e-?mail|telefone|empresa) \d{3,}$", re.IGNORECASE)


@dataclass(frozen=True)
class Column:
    table: str
    name: str
    role: str  # measure, group, time, place or identifier
    format: str
    label: str
    protected: str | None = None
    # The columns it is the product of. `calculated` means no file has it.
    parts: tuple[tuple[str, str], ...] = ()
    calculated: bool = False

    @property
    def key(self) -> tuple[str, str]:
        return (self.table, self.name)

    @property
    def id(self) -> str:
        if self.calculated:
            return words.slug(self.name)
        return f"{words.slug(self.table)}.{words.slug(self.name)}"

    @property
    def tokens(self) -> list[str]:
        return words.tokens(self.name)

    @property
    def adds_up(self) -> bool:
        """Whether a sum of this measure means something, as in revenue but not in price."""
        found = set(self.tokens)
        named = bool(found & words.SUM_WORDS) and not found & words.RATE_WORDS
        return self.role == "measure" and (bool(self.parts) or named)

    def describe(self) -> list[dict[str, str]]:
        """As the contract lists it: a calculated column appears as the columns it comes from."""
        if self.calculated:
            return [{"table": t, "name": n, "role": "measure"} for t, n in self.parts]
        return [{"table": self.table, "name": self.name, "role": self.role}]


@dataclass(frozen=True)
class Link:
    """Each row of `child` points to at most one row of `parent`."""

    child: str
    child_column: str
    parent: str
    parent_column: str


@dataclass(frozen=True)
class Spelling:
    table: str
    column: str
    rows: np.ndarray


@dataclass
class Dataset:
    tables: dict[str, pd.DataFrame]
    columns: dict[tuple[str, str], Column]
    links: list[Link]
    spellings: list[Spelling]
    values: dict[tuple[str, str], np.ndarray] = field(default_factory=dict)
    levels: dict[tuple[str, str], list[str]] = field(default_factory=dict)
    # Quantity times price, for totals the file already has.
    expected: dict[tuple[str, str], np.ndarray] = field(default_factory=dict)
    # Columns with more than one spelling, as they were before it was fixed.
    written: dict[tuple[str, str], pd.Series] = field(default_factory=dict)

    def size(self, table: str) -> int:
        return len(self.tables[table])

    def of(self, table: str, *roles: str) -> list[Column]:
        return [c for c in self.columns.values() if c.table == table and c.role in roles]

    @cached_property
    def routes(self) -> dict[str, dict[str, tuple[tuple[Link, ...], np.ndarray]]]:
        """For each table, the tables it reaches: by which links, and which row each row meets.

        Only child to parent, so a route never multiplies rows. -1 means no match.
        """
        out = {}
        for start in self.tables:
            found = {start: ((), np.arange(self.size(start)))}
            queue = [start]
            while queue:
                here = queue.pop(0)
                path, rows = found[here]
                for link in self.links:
                    if link.child == here and link.parent not in found:
                        step = self._step(link)
                        found[link.parent] = ((*path, link), np.where(rows < 0, -1, step[rows]))
                        queue.append(link.parent)
            out[start] = found
        return out

    def _step(self, link: Link) -> np.ndarray:
        parent = keys(self.tables[link.parent][link.parent_column])
        first = ~parent.duplicated() & parent.notna()
        rows = pd.Series(np.flatnonzero(first), index=parent[first])
        child = keys(self.tables[link.child][link.child_column])
        return child.map(rows).fillna(-1).to_numpy(dtype=int)

    def bases(self, wanted: Iterable[str]) -> list[str]:
        """The closest tables where one row meets one row of every wanted table."""
        wanted = set(wanted)
        able = [t for t in self.tables if wanted <= self.routes[t].keys()]
        return [t for t in able if not any(o != t and o in self.routes[t] for o in able)]

    def at(self, base: str, column: Column) -> np.ndarray:
        """Values of a column seen from the rows of `base`: numbers, or codes with -1 for empty."""
        rows, own = self.rows(base, column), self.values[column.key]
        if base == column.table:
            return own
        empty = np.nan if own.dtype.kind == "f" else -1
        return np.where(rows < 0, empty, own[rows])

    def rows(self, base: str, column: Column) -> np.ndarray:
        return self.routes[base][column.table][1]

    def distance(self, base: str, *columns: Column) -> int:
        return sum(len(self.routes[base][c.table][0]) for c in columns)

    def label_of(self, table: str, key_column: str) -> np.ndarray:
        """A readable name for each row of a table, or its key when there is none."""
        df = self.tables[table]
        names = [
            c
            for c in self.of(table, "identifier", "group", "place")
            if not c.protected
            and not set(c.tokens) & words.ID_WORDS
            and not pd.api.types.is_numeric_dtype(df[c.name])
            and df[c.name].is_unique
        ]
        names.sort(key=lambda c: not set(c.tokens) & words.LABEL_WORDS)
        return df[names[0].name if names else key_column].astype(str).to_numpy()


def build(tables: dict[str, pd.DataFrame], manifest: dict | None = None) -> Dataset:
    described = {t["id"]: t["columns"] for t in (manifest or {}).get("tables", [])}
    frames, columns, spellings, written = {}, {}, [], {}
    for table in sorted(tables):
        about = {c["name"]: c for c in described.get(table, [])}
        df = _typed(tables[table], about)
        for name in df.columns:
            protection = (about.get(name) or {}).get("protection")
            column = _classify(df[name], table, name, (protection or {}).get("kind"))
            if column is None:
                continue
            columns[column.key] = column
            if column.role in ("group", "place"):
                unified, rows = _unify_spelling(df[name])
                if len(rows):
                    written[column.key] = df[name]
                    df[name] = unified
                    spellings.append(Spelling(table, name, rows))
        frames[table] = df
    links = find_links(frames, columns)
    for link in links:
        for key in ((link.child, link.child_column), (link.parent, link.parent_column)):
            if columns[key].role == "measure":
                columns[key] = Column(*key, "identifier", "text", words.label(key[1]))
    data = Dataset(frames, columns, links, spellings, written=written)
    for column in columns.values():
        _encode(data, column)
    _add_revenue(data)
    return data


def _typed(df: pd.DataFrame, about: dict) -> pd.DataFrame:
    df = df.reset_index(drop=True).copy()
    df.columns = [str(c).strip() for c in df.columns]
    df = df.loc[:, ~df.columns.duplicated()]
    for name in df.columns:
        values = df[name]
        text = not pd.api.types.is_numeric_dtype(values)
        known = (about.get(name) or {}).get("type") in ("date", "datetime")
        if pd.api.types.is_datetime64_any_dtype(values):
            if values.dt.tz is not None:
                df[name] = values.dt.tz_localize(None)
        elif text and (known or pd.api.types.infer_dtype(values) in ("date", "datetime")):
            df[name] = pd.to_datetime(values, errors="coerce")
        elif text and pd.api.types.infer_dtype(values) == "string":
            clean = values.str.strip()
            df[name] = clean.mask(clean == "")
    return df


# --- roles ------------------------------------------------------------------------------------------


def _classify(values: pd.Series, table: str, name: str, protected: str | None) -> Column | None:
    filled = values.dropna()
    found = set(words.tokens(name))
    title = words.label(name)

    def column(role: str, format: str = "text") -> Column:
        return Column(table, name, role, format, title, protected=protected)

    if not len(filled):
        return None
    if protected:
        return column("identifier")
    if pd.api.types.is_datetime64_any_dtype(values):
        return column("time", "date")
    distinct = filled.nunique()
    if pd.api.types.is_bool_dtype(filled) or set(filled.unique()) <= {0, 1}:
        return column("group") if distinct == 2 else None
    if pd.api.types.is_numeric_dtype(values):
        whole = bool((filled % 1 == 0).all())
        counter = whole and distinct == len(filled) >= 20 and np.ptp(filled) == len(filled) - 1
        if found & words.ID_WORDS or counter:
            return column("identifier")
        if distinct < 3 or found & words.COORDINATES or found <= words.YEAR_WORDS:
            return None
        return column("measure", _format(found, filled, whole))
    text = filled.astype(str)
    if text.str.match(_MASKED).mean() > 0.9:
        return column("identifier")
    if distinct > 3 and text.str.len().mean() > 25 and text.str.split().str.len().mean() >= 4:
        return None  # sentences
    if found & words.ID_WORDS:
        return column("identifier")
    place = bool(found & words.PLACE_WORDS) and "civil" not in found
    if distinct <= (MAX_PLACES if place else MAX_LEVELS):
        return column("place" if place else "group") if distinct > 1 else None
    return column("identifier")


def _format(found: set[str], values: pd.Series, whole: bool) -> str:
    if found & words.PERCENT_WORDS and values.abs().max() > 1:
        return "percent"
    if found & words.YEAR_WORDS:
        return "text"
    if found & words.MONEY_WORDS and not found & words.QUANTITY_WORDS:
        return "currency"
    return "integer" if whole else "decimal"


def _unify_spelling(values: pd.Series) -> tuple[pd.Series, np.ndarray]:
    """`SAO PAULO` and `S. Paulo` become `São Paulo`, the most common way to write it."""
    counts = values.dropna().astype(str).value_counts()
    # Abbreviations last: `M. Souza` may be Maria or Mario, and must not swallow both.
    ordered = sorted(counts.index, key=lambda v: (bool(re.search(r"\w\. ?\w", v)), -counts[v], v))
    chosen: dict[str, str] = {}
    for text in ordered:
        alike = {main for main in chosen.values() if _same_name(text, main)}
        chosen[text] = alike.pop() if len(alike) == 1 else text
    changed = {text: main for text, main in chosen.items() if text != main}
    if not changed:
        return values, np.array([], dtype=int)
    rows = np.flatnonzero(values.isin(list(changed)))
    return values.replace(changed), rows


def _same_name(a: str, b: str) -> bool:
    left, right = (_name_parts(v) for v in (a, b))
    if not left or len(left) != len(right):
        return False

    def same(x: str, y: str) -> bool:
        if x.strip(".") == y.strip("."):
            return True
        short, long = sorted((x, y), key=len)
        return short.endswith(".") and long.startswith(short[:-1]) and len(left) > 1

    return all(same(x, y) for x, y in zip(left, right, strict=True))


def _name_parts(text: str) -> list[str]:
    """Only separators between words are ignored, so `A+` and `A-` stay different."""
    spaced = re.sub(r"(?<=\w)\.(?=\w)", ". ", words.plain(text))
    return re.sub(r"(?<=\w)[-_/](?=\w)", " ", spaced).split()


# --- links ------------------------------------------------------------------------------------------


def keys(values: pd.Series) -> pd.Series:
    """Values ready to compare across tables: `12`, `12.0` and ` 12 ` are the same key."""
    if pd.api.types.is_numeric_dtype(values) and not pd.api.types.is_bool_dtype(values):
        numbers = pd.to_numeric(values, errors="coerce").astype("float64")
        if (numbers.dropna() % 1 == 0).all():
            return numbers.astype("Int64").astype("string")
        return pd.Series(pd.NA, index=values.index, dtype="string")
    return values.astype("string").str.strip().str.casefold()


def entity(table: str, column: str) -> str:
    """What a key names: `pedidos.id`, `id_pedido` and `pedidoId` are all about `pedido`."""
    rest = [words.singular(w) for w in words.tokens(column) if w not in words.GENERIC_ID_WORDS]
    return " ".join(rest or [words.singular(w) for w in words.tokens(table)])


def find_links(
    tables: dict[str, pd.DataFrame], columns: dict[tuple[str, str], Column]
) -> list[Link]:
    usable = {}
    for (table, name), column in columns.items():
        if column.role == "time" or (column.role == "measure" and column.format != "integer"):
            continue
        values = keys(tables[table][name]).dropna()
        if len(values):
            numeric = pd.api.types.is_numeric_dtype(tables[table][name])
            usable[table, name] = (values, set(values), numeric, column)

    options = []
    for (parent, parent_name), (p_values, p_set, p_number, p_column) in usable.items():
        unique = len(p_set) / len(tables[parent])
        if unique < 0.98 or len(p_set) < 2 or p_column.role == "measure":
            continue
        for (child, child_name), (_, c_set, c_number, c_column) in usable.items():
            if child == parent or c_number != p_number:
                continue
            inside = len(c_set & p_set) / len(c_set)
            named = entity(child, child_name) == entity(parent, parent_name)
            # Small whole numbers fit inside any list of ids, so numbers need the name to agree.
            enough = inside >= 0.5 if named else inside >= 0.9 and not c_number and len(c_set) >= 5
            if not enough or (c_column.role == "measure" and not named):
                continue
            own_key = entity(parent, parent_name) == entity(parent, "id")
            score = (unique == 1, round(inside, 2), named, own_key, unique)
            options.append((score, Link(child, child_name, parent, parent_name)))

    options.sort(key=lambda o: ([-float(s) for s in o[0]], repr(o[1])))
    chosen: list[Link] = []
    for _, link in options:
        pointed = any((o.child, o.child_column) == (link.child, link.child_column) for o in chosen)
        joined = any((o.child, o.parent) == (link.child, link.parent) for o in chosen)
        if not pointed and not joined and not _reaches(chosen, link.parent, link.child):
            chosen.append(link)
    return sorted(chosen, key=lambda o: (o.child, o.child_column))


def _reaches(links: list[Link], start: str, end: str) -> bool:
    return start == end or any(_reaches(links, o.parent, end) for o in links if o.child == start)


# --- values -----------------------------------------------------------------------------------------


def _encode(data: Dataset, column: Column) -> None:
    values = data.tables[column.table][column.name]
    if column.role == "measure":
        data.values[column.key] = pd.to_numeric(values, errors="coerce").to_numpy(
            "float64", na_value=np.nan
        )
    elif column.role == "time":
        days = values.to_numpy("datetime64[D]")
        since_year_one = days.astype("int64") + date(1970, 1, 1).toordinal()
        data.values[column.key] = np.where(np.isnat(days), -1, since_year_one)
    else:
        if pd.api.types.is_bool_dtype(values) or pd.api.types.is_numeric_dtype(values):
            if column.role == "group":
                values = values.map({0: "Não", 1: "Sim"})
            else:
                values = keys(values)
        codes, levels = pd.factorize(values.astype("string"), sort=True)
        data.values[column.key] = codes
        data.levels[column.key] = [str(v) for v in levels]


def _add_revenue(data: Dataset) -> None:
    """Quantity times unit price, less the discount, when no column already has it."""
    found = []
    for table in data.tables:
        own = data.of(table, "measure")
        quantity = _named(own, words.QUANTITY_WORDS)
        if quantity is None:
            continue
        near = sorted(data.routes[table], key=lambda t: (len(data.routes[table][t][0]), t))
        price = next((p for t in near if (p := _price(data.of(t, "measure")))), None)
        if price is None or len(data.routes[table][price.table][0]) > 1:
            continue
        amount = data.values[quantity.key] * data.at(table, price)
        parts = [quantity.key, price.key]
        discount = _named(own, words.DISCOUNT_WORDS)
        if discount and discount.format == "percent":
            amount = amount * (1 - np.nan_to_num(data.values[discount.key]) / 100)
            parts.append(discount.key)
        elif discount and np.nanmax(data.values[discount.key]) <= 1:
            amount = amount * (1 - np.nan_to_num(data.values[discount.key]))
            parts.append(discount.key)
        parts = tuple(parts)
        for column in own:
            gap = np.abs(data.values[column.key] - amount)
            if column.key not in parts and column.format != "percent" and (gap < 0.02).mean() > 0.8:
                data.columns[column.key] = replace(column, parts=parts, format="currency")
                data.expected[column.key] = amount
                break
        else:
            found.append((table, parts, amount))
    for table, parts, amount in found:
        name = "receita" if len(found) == 1 else f"receita {table}"
        column = Column(
            table, name, "measure", "currency", words.label(name), parts=parts, calculated=True
        )
        data.columns[column.key] = column
        data.values[column.key] = amount


def _named(columns: list[Column], wanted: frozenset[str]) -> Column | None:
    return next((c for c in columns if set(c.tokens) & wanted), None)


def _price(columns: list[Column]) -> Column | None:
    prices = [c for c in columns if set(c.tokens) & words.PRICE_WORDS and c.format == "currency"]
    unit = [c for c in prices if set(c.tokens) & words.RATE_WORDS - {"price", "preco"}]
    plain = [c for c in prices if set(c.tokens) & {"preco", "price"}]
    return next(iter(unit + plain), None)
