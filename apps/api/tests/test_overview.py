import json
from io import StringIO

import numpy as np
import pandas as pd
import pytest

from core.services.findings import analyze
from core.services.report.overview import overview
from tests import support_desk
from tests.masked import masked_vaga_lume
from tests.test_contracts import ROOT, SCHEMAS
from tests.test_contracts import check as follows_contract


@pytest.fixture
def report():
    return json.loads((ROOT / "contracts/examples/report.json").read_text("utf-8"))


@pytest.fixture(scope="module")
def shop():
    """The tables and the manifest, as they arrive from the browser."""
    sent = masked_vaga_lume()
    tables = {entry["id"]: pd.read_csv(StringIO(text)) for entry, text in sent}
    for table in ("pedidos", "pagamentos"):
        tables[table]["data"] = pd.to_datetime(tables[table]["data"])
    return tables, {"version": 1, "tables": [entry for entry, _ in sent]}


def figures(found: dict) -> dict:
    return {f["label"]: f["value"] for f in found["figures"]}


def test_the_example_has_what_the_code_finds(shop, report):
    found = overview(*shop)
    assert found == report["overview"]
    analysis = analyze(*shop)
    assert analysis.quality == report["quality"]
    assert {**analysis.health, "hidden": 0} == report["health"]
    assert figures(found) == {"receita": 2887463.47, "pedidos": 4000, "clientes": 1200}
    assert sum(point["y"] for point in found["chart"]["data"]) == pytest.approx(2887463.47, abs=0.1)


def test_follows_the_contract_without_money_or_dates(report):
    for tables in (
        support_desk.build(),
        {"notas": pd.DataFrame({"aluno": [f"A{i}" for i in range(40)], "nota": range(40)})},
    ):
        follows_contract("report", {**report, "overview": overview(tables)})
    assert SCHEMAS["report.schema.json"]["properties"]["overview"]["required"] == ["figures"]


def test_money_without_a_date_leaves_the_chart_to_the_rows():
    found = overview(support_desk.build())
    assert figures(found) == {
        "total amount em invoices": 245169.43,
        "tickets": 5000,
        "companies": 300,
    }
    assert found["chart"]["y"] == {"label": "Tickets", "format": "integer"}
    assert sum(point["y"] for point in found["chart"]["data"]) == 5000


def test_a_month_that_ends_early_is_not_drawn_as_a_drop(shop):
    tables, manifest = shop
    orders = tables["pedidos"]
    some = orders[(orders.data >= "2025-07-15") & (orders.data <= "2026-12-10")]
    found = overview({**tables, "pedidos": some}, manifest)
    assert found["period"] == {"from": "2025-07-15", "to": "2026-12-10"}
    assert found["chart"]["x"]["label"] == "Mês completo"
    assert [found["chart"]["data"][i]["x"] for i in (0, -1)] == ["2025-08-01", "2026-11-01"]


def test_one_table_counts_rows_and_never_adds_up_a_price():
    table = pd.DataFrame({"preco": np.linspace(10, 90, 50), "bairro": ["Sul", "Norte"] * 25})
    found = overview({"imoveis": table})
    assert figures(found) == {"linhas": 50, "colunas": 2} and list(found) == ["figures"]
    assert overview({"vazia": table[:0]}) is None
