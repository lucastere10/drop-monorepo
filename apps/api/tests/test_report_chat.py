import json
from datetime import date, timedelta

import pandas as pd
import pytest
from django.utils import timezone
from rest_framework.test import APIClient

from accounts.models import ActionCost
from core.models import ProtectedUpload, RateLimitEvent, Report, ReportMessage
from core.services.cleanup import cleanup_expired_uploads
from core.services.report import periods
from core.services.report.chat import Agent
from core.services.report.compose import compose
from core.services.report.facts import fill
from core.services.report.numbers import Known, unknown
from core.services.report.query import QueryRefused, Warehouse
from core.services.report.requested import ChartRefused, build
from core.services.report.tables import describe_tables, only
from tests.masked import masked_vaga_lume
from tests.test_contracts import check as follows_contract
from tests.test_report import ai, finding, make, sign_in, storage, vaga_lume  # noqa: F401
from workers.models import Job
from workers.services.runner import run_job

ORDERS = pd.DataFrame(
    {
        "id": ["P1", "P2", "P3", "P4"],
        "cliente": ["C1", "C1", "C2", "C3"],
        "data": pd.to_datetime(["2026-01-05", "2026-02-10", "2026-02-20", "2025-12-01"]),
        "valor": [10.0, 30.5, 20.0, None],
    }
)
CLIENTS = pd.DataFrame({"cliente": ["C1", "C2", "C3"], "regiao": ["Sul", "Norte", "Sul"]})
TABLES = {"pedidos": ORDERS, "clientes": CLIENTS}


class Script:
    """An AI that follows a script: a dict is a tool call, a text is the answer."""

    def __init__(self, *turns):
        self.turns = list(turns)
        self.requests = []

    def complete(self, request):
        self.requests.append({**request, "messages": list(request["messages"])})
        turn = self.turns.pop(0)
        out = {"content": "", "provider": "fake", "model": "fake"}
        if isinstance(turn, str):
            return {**out, "content": turn}
        calls = turn if isinstance(turn, list) else [turn]
        out["tool_calls"] = [
            {"id": f"c{i}", "name": c["tool"], "arguments": {"reason": "Somando", **c["args"]}}
            for i, c in enumerate(calls)
        ]
        return out

    def told(self, turn=-1):
        """What the last tool answered, or the last message."""
        return self.requests[turn]["messages"][-1]["content"]


def query(sql):
    return {"tool": "query_data", "args": {"sql": sql}}


def edit(*changes):
    return {"tool": "edit_report", "args": {"changes": list(changes)}}


def agent(llm, **changes):
    content = compose(None, [finding()], [], []).content
    options = {"content": content, "candidates": {}, "tables": TABLES, "manifest": None, **changes}
    return Agent(llm, **options)


# --- the query --------------------------------------------------------------------------------------


@pytest.fixture
def warehouse():
    house = Warehouse(TABLES)
    yield house
    house.close()


def test_runs_a_query_and_gives_plain_values(warehouse):
    result = warehouse.run('SELECT "data", "valor", "valor" / 3 AS t FROM pedidos ORDER BY "id"')
    assert result.columns == ["data", "valor", "t"]
    assert result.rows[0] == ["2026-01-05", 10.0, 3.333333]
    assert result.rows[3] == ["2025-12-01", None, None]


@pytest.mark.parametrize(
    "sql",
    [
        "DROP TABLE pedidos",
        "DELETE FROM pedidos",
        "SELECT 1; SELECT 2",
        "INSERT INTO pedidos SELECT * FROM pedidos",
        "COPY pedidos TO 'out.csv'",
        "SELECT * FROM read_csv('manage.py')",
        "SELECT * FROM read_text('manage.py')",
        "SELECT * FROM 'manage.py'",
        "SELECT * FROM glob('*')",
        "ATTACH 'x.db'",
        "INSTALL httpfs",
        "SET memory_limit = '8GB'",
        "SELECT getenv('OPENAI_API_KEY')",
        "SELECT * FROM TABLES",
        "nonsense",
        "",
    ],
)
def test_refuses_anything_but_reading_the_tables(warehouse, sql):
    with pytest.raises(QueryRefused):
        warehouse.run(sql)
    assert len(warehouse.run("SELECT * FROM pedidos").rows) == 4


def test_stops_a_query_that_never_ends(warehouse, monkeypatch):
    monkeypatch.setattr("core.services.report.query.SECONDS", 0.3)
    with pytest.raises(QueryRefused, match="segundos"):
        warehouse.run("SELECT count(*) FROM range(100000000) a, range(100000) b")


def test_a_large_result_is_cut(warehouse):
    result = warehouse.run("SELECT * FROM range(2000)")
    assert len(result.rows) == 500 and result.cut


# --- only a part of the tables ----------------------------------------------------------------------


