"""SQL over the masked tables, in memory, for the chat.

The query comes from an AI, so it is treated as coming from a stranger: one SELECT, no files, no
network, little memory and little time.
"""

from __future__ import annotations

import math
import threading
from dataclasses import dataclass, field
from datetime import date, datetime, time
from decimal import Decimal
from typing import Any

import duckdb
import pandas as pd

MAX_ROWS = 500
SECONDS = 15

_LOCKS = (
    "SET memory_limit = '256MB'",
    "SET threads = 1",
    "SET python_enable_replacements = false",
    "SET enable_external_access = false",
    "SET autoinstall_known_extensions = false",
    "SET autoload_known_extensions = false",
    # Last: after it nothing can be changed.
    "SET lock_configuration = true",
)


class QueryRefused(Exception):
    """The message goes back to the AI, so it can write a better query."""


@dataclass(frozen=True)
class Result:
    columns: list[str]
    rows: list[list[Any]] = field(repr=False)
    # There were more rows than MAX_ROWS.
    cut: bool = False


class Warehouse:
    def __init__(self, tables: dict[str, pd.DataFrame]):
        self._db = duckdb.connect(":memory:")
        for name, df in tables.items():
            self._db.register("incoming", df)
            self._db.execute(f'CREATE TABLE "{name}" AS SELECT * FROM incoming')
            self._db.unregister("incoming")
        for lock in _LOCKS:
            self._db.execute(lock)

    def run(self, sql: str) -> Result:
        try:
            statements = self._db.extract_statements(sql)
        except duckdb.Error as exc:
            raise QueryRefused(_short(exc)) from None
        if len(statements) != 1 or statements[0].type != duckdb.StatementType.SELECT:
            raise QueryRefused("Só uma consulta SELECT por vez.")
        timer = threading.Timer(SECONDS, self._db.interrupt)
        timer.start()
        try:
            cursor = self._db.execute(statements[0])
            columns = [str(c[0]) for c in cursor.description or []]
            rows = cursor.fetchmany(MAX_ROWS + 1)
        except duckdb.InterruptException:
            raise QueryRefused(f"A consulta passou de {SECONDS} segundos. Simplifique.") from None
        except duckdb.Error as exc:
            raise QueryRefused(_short(exc)) from None
        finally:
            timer.cancel()
        return Result(
            columns, [[_plain(v) for v in row] for row in rows[:MAX_ROWS]], len(rows) > MAX_ROWS
        )

    def close(self) -> None:
        self._db.close()


def _short(exc: Exception) -> str:
    return str(exc).strip()[:500]


def _plain(value: Any) -> Any:
    """What JSON can hold, with dates as in the contracts."""
    if isinstance(value, Decimal):
        value = float(value)
    if isinstance(value, float):
        return None if math.isnan(value) or math.isinf(value) else round(value, 6)
    if isinstance(value, datetime):
        return value.date().isoformat() if value.time() == time() else value.isoformat()
    if isinstance(value, date):
        return value.isoformat()
    if value is None or isinstance(value, (str, int, bool)):
        return value
    return str(value)
