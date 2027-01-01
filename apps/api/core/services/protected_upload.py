"""Receives tables that the browser already masked, and gives them back typed.

The rules of the format are in contracts/. An error here never repeats a value of the file:
if the masking failed, the value would end up in the response and in the log.
"""

from __future__ import annotations

import csv
import io
import json
import logging
import re
from datetime import date, datetime
from functools import lru_cache
from typing import TYPE_CHECKING

from django.conf import settings
from django.db import transaction

from accounts.services.credits import InsufficientCredits, debit
from core.models import ProtectedTable, ProtectedUpload
from core.services.limits import tier_limits
from core.services.personal_data import find_personal_data
from core.services.storage import get_storage

if TYPE_CHECKING:
    import pandas as pd

logger = logging.getLogger(__name__)

MAX_TABLES = 50
MAX_ID = 64

_TOKEN = re.compile(r"(Pessoa|CPF|CNPJ|E-mail|Telefone) \d{4,}", re.ASCII)
_DATE = r"\d{4}-\d{2}-\d{2}"
_FORMATS = {
    "integer": re.compile(r"-?\d{1,15}", re.ASCII),
    "decimal": re.compile(r"-?\d+(\.\d+)?", re.ASCII),
    "date": re.compile(_DATE, re.ASCII),
    "datetime": re.compile(rf"{_DATE}T\d{{2}}:\d{{2}}:\d{{2}}", re.ASCII),
    "boolean": re.compile(r"true|false"),
}
# A spreadsheet runs a text that starts like this. The browser puts a quote before it:
# apps/web/lib/protection/write-csv.ts. Negative numbers are not touched.
_FORMULA_TEXT = r"[=+\-@\t\r](?![0-9.,]+%?$)."
_FORMULA = re.compile(_FORMULA_TEXT, re.DOTALL)
_DISARMED = re.compile(rf"^'(?='?{_FORMULA_TEXT})", re.DOTALL)


class UploadRefused(Exception):
    def __init__(self, code: str, message: str, details: dict | None = None):
        self.code = code
        self.message = message
        self.details = details or {}
        super().__init__(code)


@lru_cache
def _validator():
    from jsonschema import Draft202012Validator

    schema = json.loads(settings.PROTECTED_UPLOAD_SCHEMA.read_text(encoding="utf-8"))
    return Draft202012Validator(schema)


def create_protected_upload(*, user, manifest: str, files: dict) -> ProtectedUpload:
    """Checks everything before it stores anything. `files` is CSV by table id."""
    parsed = _read_manifest(manifest)
    tables = parsed["tables"]
    _check_plan(user, tables, size := len(manifest) + sum(f.size for f in files.values()))

    ids = [table["id"] for table in tables]
    if set(ids) != set(files):
        raise UploadRefused(
            "tables_mismatch", "Os arquivos recebidos não são os mesmos da lista de tabelas."
        )
    for table in tables:
        _check_csv(table, files[table["id"]])

    storage = get_storage()
    keys: list[str] = []
    try:
        with transaction.atomic():
            upload = ProtectedUpload.objects.create(
                user=user,
                manifest=parsed,
                size_bytes=size,
                expires_at=ProtectedUpload.expiry_for(user),
            )
            for table in tables:
                stream = files[table["id"]].file
                stream.seek(0)
                keys.append(storage.save(filename=f"{table['id']}.csv", stream=stream))
                ProtectedTable.objects.create(
                    upload=upload,
                    table_id=table["id"],
                    storage_key=keys[-1],
                    n_rows=table["n_rows"],
                )
            _charge_and_start(upload)
    except Exception:
        for key in keys:
            storage.delete(key)
        raise
    return upload


def _charge_and_start(upload: ProtectedUpload) -> None:
    """An upload always becomes a report. Without credits for both, nothing is kept."""
    from core.services.report.service import start_report

    user = upload.user
    balance = user.credit_account.balance if user is not None else None
    try:
        if user is not None:
            debit(user, action="analysis.upload", reference_id=str(upload.id))
        start_report(upload)
    except InsufficientCredits as exc:
        # The first charge is undone with the rest, so say the balance from before it.
        exc = InsufficientCredits(required=exc.required, balance=balance)
        details = {"required": exc.required, "balance": exc.balance}
        raise UploadRefused("insufficient_credits", str(exc), details) from exc


def _read_manifest(text: str) -> dict:
    invalid = "A lista de tabelas não segue o formato combinado."
    try:
        manifest = json.loads(text)
    except (ValueError, RecursionError):
        raise UploadRefused("invalid_manifest", invalid) from None

    error = next(_validator().iter_errors(manifest), None)
    if error is not None:
        # Only the place: `error.message` quotes the value.
        raise UploadRefused("invalid_manifest", invalid, {"path": error.json_path})

    content = json.dumps(manifest, ensure_ascii=False)
    _refuse_personal_data(content, where="manifest")

    tables = manifest["tables"]
    if len(tables) > MAX_TABLES:
        raise UploadRefused("too_many_tables", f"Máximo de {MAX_TABLES} tabelas por envio.")
    ids = [table["id"] for table in tables]
    columns = [[column["name"] for column in table["columns"]] for table in tables]
    if (
        len(set(ids)) < len(ids)
        or "manifest" in ids
        or max(map(len, ids)) > MAX_ID
        or any(len(set(names)) < len(names) for names in columns)
        # Postgres does not store it in JSON.
        or "\\u0000" in content
    ):
        raise UploadRefused("invalid_manifest", invalid)
    return manifest


