"""What was checked in the data: the problems, with exact rows, what passed, and what could not be
checked. A check never gives up in silence."""

from __future__ import annotations

import math
import re
from dataclasses import dataclass, field

import numpy as np
import pandas as pd

from core.services.findings import stats, words
from core.services.findings.dataset import Column, Dataset, Link, entity, keys

# Values that should appear once in a register. Names repeat by chance, so they are not here.
_UNIQUE = ("cpf", "cnpj", "email", "phone")
_REFUND = re.compile(r"devol|estorn|refund|return|cancel|troca|credito|credit")
MOSTLY = 0.95
MAX_ROWS = 20
SHARES = {"total": (0.01, 0.05, 0.2), "gap": (0.1,), "look": ()}


@dataclass(frozen=True)
class Issue:
    code: str
    columns: list[tuple[str, str]]
    total: int
    message: str
    # Rows with the problem, in the first column's table. Kept so tests can check which ones.
    rows: np.ndarray = field(repr=False)
    # total: it can change a sum. gap: something is missing. look: it may be right.
    effect: str = "total"

    @property
    def count(self) -> int:
        return len(self.rows)

    @property
    def share(self) -> float:
        return self.count / self.total

    @property
    def level(self) -> int:
        """0 does not change the grade, and 4 is the worst."""
        if self.effect == "look":
            return 0
        return 1 + sum(self.share > limit for limit in SHARES[self.effect])


@dataclass(frozen=True)
class Passed:
    code: str
    message: str


@dataclass(frozen=True)
class Doubt:
    """Something that should have been checked and could not be."""

    code: str
    what: str
    why: str
    level: int

    @property
    def message(self) -> str:
        return f"Não deu para conferir {self.what}, porque {self.why}."


@dataclass
class Checks:
    issues: list[Issue] = field(default_factory=list)
    passed: list[Passed] = field(default_factory=list)
    doubts: list[Doubt] = field(default_factory=list)
    # Columns where each row pays a whole order, so a second row for it is one too many.
    whole: set[tuple[str, str]] = field(default_factory=set)
    # Amounts that were compared with others: without them a total is wrong.
    amounts: set[tuple[str, str]] = field(default_factory=set)

    def found(self, code: str, columns: list, total: int, message: str, rows, effect="total"):
        """Returns whether there was a problem."""
        rows = np.flatnonzero(rows) if rows.dtype == bool else rows
        if len(rows):
            self.issues.append(Issue(code, columns, total, message, rows, effect))
        return len(rows) > 0

    def ok(self, code: str, message: str) -> None:
        self.passed.append(Passed(code, words.clip(message, 90)))


def check(data: Dataset) -> Checks:
    out = Checks()
    # The amounts go first: they say which payments are whole.
    for step in (_amounts, _links, _duplicates, _empty, _impossible, _spelling, _extreme):
        step(data, out)
    out.issues.sort(key=lambda i: (list(SHARES).index(i.effect), -i.share, i.message))
    return out


def find_issues(data: Dataset) -> list[Issue]:
    return check(data).issues


def write(data: Dataset, issue: Issue) -> dict:
    return {
        "code": issue.code,
        "columns": [f"{t}.{c}" for t, c in issue.columns],
        "count": issue.count,
        "total": issue.total,
        "message": issue.message,
        "effect": issue.effect,
        **_where(data, issue),
    }


# --- which rows -------------------------------------------------------------------------------------


def _where(data: Dataset, issue: Issue) -> dict:
    """The code of each row. Without a code there is no `rows`: the browser takes blank lines, titles
    and totals out of the file, so a line number could point to another line."""
    table = issue.columns[0][0]
    if issue.code == "duplicate" and len(issue.columns) == 1:
        column = data.columns[issue.columns[0]]
    else:
        column = _code_of(data, table)
    if column is None:
        return {}
    values = data.tables[table][column.name]
    if pd.api.types.is_numeric_dtype(values):
        values = keys(values)
    values = values.iloc[issue.rows[:MAX_ROWS]].dropna().astype(str)
    if not len(values):
        return {}
    return {"rows": {"label": _code_label(column), "values": values.tolist()}}


