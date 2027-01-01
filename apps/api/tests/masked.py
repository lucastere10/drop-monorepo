"""Masked uploads for the tests, as the browser sends them."""

import csv
import io
import json
from pathlib import Path

import pandas as pd
from django.core.files.uploadedfile import SimpleUploadedFile

ROOT = Path(__file__).resolve().parents[3]
SAMPLES = ROOT / "apps/web/public/samples/vaga-lume"


def column(name, kind="text", protection=None):
    return {"name": name, "type": kind, "protection": protection}


def table(table_id, rows, columns, **changes):
    """Manifest entry and CSV of one table."""
    out = io.StringIO()
    writer = csv.writer(out, lineterminator="\n")
    writer.writerows([[c["name"] for c in columns], *rows])
    entry = {
        "id": table_id,
        "source": {"file_name": f"{table_id}.csv", "sheet": None},
        "n_rows": len(rows),
        "columns": columns,
        "dropped_columns": [],
    }
    return {**entry, **changes}, out.getvalue()


def people(**changes):
    return table(
        "clientes",
        [["C1", "Pessoa 0001", "2026-01-05"], ["C2", "Pessoa 0002", ""]],
        [
            column("id"),
            column("nome", protection={"kind": "name", "masked_values": 2}),
            column("cadastro", "date"),
        ],
        **changes,
    )


def send(client, *tables, **extra):
    manifest = {"version": 1, "tables": [entry for entry, _ in tables]}
    files = {
        entry["id"]: SimpleUploadedFile(f"{entry['id']}.csv", text.encode(), "text/csv")
        for entry, text in tables
    }
    data = {"manifest": json.dumps(manifest), **files, **extra}
    return client.post("/api/uploads/", data, format="multipart")


def masked_vaga_lume():
    """The six tables of the contract example, masked here as the browser does."""
    manifest = json.loads((ROOT / "contracts/examples/protected-upload.json").read_text("utf-8"))
    read = {"sep": ";", "decimal": ",", "dtype": {"cpf": str}}
    data = {n: pd.read_csv(SAMPLES / f"{n}.csv", **read) for n in
            ("clientes", "pedidos", "itens", "pagamentos")}
    data |= pd.read_excel(SAMPLES / "produtos.xlsx", sheet_name=None)
    labels = {"name": "Pessoa", "cpf": "CPF", "email": "E-mail", "phone": "Telefone"}
    tables = []
    for entry in manifest["tables"]:
        df = data[entry["id"]][[c["name"] for c in entry["columns"]]].copy()
        for c in entry["columns"]:
            values = df[c["name"]]
            if c["protection"]:
                codes = pd.factorize(values)[0] + 1
                df[c["name"]] = [f"{labels[c['protection']['kind']]} {n:04d}" for n in codes]
            elif c["type"] == "date":
                df[c["name"]] = pd.to_datetime(values, format="%d/%m/%Y").dt.date
            elif c["type"] == "integer":
                df[c["name"]] = values.astype("Int64")
        tables.append((entry, df.to_csv(index=False, lineterminator="\n")))
    return tables