def test_a_part_reaches_the_tables_that_point_to_it():
    part = only(TABLES, None, "clientes", "regiao", value="sul")
    assert part["clientes"]["cliente"].tolist() == ["C1", "C3"]
    assert part["pedidos"]["id"].tolist() == ["P1", "P2", "P4"]
    year = only(TABLES, None, "pedidos", "data", since=pd.Timestamp("2026-01-01").date())
    assert year["pedidos"]["id"].tolist() == ["P1", "P2", "P3"]
    assert len(year["clientes"]) == 3


def test_describes_the_tables_without_their_rows():
    about = describe_tables(TABLES)
    assert about["links"] == ["pedidos.cliente = clientes.cliente"]
    columns = {c["name"]: c for t in about["tables"] for c in t["columns"]}
    assert columns["regiao"]["values"] == ["Norte", "Sul"]
    assert columns["data"] == {
        "name": "data", "type": "data", "from": "2025-12-01", "to": "2026-02-20"
    }
    assert columns["valor"] == {"name": "valor", "type": "número", "empty": 1}


def test_says_how_revenue_is_worked_out():
    lines = pd.DataFrame(
        {"id_pedido": ["P1", "P1", "P2"], "quantidade": [1, 2, 3], "preco": [10.5, 20.25, 5.0],
         "desconto_pct": [0, 10, 5]}
    )
    orders = ORDERS.rename(columns={"id": "id_pedido"})
    (measure,) = describe_tables({"itens": lines, "pedidos": orders})["measures"]
    assert measure == {
        "name": "Receita",
        "each_row": '"itens"."quantidade" * "itens"."preco" * '
        '(1 - coalesce("itens"."desconto_pct", 0) / 100.0)',
        "date": '"pedidos"."data"',
    }


# --- the numbers of an answer -----------------------------------------------------------------------


@pytest.mark.parametrize(
    ("answer", "wrong"),
    [
        ("A receita foi de R$ 480.509,02.", []),
        ("A receita foi de R$ 480.509.", []),
        ("A receita foi de 480,5 mil reais, ou R$ 0,48 milhão.", []),
        ("A receita foi de 481 mil.", []),
        ("A receita foi de 490 mil.", ["490"]),
        ("São 56,3% dos itens.", []),
        ("São 56% dos itens.", []),
        ("São 58% dos itens.", ["58"]),
        ("A nota é 4,54 em 3.680 pedidos.", []),
        ("A nota é 4,5.", []),
        ("A nota é 4,6.", ["4,6"]),
        ("Desde 01/06/2026, caiu.", []),
        ("Desde 05/07/2024, caiu.", ["05/07/2024"]),
        ("Em 2026 foi melhor do que em 2023.", ["2023"]),
        ("1. Sul\n2. Norte", []),
        ("Pessoa 0099 fez o pedido P00031.", []),
        ("O dobro: 9,08.", ["9,08"]),
    ],
)
def test_finds_the_numbers_that_nothing_explains(answer, wrong):
    known = Known()
    known.add(480509.02, 0.563, 4.54, 3680, "2026-06-01")
    assert unknown(answer, known) == wrong


# --- periods that are not complete ------------------------------------------------------------------

HALF_YEAR = periods.Coverage(date(2025, 7, 1), date(2026, 12, 31))


@pytest.mark.parametrize(
    ("first", "last", "labels"),
    [
        ("2025-07-01", "2026-12-31", ["2025"]),
        ("2025-01-04", "2026-12-30", []),
        (
            "2025-03-03",
            "2026-09-10",
            [
                "2025",
                "2026",
                "primeiro semestre de 2025",
                "segundo semestre de 2026",
                "primeiro trimestre de 2025",
                "terceiro trimestre de 2026",
                "setembro de 2026",
            ],
        ),
    ],
)
def test_finds_the_periods_that_are_not_complete(first, last, labels):
    covered = periods.Coverage(date.fromisoformat(first), date.fromisoformat(last))
    assert [p.label for p in covered.incomplete()] == labels


YEARS = [[2025, 100.0], [2026, 300.0]]
TOTAL = [[200.0]]


@pytest.mark.parametrize(
    ("answer", "rows", "labels"),
    [
        ("Em 2026 foram R$ 200 a mais que em 2025.", TOTAL, ["2025"]),
        ("2026 vendeu mais, com R$ 300.", YEARS, ["2025"]),
        ("A receita de 2025 foi R$ 100.", TOTAL, []),
        ("Em 2026 foram R$ 200 a mais, mas os dados de 2025 só começam em 01/07/2025.", TOTAL, []),
        ("Nos mesmos meses, 2026 vendeu R$ 50 a mais que 2025.", TOTAL, []),
        ("Março de 2026 vendeu mais que fevereiro de 2026.", TOTAL, []),
        ("De 01/07/2025 a 31/12/2026 foram 2.025 pedidos.", TOTAL, []),
        ("O segundo semestre de 2026 superou o segundo semestre de 2025.", TOTAL, []),
        ("O Sul vendeu mais.", YEARS, []),
    ],
)
def test_finds_a_comparison_that_is_not_fair(answer, rows, labels):
    found = periods.unfair(answer, [({"pedidos.data": HALF_YEAR}, rows)])
    assert [period.label for period, _ in found] == labels