def _code_of(data: Dataset, table: str) -> Column | None:
    """What identifies a row of the table, or at least the order or client that it belongs to."""
    size = data.size(table)
    own = [c for c in data.of(table, "identifier") if _unique_share(data, c) >= 0.9 and size > 1]
    own.sort(key=lambda c: (not _is_key(data, c), bool(c.protected), c.name))
    if own:
        return own[0]
    links = [k for k in data.links if k.child == table]
    links.sort(key=lambda k: (-data.size(k.parent), k.child_column))
    return data.columns[table, links[0].child_column] if links else None


def _unique_share(data: Dataset, column: Column) -> float:
    return data.tables[column.table][column.name].nunique() / max(data.size(column.table), 1)


def _is_key(data: Dataset, column: Column) -> bool:
    """The code of the rows of a table, also in a file whose name says nothing about them."""
    if _is_own_key(column):
        return True
    named = words.ID_WORDS | words.NUMBER_WORDS
    codes = [c for c in data.of(column.table, "identifier") if set(c.tokens) & named]
    return (
        not column.protected
        and column in codes
        and not any(_is_own_key(c) for c in codes)
        and not any(column.key == (k.child, k.child_column) for k in data.links)
        and _unique_share(data, column) >= MOSTLY
    )


def _is_own_key(column: Column) -> bool:
    return (
        column.role == "identifier"
        and not column.protected
        and bool(set(column.tokens) & words.ID_WORDS)
        and entity(column.table, column.name) == entity(column.table, "id")
    )


def _code_label(column: Column) -> str:
    if set(column.tokens) <= words.GENERIC_ID_WORDS:
        one = words.one_of(column.table)
        return words.label(one) if one else "Código"
    return column.label


def _name(column: Column) -> str:
    return words.clip(words.inline(column.label), 40)


def _rows(table: str) -> str:
    return words.clip(words.rows_of(table), 50)


def _table(table: str) -> str:
    return words.clip(words.label(table), 40)


def _one(table: str, column: Column | None = None) -> str:
    """One row of the table: its name, the name of its key, or a plain `registro`."""
    one = words.one_of(table)
    return words.inline(words.label(one)) if one else _name(column) if column else "registro"


# --- amounts that should agree ----------------------------------------------------------------------


def _amounts(data: Dataset, out: Checks) -> None:
    for lines in [c for c in data.columns.values() if c.parts]:
        out.amounts |= set(lines.parts[:2])
        if lines.calculated:
            others = [c for c in _totals(data, lines.table) if c.key not in lines.parts]
        else:
            others = [lines]
        amount = data.expected.get(lines.key, data.values[lines.key])
        found = [
            max(
                (
                    _Compared(c, v, amount, 0.02, lines.parts, extras)
                    for extras, v in _with_extras(data, c)
                ),
                key=lambda o: o.agree,
            )
            for c in others
        ]
        _tell(data, out, lines.table, found, "quantidade vezes preço")
        for owner in sorted({k.parent for k in data.links if k.child == lines.table}):
            _against_lines(data, out, lines, owner)


def _totals(data: Dataset, table: str) -> list[Column]:
    """Columns that may be the sum of other rows. Freight and cost never are."""
    return [
        c
        for c in data.of(table, "measure")
        if c.adds_up
        and not c.calculated
        and c.format != "percent"
        and not set(c.tokens) & (words.EXTRA_WORDS | words.QUANTITY_WORDS | words.DISCOUNT_WORDS)
    ]


