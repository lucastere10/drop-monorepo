"""The finding engine against two made-up companies with known answers, and against chance."""

import json
import re
import time
from datetime import date
from pathlib import Path

import numpy as np
import pandas as pd
import pytest
from jsonschema import Draft202012Validator

from core.services.findings import analyze, dataset, stats
from core.services.findings.quality import find_issues
from tests import support_desk

ROOT = Path(__file__).resolve().parents[3]
FILES = ROOT / "apps/web/public/samples/vaga-lume"
SCHEMA = json.loads((ROOT / "contracts/finding.schema.json").read_text(encoding="utf-8"))
MASKS = {"nome": "Pessoa", "cpf": "CPF", "email": "E-mail", "telefone": "Telefone"}


@pytest.fixture(scope="module")
def truth():
    return json.loads((ROOT / "examples/vaga-lume/truth.json").read_text(encoding="utf-8"))


@pytest.fixture(scope="module")
def shop():
    tables = {
        name: pd.read_csv(FILES / f"{name}.csv", sep=";", decimal=",", dtype={"cpf": str})
        for name in ("clientes", "pedidos", "itens", "pagamentos")
    }
    tables |= pd.read_excel(FILES / "produtos.xlsx", sheet_name=None)
    for table, column in (("pedidos", "data"), ("pagamentos", "data"), ("clientes", "cadastro")):
        tables[table][column] = pd.to_datetime(tables[table][column], format="%d/%m/%Y")
    return tables


@pytest.fixture(scope="module")
def desk():
    return support_desk.build()


@pytest.fixture(scope="module")
def shop_result(shop):
    return analyze(shop)


@pytest.fixture(scope="module")
def desk_result(desk):
    return analyze(desk)


def facts(result, id: str) -> dict:
    finding = next(f for f in result.findings if f["id"] == id)
    return {fact["id"]: fact["value"] for fact in finding["facts"]}


def issue(result, code: str, *columns: str) -> tuple[int, int]:
    found = [q for q in result.quality if q["code"] == code and set(columns) <= set(q["columns"])]
    assert len(found) == 1, (code, columns, found)
    return found[0]["count"], found[0]["total"]


# --- Vaga-lume ----------------------------------------------------------------------------------


def test_the_planted_findings_in_order(shop_result):
    """The obvious comes first, which is why the AI chooses afterwards."""
    assert [f["id"] for f in shop_result.findings] == [
        "relation:produtos.preco_tabela>produtos.custo",
        "relation:itens.desconto_pct>itens.quantidade",
        "threshold:pedidos.dias_entrega>pedidos.nota",
        "change_over_time:pedidos.data>pedidos.canal",
        "before_after:pedidos.data>pedidos.dias_entrega:clientes.regiao",
        "group_difference:clientes.regiao>pedidos.dias_entrega",
        "concentration:produtos.sku>receita",
        "category_cross:clientes.regiao>produtos.categoria",
    ]


def test_planted_numbers_match_the_answer_key(shop_result, truth):
    expect = {f["kind"]: f["expect"] for f in truth["findings"]}

    got = facts(shop_result, "threshold:pedidos.dias_entrega>pedidos.nota")
    want = expect["threshold"]
    assert (got["cut"], got["until"], got["after"]) == (
        want["last_good_day"],
        want["mean_until"],
        want["mean_after"],
    )
    got = facts(shop_result, "concentration:produtos.sku>receita")
    want = expect["concentration"]
    assert (got["top"], got["total"], got["share"]) == (
        want["top_items"],
        want["of_items"],
        want["revenue_share_pct"],
    )
    got = facts(shop_result, "change_over_time:pedidos.data>pedidos.canal")
    want = expect["change_over_time"]
    assert (got["group"], got["since"], got["before"], got["after"]) == (
        want["value"],
        want["from"],
        want["orders_per_month_before"],
        want["orders_per_month_after"],
    )
    got = facts(shop_result, "category_cross:clientes.regiao>produtos.categoria")
    want = expect["category_cross"]
    assert [got["group"], got["category"]] == want["pair"]
    assert (got["share"], got["elsewhere"]) == (want["share_pct"], want["share_elsewhere_pct"])

    got = facts(shop_result, "relation:itens.desconto_pct>itens.quantidade")
    want = expect["relation"]
    assert (got["direction"], got["low"], got["high"]) == ("aumenta", 0, 20)
    assert got["mean_low"] == want["mean_units_no_discount"]
    assert got["mean_high"] == want["mean_units_20pct"]

    got = facts(shop_result, "before_after:pedidos.data>pedidos.dias_entrega:clientes.regiao")
    want = expect["before_after"]
    assert (got["group"], got["since"], got["before"], got["after"]) == (
        want["group"],
        want["from"],
        want["mean_before"],
        want["mean_after"],
    )
    got = facts(shop_result, "group_difference:clientes.regiao>pedidos.dias_entrega")
    want = expect["group_difference"]
    assert (got["group"], got["mean"], got["elsewhere"]) == (
        want["group"],
        want["mean"],
        want["mean_elsewhere"],
    )
    assert (got["other_end"], got["mean_other_end"]) == (want["other_end"], want["mean_other_end"])


