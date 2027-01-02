"""The health of the data, against two made-up companies where each error is planted on purpose."""

import json
from io import StringIO
from pathlib import Path

import numpy as np
import pandas as pd
import pytest
from jsonschema import Draft202012Validator

from core.services.findings import analyze, dataset
from core.services.findings.quality import check
from tests import support_desk
from tests.masked import masked_vaga_lume

ROOT = Path(__file__).resolve().parents[3]
SCHEMA = json.loads((ROOT / "contracts/report.schema.json").read_text(encoding="utf-8"))
SAMPLES = ("work-stress", "customer-segmentation", "real-estate-pricing", "grade-prediction")
SAMPLES += ("health-risk",)


def clean_shop() -> dict[str, pd.DataFrame]:
    """Vaga-lume without its planted errors."""
    tables = {}
    for entry, text in masked_vaga_lume():
        df = pd.read_csv(StringIO(text))
        for column in entry["columns"]:
            if column["type"] == "date":
                df[column["name"]] = pd.to_datetime(df[column["name"]])
        tables[entry["id"]] = df
    clients, orders, items, paid = (
        tables[t] for t in ("clientes", "pedidos", "itens", "pagamentos")
    )
    clients = clients.drop_duplicates("cpf").reset_index(drop=True)
    clients["cidade"] = clients.cidade.replace(["S. Paulo", "SAO PAULO"], "São Paulo")
    lost = ~orders.id_cliente.isin(clients.id_cliente)
    orders.loc[lost, "id_cliente"] = clients.id_cliente[0]
    orders["nota"] = orders.nota.fillna(4)
    amount = (items.quantidade * items.preco_unitario * (1 - items.desconto_pct / 100)).round(2)
    paid = pd.DataFrame(
        {
            "id_pagamento": [f"G{i:05d}" for i in range(len(orders))],
            "id_pedido": orders.id_pedido,
            "data": orders.data,
            "valor": orders.id_pedido.map(amount.groupby(items.id_pedido).sum()).round(2),
            "forma": np.resize(paid.forma.unique(), len(orders)),
        }
    )
    return {**tables, "clientes": clients, "pedidos": orders, "pagamentos": paid}


def clean_desk() -> dict[str, pd.DataFrame]:
    tables = support_desk.build()
    tickets, companies, invoices = (tables[t] for t in ("tickets", "companies", "invoices"))
    companies["country"] = companies.country.replace("BRAZIL", "Brazil")
    tickets["companyId"] = tickets.companyId.replace(9999, 1).fillna(1).astype(int)
    invoices["total amount"] = (invoices.qty * invoices["unit price"]).round(2)
    return tables


@pytest.fixture
def shop():
    return clean_shop()


@pytest.fixture
def desk():
    return clean_desk()


def some(df: pd.DataFrame, rate: float, seed: int = 3) -> np.ndarray:
    """Positions, in the order of the file."""
    size = max(1, round(len(df) * rate))
    return np.sort(np.random.default_rng(seed).choice(len(df), size, replace=False))


def put(df: pd.DataFrame, rows, column: str, value) -> None:
    if isinstance(value, float):
        df[column] = df[column].astype(float)
    df.iloc[rows, df.columns.get_loc(column)] = value


def found(tables, code: str, *columns: str):
    """The only problem of this kind in these columns."""
    wanted = [tuple(c.split(".", 1)) for c in columns]
    issues = [i for i in check(dataset.build(tables)).issues if i.code == code]
    issues = [i for i in issues if set(wanted) <= set(i.columns)]
    assert len(issues) == 1, issues
    return issues[0]


def messages(result, part: str) -> list[str]:
    return [entry["message"] for entry in result.health[part]]


# --- clean data -----------------------------------------------------------------------------------


def test_clean_companies_get_an_a_and_say_what_passed(shop, desk):
    for tables in (shop, desk):
        result = analyze(tables)
        assert result.health["grade"] == "A", result.quality
        assert result.quality == result.health["not_checked"] == []
        assert 5 <= len(result.health["passed"]) <= 8
    assert "Pagamentos: valor igual à soma de Itens em 4.000 linhas" in messages(
        analyze(shop), "passed"
    )
    assert {"Todo item tem um pedido", "Nada em Pedidos sem pagamento"} <= {
        p.message for p in check(dataset.build(shop)).passed
    }


@pytest.mark.parametrize("name", SAMPLES)
def test_no_false_alarm_in_the_single_table_samples(name):
    df = pd.read_csv(ROOT / f"apps/web/public/samples/{name}.csv")
    result = analyze({name.replace("-", "_"): df})
    assert (result.health["grade"], result.quality) == ("A", [])
    assert result.health["passed"]