class _Compared:
    """One column of amounts against what it should be, row by row."""

    def __init__(self, column: Column, value, amount, slack, parts, extras, *, seen_from=None):
        self.column, self.parts = column, parts
        # Equal only after taking out the freight and the discount of other columns.
        self.extras = f" com {extras}" if extras else ""
        self.known = np.isfinite(value) & np.isfinite(amount)
        self.wrong = self.known & (np.abs(value - amount) > slack)
        self.agree = 1 - self.wrong.sum() / max(self.known.sum(), 1)
        self.pair = (value[self.known], amount[self.known])
        self.rows, self.by_row = self.wrong, seen_from is None
        if seen_from:
            # The comparison was by order, and the problem is in its payments.
            use, at = seen_from
            self.rows = use & self.wrong[at]

    @property
    def state(self) -> str:
        """Two amounts that are equal to the cent in many rows were meant to be equal in all."""
        n = self.known.sum()
        if n >= 5 and self.agree >= (0.5 if n >= 20 else 0.8):
            return "checked"
        if n < 20:
            return ""
        return "partly" if self.agree >= 0.2 else "close" if self._is_close() else ""

    def _is_close(self) -> bool:
        """Never equal, but always near: an order with a freight that no column shows."""
        value, amount = (pd.Series(v) for v in self.pair)
        ratio = (value / amount.where(amount > 0)).median()
        return bool(0.8 <= ratio <= 1.25 and value.rank().corr(amount.rank()) >= 0.9)


def _tell(data: Dataset, out: Checks, table: str, found: list[_Compared], amount: str) -> None:
    """`amount` is what the columns should be: `a soma de Itens`, or `quantidade vezes preço`."""
    of, to = (
        (f"d{amount}", f"à{amount[1:]}")
        if amount.startswith("a ")
        else (f"de {amount}", f"a {amount}")
    )
    checked = [c for c in found if c.state == "checked"]
    for c in checked:
        out.amounts.add(c.column.key)
        columns = [c.column.key, *(p for p in c.parts if p != c.column.key)]
        message = f"{_rows(table)} com {_name(c.column)} diferente {of}{c.extras}"
        if not out.found("value_mismatch", columns, data.size(table), message, c.rows):
            n = words.number(int(c.known.sum()))
            out.ok(
                "value_mismatch",
                f"{_table(table)}: {_name(c.column)} igual {to}{c.extras} em {n} linhas",
            )
    if checked:
        # With a subtotal that agrees, a total that does not has a reason.
        return
    for c in sorted(found, key=lambda c: -c.agree):
        if c.state:
            what = f"{_name(c.column)} de {_table(table)} com {amount}"
            if c.state == "partly":
                why = f"só {_percent(c.agree)} dos valores são iguais: pode ser desconto, frete ou erro"
            else:
                why = (
                    "os valores são parecidos, mas quase nunca iguais: pode haver frete ou desconto"
                )
            out.doubts.append(Doubt("value_mismatch", what, why, 3 if c.state == "partly" else 1))
            return


def _against_lines(data: Dataset, out: Checks, lines: Column, owner: str) -> None:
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
    for table in data.tables:
        link = next((k for k in data.links if k.child == table and k.parent == owner), None)
        if table == lines.table or (table != owner and link is None):
            continue
        at = data.routes[table][owner][1]
        found = []
        for other in _totals(data, table):
            options = []
            for extras, value in _with_extras(data, other):
                each = np.where(at >= 0, total[at], np.nan)
                options.append(_Compared(other, value, each, slack[at], lines.parts, extras))
                # A purchase paid in parts only agrees when the parts are added up.
                known = (at >= 0) & np.isfinite(value)
                paid = np.bincount(at[known], value[known], size)
                paid[np.bincount(at[known], minlength=size) == 0] = np.nan
                options.append(
                    _Compared(other, paid, total, slack, lines.parts, extras, seen_from=(known, at))
                )
            best = max(options, key=lambda o: o.agree)
            if link and best.by_row and best.state == "checked":
                out.whole.add((table, link.child_column))
            found.append(best)
        _tell(data, out, table, found, f"a soma de {_table(lines.table)}")


