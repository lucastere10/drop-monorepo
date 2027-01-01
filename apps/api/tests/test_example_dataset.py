"""The Vaga-lume example is the answer key for Drop. Check it from the files, not the generator."""

import importlib.util
import json
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

ROOT = Path(__file__).resolve().parents[3]
FILES = ROOT / "apps/web/public/samples/vaga-lume"
EXAMPLE = ROOT / "examples/vaga-lume"


@pytest.fixture(scope="module")
def truth():
    return json.loads((EXAMPLE / "truth.json").read_text(encoding="utf-8"))


@pytest.fixture(scope="module")
def t():
    read = {"sep": ";", "decimal": ",", "dtype": {"cpf": str}}
    tables = {
        name: pd.read_csv(FILES / f"{name}.csv", **read)
        for name in ("clientes", "pedidos", "itens", "pagamentos")
    }
    tables |= pd.read_excel(FILES / "produtos.xlsx", sheet_name=None)
    for name in ("pedidos", "pagamentos"):
        tables[name]["data"] = pd.to_datetime(tables[name]["data"], format="%d/%m/%Y")
    return tables


def test_files_match_the_generator(truth):
    spec = importlib.util.spec_from_file_location("vaga_lume", EXAMPLE / "generate.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    _tables, rebuilt = module.build()
    assert json.loads(json.dumps(rebuilt)) == truth


def test_sizes_and_links(t, truth):
    assert {name: len(df) for name, df in t.items()} == truth["tables"]
    unknown = ~t["pedidos"]["id_cliente"].isin(t["clientes"]["id_cliente"])
    assert sorted(t["pedidos"].loc[unknown, "id_pedido"]) == (
        truth["errors"]["orders_with_unknown_client"]
    )
    for left, right in truth["links"][1:]:
        (lt, lc), (rt, rc) = left.split("."), right.split(".")
        assert t[lt][lc].isin(t[rt][rc]).all()


def test_planted_errors(t, truth):
    errors, paid = truth["errors"], t["pagamentos"]
    items = t["itens"]
    lines = (items.quantidade * items.preco_unitario * (1 - items.desconto_pct / 100)).round(2)
    total = lines.groupby(items.id_pedido).sum().round(2)
    assert sorted(set(t["pedidos"].id_pedido) - set(paid.id_pedido)) == (
        errors["orders_without_payment"]
    )
    times = paid.id_pedido.value_counts()
    assert sorted(times[times > 1].index) == errors["orders_paid_twice"]
    first = paid.drop_duplicates("id_pedido").set_index("id_pedido").valor
    gap = (first - total.reindex(first.index)).abs()
    assert sorted(gap[gap > 0.011].index) == errors["payments_with_wrong_value"]
    cpf = t["clientes"].cpf
    assert sorted(cpf[cpf.duplicated()]) == errors["clients_registered_twice"]
    assert t["pedidos"].nota.isna().sum() == truth["empty_ratings"]


def test_planted_findings(t, truth):
    expect = {f["kind"]: f["expect"] for f in truth["findings"]}
    orders = t["pedidos"].merge(t["clientes"][["id_cliente", "regiao"]], how="left")
    cut = expect["threshold"]["last_good_day"]
    good, bad = (orders.nota[m].mean() for m in (orders.dias_entrega <= cut, orders.dias_entrega > cut))
    assert good == pytest.approx(expect["threshold"]["mean_until"], abs=0.01)
    assert bad == pytest.approx(expect["threshold"]["mean_after"], abs=0.01)

    south = orders[orders.regiao == "Sul"]
    after = south.data >= expect["before_after"]["from"]
    assert south.dias_entrega[~after].mean() == pytest.approx(
        expect["before_after"]["mean_before"], abs=0.01
    )
    assert south.dias_entrega[after].mean() == pytest.approx(
        expect["before_after"]["mean_after"], abs=0.01
    )

    sold = t["itens"].merge(t["produtos"]).merge(orders[["id_pedido", "regiao"]]).dropna(subset="regiao")
    share = pd.crosstab(sold.regiao, sold.categoria, normalize="index")["Externa"] * 100
    assert share["Nordeste"] == pytest.approx(expect["category_cross"]["share_pct"], abs=0.1)
    assert share.drop("Nordeste").max() < share["Nordeste"] / 2


def test_decoys_have_no_relation(t, truth):
    rng = np.random.default_rng(0)
    paid = t["pagamentos"].drop_duplicates("id_pedido")[["id_pedido", "forma"]]
    orders = t["pedidos"].merge(paid, how="inner")
    for left, right in truth["not_findings"]:
        df = orders[[left.split(".")[1], right.split(".")[1]]].dropna()
        codes, values = pd.factorize(df.iloc[:, 0])[0], df.iloc[:, 1].to_numpy(float)
        size = np.bincount(codes)

        def spread(v, codes=codes, size=size):
            return float((size * (np.bincount(codes, v) / size - v.mean()) ** 2).sum())

        chance = [spread(rng.permutation(values)) for _ in range(500)]
        assert (np.array(chance) >= spread(values)).mean() > 0.05, (left, right)


def test_people_are_fictional(t):
    people = t["clientes"]
    assert people.cpf.str.startswith("000.00").all()
    assert people.email.str.endswith("@example.com").all()