def test_a_month_that_has_just_begun_is_not_a_fall():
    covered = {"pedidos.data": periods.Coverage(date(2026, 1, 1), date(2026, 6, 8))}
    rows = [[f"2026-{month:02d}-01", 10] for month in range(1, 7)]
    found = periods.unfair("As vendas caíram em junho, depois de maio.", [(covered, rows)])
    assert [p.label for p, _ in found] == ["junho de 2026"]
    assert periods.notice(found) == (
        "Os dados de junho de 2026 só vão até 08/06/2026, então a comparação não é entre períodos "
        "iguais."
    )
    # The best of six months does not depend on the one that is not complete.
    assert periods.unfair("O melhor mês foi março.", [(covered, rows)]) == []


BY_YEAR = query("SELECT year(data) AS ano, sum(valor) FROM pedidos GROUP BY 1 ORDER BY 1")


def test_the_ai_learns_which_periods_are_not_complete():
    fair = "Em 2026 foram R$ 60,50. Os dados de 2025 só começam em 01/12/2025."
    llm = Script(BY_YEAR, fair)
    assert agent(llm).answer("2026 foi melhor que 2025?", []).text == fair
    assert json.loads(llm.told())["datas"] == {
        "pedidos.data": {
            "de": "2025-12-01",
            "ate": "2026-02-20",
            # The rows are years, so the halves and the quarters do not matter.
            "incompletos": ["2025", "2026"],
        }
    }


def test_does_the_same_sum_with_the_days_that_all_years_have():
    days = pd.to_datetime(["2025-07-01", "2025-12-31", "2026-02-01", "2026-08-10", "2026-12-31"])
    sales = pd.DataFrame({"data": days, "valor": [10.0, 20.0, 500.0, 5.0, 7.0]})
    sql = "SELECT year(data) AS ano, sum(valor) FROM vendas GROUP BY 1 ORDER BY 1"
    llm = Script(query(sql), "Em 2026 foram R$ 512,00, mas os dados de 2025 só começam em julho.")
    answer = agent(llm, tables={"vendas": sales}).answer("2026 foi melhor que 2025?", [])
    told = json.loads(llm.told())
    assert told["linhas"] == [[2025, 30.0], [2026, 512.0]]
    assert told["mesmos_dias"] == {
        "quais": "de 1º de julho a 31 de dezembro de cada ano",
        "linhas": [[2025, 30.0], [2026, 12.0]],
        "quem_tem_o_maior_valor": {
            "no_total": {"sum(valor)": "2026"},
            "nos_mesmos_dias": {"sum(valor)": "2025"},
        },
    }
    # Who opens the workings sees both.
    assert [q["reason"] for q in answer.queries] == [
        "Somando",
        "A mesma conta, só de 1º de julho a 31 de dezembro de cada ano",
    ]
    # And the second one, run as it is shown, gives what is shown.
    shown = answer.queries[1]
    assert shown["sql"].startswith('WITH "vendas" AS (\n  SELECT * FROM "vendas"\n  WHERE strftime(')
    house = Warehouse({"vendas": sales})
    assert house.run(shown["sql"]).rows == shown["rows"] == [[2025, 30.0], [2026, 12.0]]
    house.close()
    # In one row, and when the query already has the same months.
    both = "SELECT sum(valor) FILTER (year(data) = 2026) - sum(valor) FILTER (year(data) = 2025) FROM vendas"
    llm = Script(query(both), query(sql.replace("GROUP", "WHERE month(data) >= 7 GROUP")), "Certo.")
    agent(llm, tables={"vendas": sales}).answer("?", [])
    assert json.loads(llm.told(1))["mesmos_dias"]["linhas"] == [[-18.0]]
    assert set(json.loads(llm.told(2))) == {"colunas", "linhas"}


@pytest.mark.parametrize(
    ("sql", "rows"),
    [
        ("WITH v AS (SELECT * FROM vendas) SELECT sum(valor) FROM v", [[42.0]]),
        ("with v as (select * from Vendas) select sum(valor) from v", [[42.0]]),
        ("SELECT (SELECT sum(valor) FROM vendas) AS total", [[42.0]]),
        ("SELECT sum(a.valor) FROM vendas a JOIN vendas b USING (data)", [[42.0]]),
    ],
)
def test_the_filter_reaches_every_part_of_the_query(sql, rows):
    days = pd.to_datetime(["2025-07-01", "2025-12-31", "2026-02-01", "2026-08-10", "2026-12-31"])
    house = Warehouse({"vendas": pd.DataFrame({"data": days, "valor": [10.0, 20.0, 500.0, 5.0, 7.0]})})
    same = {"vendas.data": periods.SameDays("year", (7, 1), (12, 31))}
    assert house.run(periods.only_same_days(sql, same)).rows == rows
    first = {"vendas.data": periods.SameDays("month", (1, 1), (1, 10))}
    assert house.run(periods.only_same_days("SELECT count(*) FROM vendas", first)).rows == [[3]]
    house.close()