def test_the_code_of_a_file_with_any_name():
    sales = pd.DataFrame({"Nº Pedido": [f"{i:05d}" for i in range(200)], "Valor": np.arange(200.0)})
    sales.loc[5, "Nº Pedido"] = "00004"
    result = analyze({"Planilha1": sales})
    assert result.quality[0]["message"] == "Linhas de Planilha 1 com código repetido"
    assert result.quality[0]["rows"] == {"label": "Nº Pedido", "values": ["00004"]}


def test_few_rows():
    tables = {"vendas": pd.DataFrame({"produto": ["a", "b", "b"], "valor": [1.5, 2.0, 3.1]})}
    health = analyze(tables).health
    assert health["grade"] == "A"
    assert [p["message"] for p in health["passed"]] == [
        "Nenhuma linha repetida em Vendas",
        "Nenhum campo vazio nas colunas usadas de Vendas",
    ]
    assert analyze({}).health["passed"] == []
    health = analyze({**tables, "metas": pd.DataFrame({"mes": []})}).health
    assert (health["grade"], len(health["not_checked"])) == ("C", 1)


# --- planted errors: the grade, the count and the exact rows ------------------------------------------

RATES = [(0.005, "B"), (0.03, "C"), (0.1, "D"), (0.3, "E")]


@pytest.mark.parametrize("rate, grade", RATES)
def test_wrong_payments(shop, rate, grade):
    paid = shop["pagamentos"]
    rows = some(paid, rate)
    put(paid, rows, "valor", (paid.valor.iloc[rows] * 1.37).round(2) + 1)
    assert list(found(shop, "value_mismatch", "pagamentos.valor").rows) == list(rows)
    result = analyze(shop)
    assert result.health["grade"] == grade
    assert "pagamentos com valor diferente da soma de Itens" in result.health["reason"]
    assert result.quality[0]["rows"] == {
        "label": "Pagamento",
        "values": paid.id_pagamento.iloc[rows[:20]].tolist(),
    }


@pytest.mark.parametrize("rate, grade", RATES)
def test_wrong_totals_in_the_same_table(desk, rate, grade):
    invoices = desk["invoices"]
    rows = some(invoices, rate)
    put(invoices, rows, "total amount", invoices["total amount"].iloc[rows] + 3)
    assert list(found(desk, "value_mismatch", "invoices.total amount").rows) == list(rows)
    assert analyze(desk).health["grade"] == grade


@pytest.mark.parametrize("rate, grade", RATES)
def test_rows_that_point_to_nothing(shop, rate, grade):
    orders = shop["pedidos"]
    rows = some(orders, rate)
    put(orders, rows, "id_cliente", "C9999")
    issue = found(shop, "missing_match", "pedidos.id_cliente", "clientes.id_cliente")
    assert list(issue.rows) == list(rows)
    assert analyze(shop).health["grade"] == grade


@pytest.mark.parametrize("rate, grade", RATES[:3])
def test_orders_without_payment(shop, rate, grade):
    rows = some(shop["pedidos"], rate)
    shop["pagamentos"] = shop["pagamentos"].drop(index=rows)
    issue = found(shop, "missing_match", "pedidos.id_pedido", "pagamentos.id_pedido")
    assert (issue.message, list(issue.rows)) == ("Pedidos sem pagamento", list(rows))
    assert analyze(shop).health["grade"] == grade


@pytest.mark.parametrize("rate, grade", RATES)
def test_paid_twice(shop, rate, grade):
    paid = shop["pagamentos"]
    again = paid.iloc[some(paid, rate)].assign(id_pagamento=lambda d: "X" + d.id_pagamento)
    shop["pagamentos"] = pd.concat([paid, again], ignore_index=True)
    issue = found(shop, "duplicate", "pagamentos.id_pedido")
    assert list(issue.rows) == list(range(len(paid), len(paid) + len(again)))
    # 30% more rows make 23% of the new table.
    assert analyze(shop).health["grade"] == grade


@pytest.mark.parametrize("rate, grade", RATES)
def test_clients_registered_twice(shop, rate, grade):
    clients = shop["clientes"]
    again = clients.iloc[some(clients, rate)].assign(id_cliente=lambda d: "X" + d.id_cliente)
    shop["clientes"] = pd.concat([clients, again], ignore_index=True)
    issue = found(shop, "duplicate", "clientes.cpf")
    assert list(issue.rows) == list(range(len(clients), len(clients) + len(again)))
    result = analyze(shop)
    assert result.health["grade"] == grade
    assert len(result.quality) == 1  # The CPF, the e-mail and the phone are one problem.
    assert result.quality[0]["rows"]["values"] == again.cpf.tolist()[:20]