def test_decoys_are_not_reported(shop_result, truth):
    for left, right in truth["not_findings"]:
        for finding in shop_result.findings:
            used = {f"{c['table']}.{c['name']}" for c in finding["columns"]}
            assert not {left, right} <= used, finding["id"]


def test_quality_counts_are_exact(shop_result, truth):
    errors = truth["errors"]
    orders, paid = truth["tables"]["pedidos"], truth["tables"]["pagamentos"]
    clients = truth["tables"]["clientes"]
    expected = {
        ("missing_match", ("pedidos.id_pedido", "pagamentos.id_pedido")): (
            len(errors["orders_without_payment"]),
            orders,
        ),
        ("missing_match", ("pedidos.id_cliente", "clientes.id_cliente")): (
            len(errors["orders_with_unknown_client"]),
            orders,
        ),
        ("duplicate", ("pagamentos.id_pedido",)): (len(errors["orders_paid_twice"]), paid),
        ("duplicate", ("clientes.cpf",)): (len(errors["clients_registered_twice"]), clients),
        ("value_mismatch", ("pagamentos.valor", "itens.quantidade")): (
            len(errors["payments_with_wrong_value"]),
            paid,
        ),
        ("empty_values", ("pedidos.nota",)): (truth["empty_ratings"], orders),
        ("different_spelling", ("clientes.cidade",)): (40, clients),
    }
    for (code, columns), want in expected.items():
        assert issue(shop_result, code, *columns) == want
    # Nothing else is called a problem.
    assert len(shop_result.quality) == len(expected)


def test_quality_points_to_the_right_rows(shop, truth):
    """Equal counts could still be the wrong rows."""
    found = {(i.code, i.columns[0]): i.rows for i in find_issues(dataset.build(shop))}

    def ids(code, table, column, show):
        return sorted(shop[table][show].iloc[found[code, (table, column)]].astype(str))

    errors = truth["errors"]
    assert (
        ids("missing_match", "pedidos", "id_pedido", "id_pedido")
        == errors["orders_without_payment"]
    )
    assert (
        ids("missing_match", "pedidos", "id_cliente", "id_pedido")
        == (errors["orders_with_unknown_client"])
    )
    assert ids("duplicate", "pagamentos", "id_pedido", "id_pedido") == errors["orders_paid_twice"]
    assert (
        ids("value_mismatch", "pagamentos", "valor", "id_pedido")
        == (errors["payments_with_wrong_value"])
    )
    assert ids("duplicate", "clientes", "cpf", "cpf") == errors["clients_registered_twice"]
    city = shop["clientes"].cidade
    spelled = sorted(v for forms in truth["city_spellings"].values() for v in forms)
    assert sorted(set(city.iloc[found["different_spelling", ("clientes", "cidade")]])) == spelled


def test_it_does_not_know_vaga_lume(shop, truth):
    """With every table and column renamed to a code, the patterns are still there."""
    secret = {
        f"t{i}": shop[name].rename(columns={c: f"c{j}" for j, c in enumerate(shop[name].columns)})
        for i, name in enumerate(shop)
    }
    result = analyze(secret)
    assert {f["kind"] for f in result.findings} == {f["kind"] for f in truth["findings"]}
    cut = next(f for f in result.findings if f["kind"] == "threshold")
    assert cut["facts"][0]["value"] == 10