@pytest.mark.parametrize(
    ("period", "kind", "names"),
    [
        ("year(data) AS ano", "bar", ["2025", "2026"]),
        ("date_trunc('year', data)", "bar", ["2025", "2026"]),
        ("date_trunc('year', data)", "line", ["2025", "2026"]),
        ("date_trunc('month', data)", "bar", ["dezembro de 2025", "janeiro de 2026", "fevereiro de 2026"]),
        ("date_trunc('month', data)", "line", ["dezembro de 2025", "janeiro de 2026", "fevereiro de 2026"]),
    ],
)
def test_a_year_or_a_month_in_a_chart_reads_as_people_say_it(warehouse, period, kind, names):
    sql = f"SELECT {period}, count(*) FROM pedidos GROUP BY 1 ORDER BY 1"
    made = chart(warehouse, sql, kind, ("Ano", "integer"), ("Pedidos", "integer"))
    follows_contract("finding", made)
    assert [f["value"] for f in made["facts"] if f["id"].startswith("x_")] == names
    if kind == "bar":
        assert [d["x"] for d in made["chart"]["data"]] == names


def test_nothing_to_warn_about_when_the_query_compares_the_same_days():
    days = pd.to_datetime(["2025-07-01", "2025-12-31", "2026-02-01", "2026-08-10", "2026-12-31"])
    sales = pd.DataFrame({"data": days, "valor": [10.0, 20.0, 500.0, 5.0, 7.0]})
    halves = (
        "SELECT CASE WHEN data < DATE '2026-01-01' THEN '2º semestre de 2025' ELSE "
        "'2º semestre de 2026' END AS periodo, sum(valor) FROM vendas WHERE month(data) > 6 GROUP BY 1"
    )
    text = "Foram R$ 30,00 em 2025 e R$ 12,00 em 2026."
    with_ends = halves.replace("sum(valor)", "sum(valor), min(data), max(data)")
    for sql in (halves, with_ends, halves.replace("2º semestre de ", "")):
        llm = Script(query(sql), text)
        assert agent(llm, tables={"vendas": sales}).answer("Compare os semestres", []).text == text
        assert set(json.loads(llm.told())) == {"colunas", "linhas"}, sql
    # From one year to the other, all in one sum.
    whole = "SELECT sum(valor) FROM vendas WHERE data BETWEEN '2025-07-01' AND '2026-12-31'"
    llm = Script(query(whole), "Foram R$ 542,00.")
    answer = agent(llm, tables={"vendas": sales}).answer("E no total?", [])
    assert "mesmos_dias" not in json.loads(llm.told()) and len(answer.queries) == 1


@pytest.mark.parametrize(
    "sql",
    [
        "SELECT count(*) FROM pedidos WHERE data >= '2026-01-01'",
        "SELECT data, id FROM pedidos LIMIT 1",
        "SELECT data::text, valor FROM pedidos",
        "SELECT month(data) AS mes, count(*) FROM pedidos GROUP BY 1",
        "SELECT year(data) AS ano, month(data) AS mes, count(*) FROM pedidos GROUP BY 1, 2",
        "SELECT date_trunc('week', data), count(*) FROM pedidos GROUP BY 1",
        "SELECT date_trunc('quarter', data), count(*) FROM pedidos GROUP BY 1",
        "SELECT min(data), max(data) FROM pedidos",
        "SELECT data FROM pedidos WHERE false",
        "SELECT count(*) FROM pedidos p JOIN clientes c USING (cliente) WHERE year(p.data) = 2026",
    ],
)
def test_any_query_with_a_date_gets_an_answer(sql):
    llm = Script(query(sql), "Certo.")
    agent(llm).answer("?", [])
    assert "linhas" in json.loads(llm.told())


@pytest.mark.parametrize(
    ("first", "last", "kind", "label"),
    [
        ("2025-07-01", "2026-12-31", "year", "de 1º de julho a 31 de dezembro de cada ano"),
        ("2025-01-01", "2026-06-08", "year", "de 1º de janeiro a 8 de junho de cada ano"),
        ("2026-01-01", "2026-06-20", "month", "do dia 1 ao dia 20 de cada mês"),
        ("2026-01-01", "2026-06-02", "month", None),  # Two days say little.
        ("2025-11-01", "2026-03-31", "year", None),  # No day in common.
        ("2025-07-01", "2025-12-31", "year", None),  # Only one year.
        ("2025-01-01", "2026-12-31", "year", None),  # Nothing is missing.
    ],
)
def test_the_days_that_all_periods_have(first, last, kind, label):
    covered = periods.Coverage(date.fromisoformat(first), date.fromisoformat(last))
    same = periods.same_days(covered, kind)
    assert (same.label if same else None) == label