def _check_plan(user, tables: list[dict], size: int) -> None:
    """The same limits as the upload of one file, for all the tables together."""
    max_mb, max_rows = tier_limits(user)
    if size > max_mb * 1024 * 1024:
        raise UploadRefused("file_too_large", f"O envio passa de {max_mb} MB.")
    if sum(table["n_rows"] for table in tables) > max_rows:
        raise UploadRefused("too_many_rows", f"Máximo de {max_rows} linhas no seu plano.")


def _refuse_personal_data(text: str, *, where: str, table: str | None = None) -> None:
    kind = find_personal_data(text)
    if kind is None:
        return
    logger.warning(
        "protected upload refused: personal data",
        extra={"fields": {"event": "upload.personal_data", "kind": kind, "where": where}},
    )
    raise UploadRefused(
        "personal_data_found",
        "O envio ainda tinha dados pessoais sem máscara, e foi recusado. Nada foi guardado.",
        {"kind": kind, "where": where, "table": table},
    )


def _check_csv(table: dict, uploaded) -> None:
    table_id, columns = table["id"], table["columns"]

    def invalid(row: int | None = None, column: int | None = None) -> UploadRefused:
        return UploadRefused(
            "invalid_table",
            "Uma tabela não corresponde à descrição enviada com ela.",
            {"table": table_id, "row": row, "column": column},
        )

    uploaded.file.seek(0)
    text = io.TextIOWrapper(uploaded.file, encoding="utf-8", newline="")
    reader = csv.reader(text, strict=True)
    masked = [0] * len(columns)
    n_rows = -1
    try:
        for n_rows, row in enumerate(reader):
            _refuse_personal_data("\x1f".join(row), where="table", table=table_id)
            if len(row) != len(columns):
                raise invalid(n_rows)
            if n_rows == 0:
                if [_DISARMED.sub("", cell) for cell in row] != [c["name"] for c in columns]:
                    raise invalid(0)
                continue
            for i, (cell, column) in enumerate(zip(row, columns, strict=True)):
                if cell == "":
                    continue
                if not _fits(cell, column["type"]):
                    raise invalid(n_rows, i)
                if column["protection"] and _TOKEN.fullmatch(cell):
                    masked[i] += 1
    except (UnicodeDecodeError, csv.Error):
        raise invalid() from None
    finally:
        # Without this, the wrapper closes the file, which is still to be stored.
        text.detach()

    if n_rows != table["n_rows"]:
        raise invalid()
    for i, column in enumerate(columns):
        if column["protection"] and masked[i] < column["protection"]["masked_values"]:
            raise invalid(None, i)


def _fits(cell: str, kind: str) -> bool:
    if kind == "text":
        return _FORMULA.match(cell) is None
    if _FORMATS[kind].fullmatch(cell) is None:
        return False
    try:
        if kind == "date":
            date.fromisoformat(cell)
        elif kind == "datetime":
            datetime.fromisoformat(cell)
    except ValueError:
        return False
    return True


_DTYPES = {
    "text": "str",
    "integer": "Int64",
    "decimal": "float64",
    "boolean": "boolean",
    "date": "str",
    "datetime": "str",
}


def load_protected_tables(upload: ProtectedUpload) -> dict[str, pd.DataFrame]:
    """The tables of an upload by id, with the types of the manifest. Empty cells are null."""
    import pandas as pd  # Slow to load, and the upload itself does not need it.

    if upload.is_expired:
        raise ValueError("Os dados deste envio já passaram do prazo. Envie os arquivos de novo.")
    storage = get_storage()
    keys = dict(upload.tables.values_list("table_id", "storage_key"))
    tables = {}
    for table in upload.manifest["tables"]:
        types = {column["name"]: column["type"] for column in table["columns"]}
        df = pd.read_csv(
            storage.open(keys[table["id"]]),
            names=list(types),
            header=0,
            dtype={name: _DTYPES[kind] for name, kind in types.items()},
            # "NA" and "null" typed in a text column are text.
            keep_default_na=False,
            na_values=[""],
            encoding="utf-8",
        )
        for name, kind in types.items():
            if kind == "text":
                df[name] = df[name].str.replace(_DISARMED, "", regex=True)
            elif kind in {"date", "datetime"}:
                df[name] = pd.to_datetime(df[name], format="ISO8601")
        tables[table["id"]] = df
    return tables