def test_masked_upload_gives_the_same_answer(shop, shop_result, tmp_path):
    """The real path: masked values in a plain CSV, typed by the manifest."""
    manifest = json.loads(
        (ROOT / "contracts/examples/protected-upload.json").read_text(encoding="utf-8")
    )
    tables = {}
    for table in manifest["tables"]:
        df = shop[table["id"]].copy()
        for column in [c for c in df.columns if c in MASKS and table["id"] == "clientes"]:
            codes = pd.factorize(df[column])[0] + 1
            df[column] = [f"{MASKS[column]} {code:04d}" for code in codes]
        df = df[[c["name"] for c in table["columns"]]]
        path = tmp_path / f"{table['id']}.csv"
        df.to_csv(path, index=False)
        tables[table["id"]] = pd.read_csv(path)
    result = analyze(tables, manifest)
    assert result.findings == shop_result.findings
    # Only the codes shown differ: the CPF is masked in one of them.
    for masked, real in zip(result.quality, shop_result.quality, strict=True):
        assert masked | {"rows": {}} == real | {"rows": {}}
        assert len(masked["rows"]["values"]) == len(real["rows"]["values"])

    data = dataset.build(tables)  # Codes are recognised without the manifest too.
    assert {data.columns["clientes", c].role for c in MASKS} == {"identifier"}


# --- a second company -----------------------------------------------------------------------------


def test_second_company(desk_result):
    assert sorted(f["id"] for f in desk_result.findings) == [
        "before_after:tickets.openedat>tickets.replies:agents.squad",
        "category_cross:companies.segment>tickets.topic",
        "change_over_time:tickets.openedat>tickets.channel",
        "concentration:companies.id>invoices.total_amount",
        "group_difference:companies.country>tickets.firstreplyminutes",
        "relation:agents.seniorityyears>tickets.handlingminutes",
        "threshold:tickets.waitminutes>tickets.csat",
    ]
    assert facts(desk_result, "threshold:tickets.waitminutes>tickets.csat")["cut"] == (
        support_desk.SLOW_MINUTES
    )
    chat = facts(desk_result, "change_over_time:tickets.openedat>tickets.channel")
    assert (chat["group"], chat["since"]) == ("chat", support_desk.CHAT_OPENS.isoformat())
    assert chat["after"] > 3 * chat["before"]
    night = facts(desk_result, "before_after:tickets.openedat>tickets.replies:agents.squad")
    assert (night["group"], night["since"]) == ("Night", support_desk.NEW_TOOL.isoformat())
    cross = facts(desk_result, "category_cross:companies.segment>tickets.topic")
    assert (cross["group"], cross["category"]) == ("Enterprise", "integration")
    country = facts(desk_result, "group_difference:companies.country>tickets.firstreplyminutes")
    assert country["group"] == support_desk.FAR_COUNTRY
    assert country["mean"] > country["elsewhere"] + 15
    relation = facts(desk_result, "relation:agents.seniorityyears>tickets.handlingminutes")
    assert relation["direction"] == "diminui"


def test_owners_are_shown_by_name(shop_result, desk_result):
    for result, name in ((shop_result, "Luminária Externa 1"), (desk_result, "Company 157")):
        chart = next(f for f in result.findings if f["kind"] == "concentration")["chart"]
        assert chart["data"][0]["x"] == name


def test_second_company_quality(desk_result):
    assert issue(desk_result, "missing_match", "tickets.companyId", "companies.id") == (14, 5000)
    assert issue(desk_result, "empty_values", "tickets.companyId") == (31, 5000)
    assert issue(desk_result, "different_spelling", "companies.country") == (12, 300)
    assert issue(desk_result, "value_mismatch", "invoices.total amount") == (7, 1500)
    assert len(desk_result.quality) == 4


# --- chance ---------------------------------------------------------------------------------------


def shuffled(tables, seed: int, *, redraw_links: bool):
    """Every column on its own, so nothing goes with anything.

    Shuffling a key keeps how many times each product was sold, so a real concentration stays.
    `redraw_links` also sends each row to a random product, client or order.
    """
    rng = np.random.default_rng(seed)
    out = {
        name: pd.DataFrame({c: df[c].iloc[rng.permutation(len(df))].to_numpy() for c in df})
        for name, df in tables.items()
    }
    for link in dataset.build(tables).links if redraw_links else ():
        known = tables[link.parent][link.parent_column].dropna().unique()
        out[link.child][link.child_column] = rng.choice(known, len(out[link.child]))
    return out


@pytest.mark.parametrize("seed", range(8))
def test_shuffled_data_has_no_findings(shop, desk, seed):
    for tables in (shop, desk):
        assert analyze(shuffled(tables, seed, redraw_links=True)).findings == []


@pytest.mark.parametrize("seed", range(4))
def test_shuffled_columns_keep_only_the_concentration(shop, seed):
    """It is still true: the same products still appear in most sales."""
    found = analyze(shuffled(shop, seed, redraw_links=False)).findings
    assert {f["kind"] for f in found} <= {"concentration"}