def test_a_comparison_without_the_warning_goes_back_and_then_gets_it_from_code():
    llm = Script(BY_YEAR, *["Em 2026 foram R$ 60,50, mais que em 2025."] * 3)
    answer = agent(llm).answer("2026 foi melhor que 2025?", [])
    assert "sem avisar" in llm.told()
    assert answer.text.endswith(
        "Os dados de 2025 só começam em 01/12/2025; os dados de 2026 só vão até "
        "20/02/2026, então a comparação não é entre períodos iguais."
    )
    assert answer.unchecked == []


def test_a_chart_by_year_says_that_one_is_not_complete():
    def made(sql, x):
        call = {"tool": "make_chart", "args": {"sql": sql, "type": "bar", "x_label": x, "x_format":
                "text", "y_label": "Pedidos", "y_format": "integer"}}
        it = agent(Script(call, "Certo."))
        it.answer("?", [])
        finding = list(it.aliases.by_alias.values())[-1]
        follows_contract("finding", finding)
        return finding["caveats"]

    assert made("SELECT year(data)::text, count(*) FROM pedidos GROUP BY 1", "Ano") == [
        "incomplete_period"
    ]
    assert made("SELECT regiao, count(*) FROM clientes GROUP BY 1", "Região") == []


# --- charts on request ------------------------------------------------------------------------------


def chart(warehouse, sql, kind, x=("Região", "text"), y=("Receita", "currency"), highlight=()):
    result = warehouse.run(sql)
    return build(result, kind, x, y, ("Receita", "currency"), list(highlight), sql)


JOIN = "FROM pedidos p JOIN clientes c USING (cliente)"


def test_makes_the_four_kinds_of_chart(warehouse):
    bar = chart(warehouse, f"SELECT regiao, sum(valor) {JOIN} GROUP BY 1 ORDER BY 2 DESC", "bar",
                highlight=["sul"])
    assert bar["chart"]["data"] == [
        {"x": "Sul", "y": 40.5, "highlight": True}, {"x": "Norte", "y": 20.0}
    ]
    assert [fact["value"] for fact in bar["facts"]] == ["Sul", 40.5, "Norte", 20]
    line = chart(warehouse, "SELECT date_trunc('month', data), count(*) FROM pedidos GROUP BY 1 "
                 "ORDER BY 1", "line", ("Mês", "date"), ("Pedidos", "integer"))
    assert [d["x"] for d in line["chart"]["data"]] == ["2025-12-01", "2026-01-01", "2026-02-01"]
    heat = chart(warehouse, f"SELECT regiao, year(data)::text, sum(valor) {JOIN} "
                 "WHERE valor > 0 GROUP BY 1, 2", "heatmap", y=("Ano", "text"))
    dots = chart(warehouse, "SELECT valor, valor * 2 FROM pedidos", "scatter", ("Valor", "currency"))
    for made in (bar, line, heat, dots):
        follows_contract("finding", made)


@pytest.mark.parametrize(
    ("sql", "kind"),
    [
        ("SELECT regiao FROM clientes", "bar"),
        ("SELECT regiao, regiao FROM clientes", "bar"),
        ("SELECT regiao, 1 FROM clientes", "line"),
        ("SELECT regiao, 1 FROM clientes", "scatter"),
        ("SELECT regiao, 1 FROM clientes", "heatmap"),
        ("SELECT regiao, 1 FROM clientes WHERE false", "bar"),
        ("SELECT range::text, 1 FROM range(31)", "bar"),
        ("SELECT regiao, 1 FROM clientes", "pie"),
    ],
)
def test_refuses_a_chart_that_would_not_read(warehouse, sql, kind):
    with pytest.raises(ChartRefused):
        chart(warehouse, sql, kind)


# --- the agent --------------------------------------------------------------------------------------


def test_answers_with_what_the_query_returned():
    llm = Script(query(f"SELECT sum(valor) AS total {JOIN} WHERE regiao = 'Sul'"), "R$ 40,50 no Sul.")
    answer = agent(llm).answer("Quanto o Sul vendeu?", [])
    assert answer.text == "R$ 40,50 no Sul."
    assert answer.content is None and answer.unchecked == []
    assert answer.queries[0]["rows"] == [[40.5]] and answer.steps == ["Somando"]
    assert json.loads(llm.told()) == {"colunas": ["total"], "linhas": [[40.5]]}


def test_a_number_from_nowhere_goes_back_to_the_ai():
    llm = Script("Foram R$ 99,00.", query("SELECT sum(valor) FROM pedidos"), "Foram R$ 60,50.")
    answer = agent(llm).answer("Quanto vendeu?", [])
    assert answer.text == "Foram R$ 60,50."
    assert "99,00" in llm.requests[1]["messages"][-1]["content"]


def test_says_which_number_could_not_be_checked():
    answer = agent(Script(*["Foram R$ 99,00."] * 3)).answer("Quanto vendeu?", [])
    assert answer.unchecked == ["99,00"]