@pytest.mark.parametrize(
    "column, code, change",
    [
        ("quantidade", "impossible_value", lambda v: -v),
        ("preco_unitario", "impossible_value", lambda v: -v),
        ("desconto_pct", "impossible_value", lambda v: v + 200),
        ("preco_unitario", "empty_values", lambda v: np.nan),
    ],
)
def test_wrong_items(shop, column, code, change):
    items = shop["itens"]
    rows = some(items, 0.02)
    put(items, rows, column, items[column].iloc[rows].map(change).astype(float).to_numpy())
    issue = found(shop, code, f"itens.{column}")
    assert (list(issue.rows), issue.effect) == (list(rows), "total")
    assert analyze(shop).health["grade"] in "CD"


def test_impossible_durations_and_dates(shop, desk):
    tickets, orders = desk["tickets"], shop["pedidos"]
    rows = some(tickets, 0.004)
    put(tickets, rows, "waitMinutes", -5.0)
    assert list(found(desk, "impossible_value", "tickets.waitMinutes").rows) == list(rows)

    rows = some(orders, 0.001)
    put(orders, rows, "data", pd.Timestamp("2062-03-01"))
    assert list(found(shop, "impossible_value", "pedidos.data").rows) == list(rows)
    put(orders, rows, "data", pd.Timestamp("1900-01-01"))
    assert list(found(shop, "impossible_value", "pedidos.data").rows) == list(rows)


@pytest.mark.parametrize("rate, grade", [(0.08, "B"), (0.25, "C"), (0.5, "C"), (0.9, "A")])
def test_empty_cells_that_no_total_uses(shop, rate, grade):
    """Almost always empty is how an optional column looks."""
    orders = shop["pedidos"]
    rows = some(orders, rate)
    put(orders, rows, "nota", np.nan)
    issue = found(shop, "empty_values", "pedidos.nota")
    assert list(issue.rows) == list(rows)
    assert issue.effect == ("look" if grade == "A" else "gap")
    assert analyze(shop).health["grade"] == grade


def test_other_spellings(shop):
    clients = shop["clientes"]
    rows = np.flatnonzero(clients.cidade == "São Paulo")[:30]
    put(clients, rows, "cidade", "SAO PAULO")
    issue = found(shop, "different_spelling", "clientes.cidade")
    assert list(issue.rows) == list(rows)
    assert issue.message == "Clientes com outra grafia em cidade, como “SAO PAULO”"
    assert analyze(shop).health["grade"] == "B"


def test_a_value_far_above_the_others_does_not_change_the_grade(desk):
    tickets = desk["tickets"]
    rows = some(tickets, 0.0006)
    put(tickets, rows, "waitMinutes", 9000.0)
    issue = found(desk, "extreme_value", "tickets.waitMinutes")
    assert (list(issue.rows), issue.effect) == (list(rows), "look")
    assert analyze(desk).health["grade"] == "A"


# --- what could not be checked ------------------------------------------------------------------------


def test_most_payments_wrong_is_said(shop):
    paid = shop["pagamentos"]
    rows = some(paid, 0.7)
    put(paid, rows, "valor", (paid.valor.iloc[rows] * 1.37).round(2) + 1)
    health = analyze(shop).health
    assert health["grade"] == "D"
    (doubt,) = health["not_checked"]
    assert doubt["message"] == (
        "Não deu para conferir valor de Pagamentos com a soma de Itens, porque só 30% dos valores "
        "são iguais: pode ser desconto, frete ou erro."
    )
    assert not [p for p in health["passed"] if p["code"] == "value_mismatch"]


def test_tables_that_should_link_and_do_not(shop):
    shop["pedidos"]["id_cliente"] = "X" + shop["pedidos"].id_cliente
    health = analyze(shop).health
    assert health["grade"] == "C"
    (doubt,) = health["not_checked"]
    assert doubt["message"] == (
        "Não deu para conferir a ligação entre Pedidos e Clientes, porque nenhum código de cliente "
        "é igual nas duas tabelas."
    )


@pytest.mark.parametrize("rate, missing", [(0.15, "600"), (0.3, "1.200"), (0.7, "2.800")])
def test_many_orders_without_payment_may_be_normal(shop, rate, missing):
    shop["pagamentos"] = shop["pagamentos"].drop(index=some(shop["pedidos"], rate))
    result = analyze(shop)
    assert (result.health["grade"], result.quality) == ("C", [])
    assert f"{missing} de 4.000 estão sem" in result.health["not_checked"][0]["message"]