def test_p_values_are_honest_without_help_from_effect_size():
    """With no relation, 5% of the p-values fall below 5%, also when the value has few owners."""
    rng = np.random.default_rng(3)
    by_row, by_owner = [], []
    for _ in range(300):
        owner = rng.integers(0, 30, 600)
        x, y = rng.normal(size=30)[owner], rng.normal(size=30)[owner] + rng.normal(size=600)
        rank_x, rank_y = stats.ranks(x), stats.ranks(y)
        by_owner.append(stats.correlation_chance(rank_x, rank_y, owner, None, rng))
        by_row.append(stats.correlation_chance(rank_x, rank_y, None, np.arange(600), rng))
    assert np.mean(np.array(by_owner) < 0.05) < 0.09
    assert np.mean(np.array(by_row) < 0.05) > 0.3  # What counting rows as owners would do.


def test_a_supplier_is_judged_by_its_products_not_by_its_sales():
    """Each product has its own price, so some supplier always looks cheaper. That is luck."""
    honest, naive = [], []
    for seed in range(200):
        rng = np.random.default_rng(seed)
        product = rng.integers(0, 40, 2000)
        supplier = rng.integers(0, 6, 40)[product]
        price = rng.normal(size=40)[product] + rng.normal(size=2000)
        honest.append(stats.difference_chance(supplier, price, product, None, 6, rng))
        naive.append(stats.difference_chance(supplier, price, None, np.arange(2000), 6, rng))
    assert np.mean(np.array(honest) < 0.05) < 0.1
    assert np.mean(np.array(naive) < 0.05) > 0.5


def test_a_difference_explained_by_another_is_told_once():
    """One branch is slower, and slowness lowers the rating: the branch itself changes nothing."""
    rng = np.random.default_rng(8)
    branch = rng.choice(["Centro", "Norte", "Porto", "Sul"], 3000)
    wait = np.round(rng.normal(np.where(branch == "Porto", 34, 20), 5))
    df = pd.DataFrame(
        {
            "filial": branch,
            "espera": wait,
            "nota": np.round(10 - wait / 6 + rng.normal(0, 1, 3000), 1),
        }
    )
    found = [f["id"] for f in analyze({"visitas": df}).findings]
    assert sorted(found) == [
        "group_difference:visitas.filial>visitas.espera",
        "relation:visitas.espera>visitas.nota",
    ]


def test_the_chart_of_a_difference_shows_the_middle_half(shop_result, shop):
    chart = next(f for f in shop_result.findings if f["kind"] == "group_difference")["chart"]
    orders = shop["pedidos"].merge(shop["clientes"][["id_cliente", "regiao"]], on="id_cliente")
    north = orders.dias_entrega[orders.regiao == "Norte"]
    point = next(p for p in chart["data"] if p["highlight"])
    assert (point["x"], point["low"], point["high"], point["value"]) == (
        "Norte",
        north.quantile(0.25),
        north.quantile(0.75),
        len(north),
    )
    assert chart["marks"][0]["axis"] == "y"


def test_correction_counts_every_test():
    assert stats.adjust([0.001], 1)[0] == pytest.approx(0.001)
    assert stats.adjust([0.001], 400)[0] == pytest.approx(0.4)
    assert list(stats.adjust([0.03, 0.01], 2)) == pytest.approx([0.03, 0.02])


# --- how it behaves ---------------------------------------------------------------------------------


def test_every_finding_follows_the_contract(shop_result, desk_result):
    validator = Draft202012Validator(SCHEMA)
    for result in (shop_result, desk_result):
        for finding in result.findings:
            validator.validate(json.loads(json.dumps(finding)))
            ids = [fact["id"] for fact in finding["facts"]]
            assert len(ids) == len(set(ids))
        assert len({f["id"] for f in result.findings}) == len(result.findings)
        for q in result.quality:
            assert 1 <= q["count"] <= q["total"]
            assert not re.search(r"\d", q["message"])


def test_the_web_page_shows_the_examples_of_the_contract():
    """The Docker image of the web only receives apps/web, so the page has its own copy."""
    copy = ROOT / "apps/web/app/samples/graficos/findings.json"
    original = ROOT / "contracts/examples/findings.json"
    assert json.loads(copy.read_text(encoding="utf-8")) == json.loads(
        original.read_text(encoding="utf-8")
    )


def test_types_from_the_protected_upload(shop, shop_result):
    """That reader gives columns that accept null: `Int64`, `boolean` and `string`."""
    tables = {name: df.convert_dtypes() for name, df in shop.items()}
    assert str(tables["pedidos"].nota.dtype) == "Int64"
    assert analyze(tables) == shop_result