def test_a_wrong_query_goes_back_with_the_reason():
    llm = Script(query("SELECT nada FROM pedidos"), query("DROP TABLE pedidos"), "Não sei.")
    agent(llm).answer("?", [])
    assert "nada" in llm.told(1)
    assert "SELECT" in llm.told(2)


@pytest.mark.parametrize(
    "call",
    [
        {"tool": "unknown", "args": {}},
        {"tool": "query_data", "args": {}},
        {"tool": "edit_report", "args": {"changes": "x"}},
        {"tool": "make_chart", "args": {"sql": "SELECT 1"}},
        {"tool": "find_in_part", "args": {"table": "x", "column": "y"}},
        {"tool": "find_in_part", "args": {"table": "pedidos", "column": "data", "value": "Sul"}},
        {"tool": "find_in_part", "args": {"table": "pedidos", "column": "data", "since": "ontem"}},
        {"tool": "find_in_part", "args": {"table": "clientes", "column": "regiao", "value": "Lua"}},
    ],
)
def test_a_tool_used_wrong_does_not_end_the_conversation(call):
    llm = Script(call, "Certo.")
    assert agent(llm).answer("?", []).text == "Certo."
    assert "erro" in json.loads(llm.told())


def test_stops_calling_tools_at_some_point():
    llm = Script(*[query("SELECT 1")] * 9, "Chega.")
    assert agent(llm).answer("?", []).text == "Chega."
    assert "tools" not in llm.requests[-1]


def test_changes_the_report_with_checked_texts():
    llm = Script(
        {
            "tool": "make_chart",
            "args": {
                "sql": f"SELECT regiao, sum(valor) {JOIN} GROUP BY 1 ORDER BY 2 DESC",
                "type": "bar",
                "x_label": "Região",
                "x_format": "text",
                "y_label": "Receita",
                "y_format": "currency",
            },
        },
        edit({"action": "add_block", "finding": "F2", "title": "O Sul lidera", "text": "São 40."}),
        edit(
            {
                "action": "add_block",
                "finding": "F2",
                "title": "O {{F2.x_1}} lidera",
                "text": "Traz {{F2.y_1}}.",
                "position": 1,
            },
            {"action": "set_headline", "text": "O Sul traz mais receita"},
            {"action": "set_next_steps", "steps": ["Olhar o Norte."]},
        ),
        "Pus o gráfico no começo.",
    )
    answer = agent(llm).answer("Põe um gráfico por região", [])
    assert "Número digitado: 40" in llm.told(2) and "Nada mudou" in llm.told(2)
    follows_contract("report", answer.content)
    block = answer.content["blocks"][0]
    assert (block["id"], fill(block["text"], answer.content["findings"])) == ("b2", "Traz R$ 40,50.")
    assert [b["id"] for b in answer.content["blocks"]] == ["b2", "b1"]


def test_moves_changes_and_removes_blocks():
    two = compose(None, [finding(), finding(id="relation:a>b", kind="relation")], [], []).content
    llm = Script(
        edit({"action": "move_block", "block": "b2", "position": 1}),
        edit({"action": "change_block", "block": "b1", "title": "Novo título"}),
        edit({"action": "remove_block", "block": "b9"}),
        edit({"action": "remove_block", "block": "b2"}),
        "Pronto.",
    )
    answer = agent(llm, content=two).answer("Mude", [])
    assert "não existe" in llm.told(3)
    assert [(b["id"], b["title"]) for b in answer.content["blocks"]] == [("b1", "Novo título")]
    assert len(answer.content["findings"]) == 1
    assert len(two["blocks"]) == 2


def test_a_block_changes_subject_only_with_its_chart():
    other = finding(id="threshold:a>b")
    new = {"title": "Outro", "text": "É {{F2.after}}."}
    llm = Script(
        edit({"action": "change_block", "block": "b1", **new}),
        edit({"action": "change_block", "block": "b1", "finding": "F2"}),
        edit({"action": "change_block", "block": "b1", "finding": "F2", **new}),
        "Troquei.",
    )
    answer = agent(llm, candidates={"findings": [other]}).answer("Troque", [])
    assert "O texto cita F2, mas o gráfico" in llm.told(1)
    assert "também o título e o texto" in llm.told(2)
    assert answer.content["blocks"][0]["finding_id"] == other["id"]
    assert [f["id"] for f in answer.content["findings"]] == [other["id"]]


def test_looks_for_findings_in_a_part_of_the_data():
    data = masked_vaga_lume()
    manifest = {"version": 1, "tables": [entry for entry, _ in data]}
    import io

    tables = {}
    for entry, text in data:
        dates = [c["name"] for c in entry["columns"] if c["type"] == "date"]
        tables[entry["id"]] = pd.read_csv(io.StringIO(text), parse_dates=dates)
    part = {"table": "clientes", "column": "regiao", "value": "Sul"}
    llm = Script({"tool": "find_in_part", "args": part}, "Pronto.")
    it = agent(llm, tables=tables, manifest=manifest)
    it.answer("Foque no Sul", [])
    told = json.loads(llm.told())
    assert told["achados"] and all(a["somente"] == "Região: Sul" for a in told["achados"])
    for made in list(it.aliases.by_alias.values())[1:]:
        follows_contract("finding", made)