def _with_extras(data: Dataset, column: Column) -> list[tuple[str, np.ndarray]]:
    """The amount as it is, and without the freight and the discount that the table also has."""
    value = data.values[column.key]
    change, taken = np.zeros(len(value)), []
    for name, cells in data.tables[column.table].items():
        found = set(words.tokens(name))
        sign = -1 if found & words.FEE_WORDS else 1 if found & words.DISCOUNT_WORDS else 0
        if sign and not found & words.PERCENT_WORDS and pd.api.types.is_numeric_dtype(cells):
            change += sign * cells.to_numpy("float64", na_value=0)
            taken.append("desconto" if sign > 0 else words.inline(words.label(str(name))))
    options = [("", value)]
    if change.any():
        options.append((words.listing(list(dict.fromkeys(taken)), 2), value + change))
    return options


# --- links ------------------------------------------------------------------------------------------


def _links(data: Dataset, out: Checks) -> None:
    direct = [k for k in data.links if data.routes[k.child][k.parent][0] == (k,)]
    passed = [message for link in direct for message in _left_alone(data, out, link)]
    passed += [message for link in direct for message in _pointing_nowhere(data, out, link)]
    for message in passed[:3] if len(passed) > 4 else passed:
        out.ok("missing_match", message)
    if len(passed) > 4:
        out.ok("missing_match", f"Mais {len(passed) - 3} ligações entre tabelas sem falha")
    _not_linked(data, out)


def _pointing_nowhere(data: Dataset, out: Checks, link: Link) -> list[str]:
    child, parent = (link.child, link.child_column), (link.parent, link.parent_column)
    column = data.columns[child]
    filled = data.tables[link.child][link.child_column].notna().to_numpy()
    lost = filled & (data.routes[link.child][link.parent][1] < 0)
    message = f"{_rows(link.child)} com {_name(column)} que não está em {_table(link.parent)}"
    if out.found("missing_match", [child, parent], data.size(link.child), message, lost):
        return []
    one = words.one_of(link.child)
    if one and filled.all():
        every = "Toda" if words.feminine(one) else "Todo"
        owner = words.one_of(link.parent)
        if owner:
            article = "uma" if words.feminine(owner) else "um"
            return [f"{every} {_one(link.child)} tem {article} {_one(link.parent)}"]
        return [f"{every} {_one(link.child)} está em {_table(link.parent)}"]
    return [f"{_table(link.child)}: {_name(column)} sempre existe em {_table(link.parent)}"]


def _left_alone(data: Dataset, out: Checks, link: Link) -> list[str]:
    """A client may never have bought, but an order should have a payment. If far fewer rows are left
    out than chance would leave, or if there is at most one payment for each, a match is the rule."""
    met = data.routes[link.child][link.parent][1]
    times = np.bincount(met[met >= 0], minlength=data.size(link.parent))
    alone, owners = times == 0, len(times)
    by_chance = owners * math.exp(-times.sum() / owners)
    paid = (link.child, link.child_column) in out.whole
    single = owners >= 20 and (times > 1).sum() < 0.05 * (~alone).sum()
    single = single and alone.mean() <= (0.8 if paid else 0.5)
    here, there = _one(link.child), _rows(link.parent)
    if here == "registro":
        here = f"registro em {_table(link.child)}"
    columns = [(link.parent, link.parent_column), (link.child, link.child_column)]
    # With one payment for each, 1 in 10 without it is still a mistake. 1 in 3 may be normal.
    if alone.sum() < 0.25 * by_chance or (single and alone.mean() <= 0.1):
        if out.found("missing_match", columns, owners, f"{there} sem {here}", alone):
            return []
        return [f"Nada em {_table(link.parent)} sem {here}"] if single else []
    if single:
        n, of = (words.number(int(v)) for v in (alone.sum(), owners))
        out.doubts.append(
            Doubt(
                "missing_match",
                f"se falta {here} em {_table(link.parent)}",
                f"{n} de {of} estão sem, e isso pode ser normal",
                # It is worse when what is missing is money.
                2 if paid else 1,
            )
        )
    return []