def test_a_survey_that_some_did_not_answer(shop):
    """It is not money, and nobody has to answer it."""
    answers = np.resize(["sim", "talvez", "não"], 2600)
    shop["pesquisas"] = pd.DataFrame(
        {"id_pedido": shop["pedidos"].id_pedido[:2600], "recomenda": answers}
    )
    assert analyze(shop).health["grade"] == "B"


# --- no false alarm -----------------------------------------------------------------------------------


def with_order_columns(shop, **columns) -> dict[str, pd.DataFrame]:
    total = shop["pedidos"].id_pedido.map(shop["pagamentos"].set_index("id_pedido").valor)
    rng = np.random.default_rng(5)
    freight = np.round(rng.uniform(8, 30, len(total)), 2)
    made = {name: make(total, freight) for name, make in columns.items()}
    return {**shop, "pedidos": shop["pedidos"].assign(**made)}


def test_freight_is_not_a_wrong_total(shop):
    tables = with_order_columns(shop, valor_frete=lambda total, freight: freight)
    assert analyze(tables).health["grade"] == "A"


def test_a_total_with_its_freight_agrees(shop):
    tables = with_order_columns(
        shop,
        valor_frete=lambda total, freight: freight,
        valor_total=lambda total, freight: (total + freight).round(2),
    )
    assert analyze(tables).health["grade"] == "A"
    put(tables["pedidos"], [7, 90], "valor_total", 1.0)
    assert list(found(tables, "value_mismatch", "pedidos.valor_total").rows) == [7, 90]


def test_a_total_with_a_freight_that_no_column_shows(shop):
    tables = with_order_columns(
        shop, valor_total=lambda total, freight: (total * 1.05 + 1).round(2)
    )
    result = analyze(tables)
    assert (result.health["grade"], result.quality) == ("B", [])
    assert "pode haver frete ou desconto" in result.health["not_checked"][0]["message"]


def test_a_total_with_freight_and_discount_agrees(shop):
    tables = with_order_columns(
        shop,
        subtotal=lambda total, freight: total,
        frete=lambda total, freight: freight,
        desconto=lambda total, freight: (total * 0.05).round(2),
        total=lambda total, freight: (total + freight - (total * 0.05).round(2)).round(2),
    )
    health = analyze(tables).health
    assert health["grade"] == "A"
    assert "Pedidos: total igual à soma de Itens com frete e desconto em 4.000 linhas" in [
        p["message"] for p in health["passed"]
    ]


def test_a_discount_in_money_explains_the_total(desk):
    invoices = desk["invoices"]
    invoices["discount"] = np.where(np.arange(len(invoices)) % 2, 0, 7)
    invoices["total amount"] = (invoices["total amount"] - invoices.discount).round(2)
    assert analyze(desk).health["grade"] == "A"


def test_no_discount_is_not_an_empty_cell(shop):
    """An item without a discount still enters the sum of its order."""
    items = shop["itens"]
    items["desconto_pct"] = items.desconto_pct.where(items.desconto_pct > 0)
    result = analyze(shop)
    assert (result.health["grade"], result.quality) == ("A", [])


def test_other_amounts_are_not_compared(shop):
    """The limit of credit of the client and the cost have nothing to agree with."""
    rng = np.random.default_rng(5)
    tables = with_order_columns(
        shop,
        valor_credito=lambda total, _: np.round(rng.uniform(100, 9000, len(total)), 2),
        custo_total=lambda total, _: (total * 0.9).round(2),
    )
    assert analyze(tables).health["grade"] == "A"


def test_a_purchase_paid_in_parts_is_right(shop):
    paid = shop["pagamentos"]
    half = (paid.valor / 2).round(2)
    parts = [
        paid.assign(valor=half),
        paid.assign(valor=(paid.valor - half).round(2), id_pagamento="X" + paid.id_pagamento),
    ]
    shop["pagamentos"] = pd.concat(parts, ignore_index=True)
    assert analyze(shop).quality == []


def test_returns_are_shown_but_not_called_wrong(desk):
    invoices = desk["invoices"]
    rows = some(invoices, 0.03)
    put(invoices, rows, "qty", -invoices.qty.iloc[rows])
    invoices["total amount"] = (invoices.qty * invoices["unit price"]).round(2)
    issue = found(desk, "impossible_value", "invoices.qty")
    assert (list(issue.rows), issue.effect) == (list(rows), "look")
    assert analyze(desk).health["grade"] == "A"