# --- through the API --------------------------------------------------------------------------------


@pytest.fixture
def talk(vaga_lume, monkeypatch):  # noqa: F811
    client, report = vaga_lume
    ActionCost.objects.get_or_create(action="ai.chat_message", defaults={"cost": 3})

    def ask(question, *turns):
        llm = Script(*turns)
        monkeypatch.setattr("workers.services.llm_factory.get_llm_client", lambda: llm)
        resp = client.post(f"/api/reports/{report.id}/chat/", {"message": question}, format="json")
        if resp.status_code == 202:
            run_job(resp.json()["job_id"])
        return resp, llm

    return client, report, ask


def test_a_conversation_is_kept_and_read_again(talk):
    client, report, ask = talk
    user = report.user
    before = user.credit_account.balance
    ask("Quantos pedidos?", query("SELECT count(*) FROM pedidos"), "São 4.000 pedidos.")
    _, llm = ask("E no Sul?", "Não consultei.")
    said = [m["content"] for m in llm.requests[0]["messages"][2:]]
    assert said == ["Quantos pedidos?", "São 4.000 pedidos.", "E no Sul?"]
    messages = client.get(f"/api/reports/{report.id}/messages/").json()
    assert [m["role"] for m in messages] == ["user", "assistant", "user", "assistant"]
    assert messages[1]["queries"][0]["rows"] == [[4000]]
    user.credit_account.refresh_from_db()
    assert user.credit_account.balance == before - 6


def test_a_change_can_be_undone(talk):
    client, report, ask = talk
    ask("Tire o primeiro", edit({"action": "remove_block", "block": "b1"}), "Tirei.")
    url = f"/api/reports/{report.id}/"
    body = client.get(url).json()
    assert [b["id"] for b in body["content"]["blocks"]] == ["b2", "b3"] and body["can_undo"]
    body = client.post(f"{url}undo/").json()
    assert [b["id"] for b in body["content"]["blocks"]] == ["b1", "b2", "b3"]
    assert client.get(f"{url}messages/").json()[-1]["undone"] is True
    _, llm = ask("E agora?", "Certo.")
    assert "A pessoa desfez esta mudança" in llm.requests[0]["messages"][3]["content"]


def test_a_failure_gives_the_credits_back(talk):
    _, report, ask = talk
    before = report.user.credit_account.balance
    resp, _ = ask("Oi")
    job = Job.objects.get(pk=resp.json()["job_id"])
    assert job.status == Job.Status.FAILED and job.credits_refunded
    report.user.credit_account.refresh_from_db()
    assert report.user.credit_account.balance == before
    assert not ReportMessage.objects.filter(role="assistant").exists()


@pytest.mark.parametrize(
    ("question", "code"),
    [
        ("", "invalid_question"),
        ("x" * 1001, "invalid_question"),
        ("Quem é o CPF 529.982.247-25?", "personal_data_found"),
        ("Compras de ana@example.com", "personal_data_found"),
    ],
)
def test_refuses_a_question_it_should_not_send(talk, question, code):
    _, _, ask = talk
    resp, _ = ask(question, "nunca")
    assert resp.status_code == 400 and resp.json()["code"] == code
    assert not ReportMessage.objects.exists()


def test_one_question_at_a_time_and_only_while_there_is_data(talk):
    client, report, _ = talk
    url = f"/api/reports/{report.id}/chat/"
    assert client.post(url, {"message": "Oi"}, format="json").status_code == 202
    assert client.post(url, {"message": "Oi"}, format="json").status_code == 409
    Job.objects.all().delete()
    ProtectedUpload.objects.all().delete()
    resp = client.post(url, {"message": "Oi"}, format="json")
    assert resp.status_code == 410 and resp.json()["code"] == "data_expired"


# --- without an account ------------------------------------------------------------------------------


@pytest.fixture
def visit(db, ai, monkeypatch):  # noqa: F811
    """A report made without an account, and a way to ask about it."""
    report = make(APIClient())

    def ask(question="Quantos clientes?", ip="203.0.113.7", answer="Não sei.", of=report):
        turns = [answer] if answer else []
        monkeypatch.setattr("workers.services.llm_factory.get_llm_client", lambda: Script(*turns))
        resp = APIClient().post(
            f"/api/reports/{of.id}/chat/",
            {"message": question},
            format="json",
            HTTP_X_FORWARDED_FOR=f"{ip}, 10.0.0.1",
        )
        if resp.status_code == 202:
            run_job(resp.json()["job_id"])
        return resp

    return report, ask


def left(report):
    return APIClient().get(f"/api/reports/{report.id}/").json()["questions_left"]