def _not_linked(data: Dataset, out: Checks) -> None:
    """`pedidos.id_cliente` names the key of `clientes`, but the codes do not meet."""
    used = {(k.child, k.child_column) for k in data.links}
    codes = [c for c in data.columns.values() if set(c.tokens) & words.ID_WORDS and not c.protected]
    for child in codes:
        if child.key in used or child.role not in ("identifier", "measure"):
            continue
        for parent in codes:
            if parent.table == child.table or parent.table in data.routes[child.table]:
                continue
            if not _is_own_key(parent) or entity(*child.key) != entity(*parent.key):
                continue
            left, right = (data.tables[c.table][c.name] for c in (child, parent))
            mine, theirs = set(keys(left).dropna()), set(keys(right).dropna())
            if len(mine) < 2 or len(theirs) < 2:
                continue
            inside, label = len(mine & theirs) / len(mine), _one(parent.table, child)
            if inside == 0:
                why = f"nenhum código de {label} é igual nas duas tabelas"
            elif pd.api.types.is_numeric_dtype(left) != pd.api.types.is_numeric_dtype(right):
                why = f"o código de {label} é número em uma tabela e texto na outra"
            elif inside < 0.5:
                why = f"só {_percent(inside)} dos códigos de {label} existem nas duas tabelas"
            else:
                why = f"há muitos códigos de {label} repetidos em {_table(parent.table)}"
            what = f"a ligação entre {_table(child.table)} e {_table(parent.table)}"
            out.doubts.append(Doubt("missing_match", what, why, 2))


# --- repeated ---------------------------------------------------------------------------------------


def _duplicates(data: Dataset, out: Checks) -> None:
    parents = {(k.parent, k.parent_column) for k in data.links}
    linked = parents | {(k.child, k.child_column) for k in data.links}
    clean_codes, clean_documents = [], {}
    for table, df in data.tables.items():
        register = bool({words.singular(t) for t in words.tokens(table)} & words.REGISTER_WORDS)
        options = []
        for column in data.of(table, "identifier"):
            kind = column.protected or next((t for t in column.tokens if t in _UNIQUE), None)
            own = _is_key(data, column) or column.key in parents
            if column.key not in linked and kind not in _UNIQUE and not own:
                continue
            values = keys(df[column.name])
            filled = int(values.notna().sum())
            again = np.flatnonzero((values.duplicated() & values.notna()).to_numpy())
            sure = column.key in out.whole or (register and (own or kind in _UNIQUE))
            # A register with one row per month repeats every code. A mistake repeats some of them.
            some = values[again].nunique() <= 0.5 * values.nunique()
            if len(again) and (len(again) <= (1 - MOSTLY) * filled or (sure and some)):
                rank = -1 if column.key in linked or own else _UNIQUE.index(kind)
                options.append((rank, column, again))
            elif not len(again) and filled > 1:
                if own:
                    clean_codes.append(_table(table))
                elif kind in _UNIQUE or column.key in out.whole:
                    clean_documents.setdefault(table, []).append(_name(column))
        seen: set[int] = set()
        for _, column, again in sorted(options, key=lambda o: (o[0], o[1].name)):
            # The same client twice repeats the CPF, the email and the phone: one problem.
            if not set(again) <= seen:
                name = "código" if _is_key(data, column) else _name(column)
                twice = "repetida" if words.feminine(name) else "repetido"
                message = f"{_rows(table)} com {name} {twice}"
                out.found("duplicate", [column.key], len(df), message, again)
            seen |= set(again)
        if not any(table in (k.child, k.parent) for k in data.links) and not seen:
            columns = [
                c.key for c in data.columns.values() if c.table == table and not c.calculated
            ]
            if columns and len(df) > 1:
                message = f"Linhas inteiras repetidas em {_table(table)}"
                again = df.duplicated().to_numpy()
                if again.any() and _equal_by_chance(df, int(again.sum())):
                    continue
                wrong = out.found("duplicate", columns, len(df), message, again)
                if not wrong and _table(table) not in clean_codes:
                    out.ok("duplicate", f"Nenhuma linha repetida em {_table(table)}")
    if clean_codes:
        out.ok("duplicate", f"Nenhum código repetido em {words.listing(clean_codes)}")
    for table, names in clean_documents.items():
        out.ok("duplicate", f"{_table(table)} sem repetição de {words.listing(names)}")