def test_negative_numbers_that_make_sense(desk):
    rng = np.random.default_rng(5)
    tickets = desk["tickets"]
    tickets["delay_minutes"] = rng.normal(0, 10, len(tickets)).round(1)
    tickets["temperature"] = rng.normal(5, 10, len(tickets)).round(1)
    tickets["growth_pct"] = rng.normal(20, 90, len(tickets)).round(1)
    tickets["due_date"] = pd.Timestamp("2045-01-01")
    tickets.loc[:2500, "due_date"] = pd.Timestamp("2025-09-01")
    assert analyze(desk).quality == []


@pytest.mark.parametrize("seed", range(20))
def test_a_long_tail_is_normal(seed):
    rng = np.random.default_rng(seed)
    df = pd.DataFrame(
        {
            "cliente": [f"c{i}" for i in range(3000)],
            "faturamento": rng.lognormal(6, 1.5, 3000).round(2),
            "visitas": rng.poisson(2, 3000),
        }
    )
    assert analyze({"vendas": df}).quality == []


def test_client_repeats_in_orders_are_normal():
    rng = np.random.default_rng(5)
    orders = pd.DataFrame(
        {
            "id_pedido": [f"P{i}" for i in range(500)],
            "cpf": [f"CPF {i:04d}" for i in rng.integers(1, 2000, 500)],
            "valor": rng.uniform(10, 90, 500).round(2),
            "data_cancelamento": pd.Series(pd.NaT, index=range(500)).where(
                np.arange(500) % 7 > 0, pd.Timestamp("2026-02-01")
            ),
        }
    )
    result = analyze({"pedidos": orders})
    assert result.health["grade"] == "A"
    assert {q["effect"] for q in result.quality} <= {"look"}


# --- the format ---------------------------------------------------------------------------------------


def test_it_follows_the_contract_and_is_the_same_every_time():
    parts = SCHEMA["properties"]
    health_part = {**parts["health"], "$defs": SCHEMA["$defs"]}
    quality_part = {**parts["quality"], "$defs": SCHEMA["$defs"]}
    long = "uma coluna com um nome realmente muito comprido que alguem escreveu sem pensar"
    for tables in (support_desk.build(), clean_shop()):
        first = next(iter(tables))
        tables[first] = tables[first].rename(columns={tables[first].columns[2]: long})
        put(tables[first], some(tables[first], 0.05), long, np.nan if first == "tickets" else None)
        result, again = analyze(tables), analyze(tables)
        Draft202012Validator(health_part).validate({**result.health, "hidden": 0})
        Draft202012Validator(quality_part).validate(json.loads(json.dumps(result.quality)))
        assert (result.health, result.quality) == (again.health, again.quality)
        order = [("total", "gap", "look").index(q["effect"]) for q in result.quality]
        assert order == sorted(order)


def test_equal_answers_by_chance_are_not_a_repeated_row():
    rng = np.random.default_rng(3)
    survey = pd.DataFrame(
        {
            "idade": rng.integers(18, 60, 400),
            "recomendaria": rng.choice(["Sim", "Não"], 400),
            "loja": rng.choice(["Centro", "Norte", "Sul"], 400),
        }
    )
    assert survey.duplicated().sum() > 100
    assert analyze({"respostas": survey}).health["grade"] == "A"
    # The same lines pasted twice are still found, when the table can tell them apart.
    survey["valor"] = rng.uniform(1, 900, 400).round(2)
    pasted = analyze({"respostas": pd.concat([survey, survey[:40]], ignore_index=True)})
    assert [(q["code"], q["count"]) for q in pasted.quality] == [("duplicate", 40)]


def test_what_leaves_the_stock_may_be_below_zero():
    rng = np.random.default_rng(4)
    kind = rng.choice(["entrada", "saida"], 500, p=[0.3, 0.7])
    amount = rng.integers(1, 50, 500)
    stock = pd.DataFrame({"tipo": kind, "quantidade": np.where(kind == "saida", -amount, amount)})
    assert analyze({"movimentos": stock}).health["not_checked"] == []
    # Without the column that explains it, nobody can say that it is right.
    alone = analyze({"movimentos": stock[["quantidade"]].assign(dia=range(500))}).health
    assert [c["code"] for c in alone["not_checked"]] == ["impossible_value"]


def test_a_total_names_only_what_it_has():
    rng = np.random.default_rng(5)
    units, price = rng.integers(1, 9, 300), rng.uniform(5, 90, 300).round(2)
    freight = rng.uniform(1, 30, 300).round(2)
    table = pd.DataFrame({"quantidade": units, "preco": price, "frete": freight})
    table["total"] = (units * price + freight).round(2)
    passed = [c["message"] for c in analyze({"vendas": table}).health["passed"]]
    assert "Vendas: total igual a quantidade vezes preço com frete em 300 linhas" in passed