def test_a_visitor_asks_a_few_questions_and_then_signs_in(visit, settings):
    settings.ANONYMOUS_QUESTIONS_PER_REPORT = 2
    report, ask = visit
    assert left(report) == 2
    assert ask().json()["questions_left"] == 1
    assert ask(answer=None).status_code == 202  # It failed, so it does not count.
    assert left(report) == 1
    ask()
    resp = ask()
    assert resp.status_code == 429 and resp.json()["code"] == "no_questions_left"
    messages = APIClient().get(f"/api/reports/{report.id}/messages/").json()
    assert [m["role"] for m in messages].count("assistant") == 2

    client, _ = sign_in("nova@example.com")
    ActionCost.objects.get_or_create(action="ai.chat_message", defaults={"cost": 3})
    body = client.post(f"/api/reports/{report.id}/claim/").json()
    assert body["questions_left"] is None
    resp = client.post(f"/api/reports/{report.id}/chat/", {"message": "Oi"}, format="json")
    assert resp.status_code == 202
    # And now it is private.
    assert ask().status_code == 404
    assert APIClient().get(f"/api/reports/{report.id}/messages/").status_code == 404


def test_each_visitor_has_a_limit_per_hour(visit, settings):
    settings.RATE_LIMIT_ANON_CHAT_PER_HOUR = 1
    _, ask = visit
    assert ask(ip="2001:db8:1:2::a").status_code == 202
    same_home = ask(ip="2001:db8:1:2::b")
    assert same_home.status_code == 429 and same_home.json()["code"] == "rate_limited"
    assert ask(ip="203.0.113.8").status_code == 202
    assert ask(ip="::ffff:203.0.113.8").status_code == 429
    assert ask(ip="::ffff:203.0.113.9").status_code == 202
    assert ask(ip="not an address").status_code == 202


def test_a_refused_question_does_not_count(visit, settings):
    settings.RATE_LIMIT_ANON_CHAT_PER_HOUR = 1
    report, ask = visit
    before = left(report)
    assert ask("CPF 529.982.247-25").status_code == 400
    assert left(report) == before
    assert ask().status_code == 202


def test_all_visitors_together_have_a_limit_per_day(visit, settings, monkeypatch):
    report, ask = visit
    used = Job.objects.filter(user=None).count()
    settings.ANONYMOUS_AI_JOBS_PER_DAY = used + 1
    assert left(report) == 1
    assert ask().status_code == 202
    assert left(report) == 0
    assert ask(ip="203.0.113.9").json()["code"] == "no_questions_left"

    # The next report still comes out, without the AI.
    def no_ai():
        raise AssertionError("the AI was called")

    monkeypatch.setattr("workers.services.llm_factory.get_llm_client", no_ai)
    other = make(APIClient(), masked_vaga_lume())
    assert other.content["blocks"] and not other.written_by_ai
    resp = APIClient().post(f"/api/reports/{other.id}/rewrite/")
    assert resp.status_code == 429

    # Who has an account is not affected.
    client, _ = sign_in("dona2@example.com")
    monkeypatch.setattr("workers.services.llm_factory.get_llm_client", lambda: Script())
    assert make(client).content


def test_nothing_of_a_question_stays_after_the_report(visit, settings):
    settings.ANONYMOUS_QUESTIONS_PER_REPORT = 5
    report, ask = visit
    ask("Um segredo")
    jobs = Job.objects.filter(job_type="ai_report_chat")
    assert jobs.get().payload["question"] == "Um segredo"
    APIClient().delete(f"/api/reports/{report.id}/")
    assert jobs.get().payload == {} and not ReportMessage.objects.exists()

    other = make(APIClient())
    ask("Outro segredo", of=other)
    RateLimitEvent.objects.update(created_at=timezone.now() - timedelta(days=2))
    Report.objects.update(expires_at=timezone.now() - timedelta(minutes=1))
    cleanup_expired_uploads()
    assert [job.payload for job in jobs.all()] == [{}, {}]
    assert not RateLimitEvent.objects.exists()


def test_knows_the_grade_of_the_data_and_the_size_of_things():
    content = compose(None, [finding()], [], []).content
    health = {
        "grade": "B",
        "reason": "Poucos problemas. O que mais pesa: pedidos sem pagamento (0,9%).",
        "passed": [{"code": "missing_match", "message": "Todo item tem um pedido"}],
        "not_checked": [],
        "hidden": 0,
    }
    figures = [{"label": "receita", "value": 2887463.47, "format": "currency"}]
    llm = Script("A nota é B: 0,9% dos pedidos estão sem pagamento. A receita é R$ 2.887.463,47.")
    answer = agent(llm, content={**content, "health": health, "overview": {"figures": figures}}).answer(
        "Por que essa nota?", []
    )
    assert answer.unchecked == []
    told = llm.requests[0]["messages"][1]["content"]
    assert "B, de A (melhor) a E (pior)" in told and "Todo item tem um pedido" in told
    # A report made before the health part still has a conversation.
    old = Script("Não sei.")
    agent(old).answer("Por que essa nota?", [])
    assert "saude_dos_dados" not in old.requests[0]["messages"][1]["content"]