def _equal_by_chance(df: pd.DataFrame, seen: int) -> bool:
    """Two people can give the same answers to a short survey. Mix each column on its own: if rows
    still repeat about as much, being equal says nothing."""
    rng = stats.seeded(f"duplicate:{'>'.join(df.columns)}")
    mixed = pd.DataFrame({name: rng.permutation(df[name].to_numpy()) for name in df.columns})
    return seen <= 3 * int(mixed.duplicated().sum())


# --- values that cannot be ----------------------------------------------------------------------------


def _impossible(data: Dataset, out: Checks) -> None:
    positive, shares = [], []
    parts = {part for c in data.columns.values() for part in c.parts[:2]}
    columns = [c for c in data.columns.values() if c.role == "measure" and not c.calculated]
    for column in sorted(columns, key=lambda c: c.key not in out.amounts):
        found, values = set(column.tokens), data.values[column.key]
        known = np.isfinite(values).sum()
        sold = column.key in parts or bool(found & (words.QUANTITY_WORDS | {"preco", "price"}))
        lasts = bool(found & (words.DURATION_WORDS | set(words.UNITS))) and column.format in (
            "integer",
            "decimal",
        )
        share = column.format == "percent" and bool(
            found & (words.SHARE_WORDS | words.DISCOUNT_WORDS)
        )
        if found & words.SIGNED_WORDS or not (sold or lasts or share):
            continue
        where = f"{_name(column)} em {_table(column.table)}"
        for wrong, text, most, clean in (
            (values < 0, "abaixo de zero", 0.5 if sold else 0.05, positive),
            (share & (values > 100), "acima de cem por cento", 0.05, shares),
        ):
            # A mistake is rare. What is in many rows may have a reason that the names do not tell.
            if wrong.sum() > most * known:
                if clean is positive and _sign_by_kind(data, column):
                    continue
                why = f"{_percent(wrong.mean())} das linhas estão {text}, e isso pode ter um motivo"
                out.doubts.append(Doubt("impossible_value", where, why, 1))
                continue
            message = f"{_rows(column.table)} com {_name(column)} {text}"
            effect = "look" if _are_refunds(data, column, wrong) else "total"
            size = len(values)
            if out.found("impossible_value", [column.key], size, message, wrong, effect):
                continue
            if clean is positive or share:
                clean.append(_name(column))
    if positive:
        names = words.listing(list(dict.fromkeys(positive)))
        out.ok("impossible_value", f"Nada abaixo de zero em {names}")
    _far_dates(data, out)
    if shares:
        names = words.listing(list(dict.fromkeys(shares)))
        out.ok("impossible_value", f"Nada acima de cem por cento em {names}")


def _are_refunds(data: Dataset, column: Column, below: np.ndarray) -> bool:
    """A return has a negative quantity and a negative total, or a column that says so."""
    below = below & (data.values[column.key] < 0)
    if not below.any():
        return False
    for other in data.columns.values():
        if other.table != column.table or other.key == column.key or other.calculated:
            continue
        values = data.values[other.key]
        if other.role == "measure" and other.adds_up:
            if (values[below] < 0).mean() > 0.5:
                return True
        elif other.role == "group":
            refund = [bool(_REFUND.search(words.plain(v))) for v in data.levels[other.key]]
            if np.mean([v >= 0 and refund[v] for v in values[below]]) > 0.5:
                return True
    return False


def _sign_by_kind(data: Dataset, column: Column) -> bool:
    """What leaves the stock is below zero and what enters is not: another column says which is which."""
    below = data.values[column.key] < 0
    for group in data.of(column.table, "group"):
        code = data.values[group.key]
        size = np.bincount(code[code >= 0], minlength=len(data.levels[group.key]))
        part = np.bincount(code[code >= 0], below[code >= 0], len(size))[size > 0] / size[size > 0]
        always, never = part >= MOSTLY, part <= 1 - MOSTLY
        if (always | never).all() and always.any() and never.any():
            return True
    return False