def test_same_data_same_answer(shop, shop_result):
    before = {name: df.copy() for name, df in shop.items()}
    again = analyze(dict(reversed(shop.items())))
    assert again == shop_result
    for name, df in shop.items():
        pd.testing.assert_frame_equal(df, before[name])


def test_vaga_lume_takes_less_than_ten_seconds(shop):
    start = time.perf_counter()
    analyze(shop)
    assert time.perf_counter() - start < 10


def test_joining_never_multiplies_rows(shop):
    data = dataset.build(shop)
    links = {(f"{k.child}.{k.child_column}", f"{k.parent}.{k.parent_column}") for k in data.links}
    assert links == {
        ("itens.id_pedido", "pedidos.id_pedido"),
        ("itens.sku", "produtos.sku"),
        ("pagamentos.id_pedido", "pedidos.id_pedido"),
        ("pedidos.id_cliente", "clientes.id_cliente"),
        ("produtos.id_fornecedor", "fornecedores.id_fornecedor"),
    }
    region = data.columns["clientes", "regiao"]
    assert len(data.at("itens", region)) == len(shop["itens"])
    # Payments and items meet in the order, never with each other.
    assert data.bases(("pagamentos", "itens")) == []


def test_numbers_do_not_link_by_coincidence():
    """Quantities from 1 to 9 fit inside any list of ids."""
    tables = {
        "sales": pd.DataFrame({"id": range(1, 101), "quantity": np.resize(range(1, 10), 100)}),
        "stores": pd.DataFrame({"id": range(1, 51), "city": np.resize(["A", "B"], 50)}),
    }
    assert dataset.build(tables).links == []


@pytest.mark.parametrize(
    ("values", "main"),
    [
        (["São Paulo"] * 3 + ["SAO PAULO", "S. Paulo"], ["São Paulo"]),
        (["A+", "A+", "A-", "O+"], ["A+", "A-", "O+"]),
        (["Maria Souza", "Mario Souza", "M. Souza"], ["M. Souza", "Maria Souza", "Mario Souza"]),
        (["Centro-Oeste", "Centro-Oeste", "centro oeste"], ["Centro-Oeste"]),
    ],
)
def test_spellings(values, main):
    unified, _ = dataset._unify_spelling(pd.Series(values))
    assert sorted(set(unified)) == main


def test_when_everything_falls_it_is_told_once():
    """If the company halves, each of its groups halves too, and that is one finding."""
    rng = np.random.default_rng(5)
    days = pd.date_range(date(2025, 1, 1), date(2026, 6, 30))
    weight = np.where(days < "2025-10-01", 2.0, 0.8)
    df = pd.DataFrame(
        {
            "data": rng.choice(days, 3000, p=weight / weight.sum()),
            "canal": rng.choice(["site", "loja", "telefone"], 3000),
            "turno": rng.choice(["manhã", "tarde"], 3000),
        }
    )
    found = analyze({"vendas": df}).findings
    assert [f["id"] for f in found] == ["change_over_time:vendas.data"]
    assert found[0]["chart"]["marks"][0]["at"] == "2025-10-01"


def test_steady_growth_is_not_called_a_sudden_change():
    rng = np.random.default_rng(6)
    days = pd.date_range(date(2025, 1, 1), date(2026, 6, 30))
    weight = np.linspace(1, 4, len(days))
    df = pd.DataFrame({"data": rng.choice(days, 6000, p=weight / weight.sum())})
    found = analyze({"vendas": df}).findings
    assert [f["kind"] for f in found] == ["change_over_time"]
    assert found[0]["chart"]["marks"] == []
    assert {"from", "to"} <= {fact["id"] for fact in found[0]["facts"]}


def test_arithmetic_is_not_a_finding():
    """A total grows with the quantity by definition."""
    rng = np.random.default_rng(7)
    units, price = rng.integers(1, 20, 800), np.round(rng.uniform(5, 50, 800), 2)
    df = pd.DataFrame({"quantidade": units, "preco": price, "total": np.round(units * price, 2)})
    assert analyze({"vendas": df}).findings == []


@pytest.mark.parametrize(
    "tables",
    [
        {},
        {"vazia": pd.DataFrame({"a": []})},
        {"uma_linha": pd.DataFrame({"a": [1], "b": ["x"]})},
        {"nulos": pd.DataFrame({"a": [None] * 50, "b": range(50)})},
        {"igual": pd.DataFrame({"a": [1] * 50, "data": pd.to_datetime(["2025-01-01"] * 50)})},
    ],
)
def test_poor_data_gives_an_empty_answer(tables):
    assert analyze(tables).findings == []