def _far_dates(data: Dataset, out: Checks) -> None:
    """`2062` typed for `2026`: far after all the others, by more than all the others cover."""
    clean = []
    for column in [c for c in data.columns.values() if c.role == "time"]:
        days = data.values[column.key]
        filled = np.sort(days[days >= 0])
        if set(column.tokens) & words.FAR_DATE_WORDS or len(filled) < 20:
            continue
        low, high = np.quantile(filled, (0.01, 0.95))
        reach = max(365, high - low)
        # A date of 1900 is what a spreadsheet shows for an empty cell.
        empty = pd.Timestamp(1901, 1, 1).toordinal()
        far = (days > high + reach) | ((days >= 0) & (days < empty) & (low > empty + reach))
        message = f"{_rows(column.table)} com {_name(column)} muito longe das outras datas"
        if not out.found("impossible_value", [column.key], len(days), message, far):
            clean.append(_table(column.table))
    if clean:
        names = words.listing(list(dict.fromkeys(clean)))
        out.ok("impossible_value", f"Nenhuma data muito longe das outras em {names}")


# --- empty, spelling and far values -------------------------------------------------------------------


def _empty(data: Dataset, out: Checks) -> None:
    for column in data.columns.values():
        # No discount is the same as zero.
        if column.calculated or set(column.tokens) & words.DISCOUNT_WORDS:
            continue
        missing = data.tables[column.table][column.name].isna().to_numpy()
        if column.key in out.amounts:
            effect = "total"
        elif missing.mean() > 0.6 or set(column.tokens) & words.OPTIONAL_WORDS:
            # Most orders have no date of cancellation, and that is good news.
            effect = "look"
        else:
            effect = "gap"
        message = f"{_rows(column.table)} sem {_name(column)}"
        out.found("empty_values", [column.key], len(missing), message, missing, effect)
    full = [_table(t) for t, df in data.tables.items() if df.notna().all(axis=None)]
    if full:
        out.ok("empty_values", f"Nenhum campo vazio nas colunas usadas de {words.listing(full)}")


def _spelling(data: Dataset, out: Checks) -> None:
    for s in data.spellings:
        column = data.columns[s.table, s.column]
        form = str(data.written[column.key].iloc[s.rows[0]])
        message = f"{_rows(s.table)} com outra grafia em {_name(column)}"
        if len(form) <= 30:
            message += f", como “{form}”"
        size = data.size(s.table)
        out.found("different_spelling", [column.key], size, message, s.rows, "gap")
    different = {(s.table, s.column) for s in data.spellings}
    alike = [
        _name(c)
        for c in data.columns.values()
        if c.role in ("group", "place") and len(data.levels[c.key]) > 2 and c.key not in different
    ]
    if alike:
        names = words.listing(list(dict.fromkeys(alike)))
        out.ok("different_spelling", f"Nenhuma diferença de acento ou maiúscula em {names}")


def _extreme(data: Dataset, out: Checks) -> None:
    """One or a few values at least ten times the next one. A long tail grows step by step, so the
    largest orders of a shop do not enter here."""
    measures = [c for c in data.columns.values() if c.role == "measure" and not c.calculated]
    clean = 0
    for column in measures:
        values = data.values[column.key]
        ordered = np.sort(values[np.isfinite(values) & (values > 0)])
        if len(ordered) < 50:
            continue
        top = ordered[-max(3, len(ordered) // 200) - 1 :]
        jumps = np.flatnonzero(top[1:] >= 10 * top[:-1])
        if len(jumps):
            message = f"{_rows(column.table)} com {_name(column)} muito acima dos demais"
            rows = values >= top[jumps[0] + 1]
            out.found("extreme_value", [column.key], len(values), message, rows, "look")
        else:
            clean += 1
    if clean and clean == len(measures):
        out.ok("extreme_value", "Nenhum número isolado, dez vezes maior do que os outros")


def _percent(share: float) -> str:
    return "menos de 1%" if share < 0.01 else f"{math.floor(share * 100)}%"
