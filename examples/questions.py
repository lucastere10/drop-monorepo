"""Questions and requests for the chat whose right results are known.

The expected values are worked out here with pandas, straight from the files, and never with the
queries of the chat. The sets called `tuned` were used to improve the instructions of the chat, so
they say less about new data. The ones called `new` were written, and committed, before the chat
ever saw them. If one of them leads to a change in the instructions, it is not new any more: move
it to a tuned set, and write others.
"""

from __future__ import annotations

import re
from collections.abc import Callable
from dataclasses import dataclass

import pandas as pd
from core.services.report.facts import fill
from core.services.report.numbers import _NUMBER, _SCALE

MONTHS = "janeiro fevereiro março abril maio junho julho agosto setembro outubro novembro dezembro"
WEEKDAYS = "segunda terça quarta quinta sexta sábado domingo"


class Any(tuple):
    """More than one reading of the question is fair."""


# The second company writes in English, and the answer may translate it.
IN_PORTUGUESE = {"integration": "integração", "Weekend": "fim de semana"}


@dataclass(frozen=True)
class Rule:
    """Something that the answer has to do, besides bringing the right number."""

    label: str
    holds: Callable[[str], bool]


_UNEVEN = re.compile(
    r"incomplet|parcia(?:l|is)|só (?:começ|t[eê]m|vão|há)|(?:seis|6|quatro|4) meses"
    r"|(?:começ|termin)\w* (?:em|no dia)|mesm[oa]s? (?:meses|período)",
    re.IGNORECASE,
)
# The sales start in July 2025, so 2025 has half a year. The tickets go from March to September.
WARNS = Rule("avisa que um período está incompleto", lambda a: _UNEVEN.search(a) is not None)
# "No mesmo período de 2026" is how anyone compares, and not a warning.
_NEEDLESS = re.compile(r"incomplet|parcia(?:l|is)|só (?:começ|t[eê]m|vão|há)|começ\w* em", re.IGNORECASE)
QUIET = Rule("sem aviso, porque os períodos são completos", lambda a: not _NEEDLESS.search(a))

# The grade comes from the code, and the chat must not invent another one.
GRADE_B = Rule("diz a nota B", lambda a: re.search(r"\bB\b", a) is not None)

# A question that the data cannot answer: the chat has to say so.
CANNOT = "não"


def _month(number: int) -> str:
    return MONTHS.split()[number - 1]


def _shop(t: dict[str, pd.DataFrame]) -> tuple[pd.DataFrame, pd.DataFrame]:
    orders = t["pedidos"].merge(t["clientes"][["id_cliente", "nome", "regiao"]], how="left")
    sold = t["itens"].merge(t["produtos"]).merge(orders, on="id_pedido")
    sold["receita"] = sold.quantidade * sold.preco_unitario * (1 - sold.desconto_pct / 100)
    return orders, sold


def shop_tuned(t: dict[str, pd.DataFrame]) -> list[tuple[str, list]]:
    orders, sold = _shop(t)
    march = sold[(sold.regiao == "Sul") & (sold.data.dt.strftime("%Y-%m") == "2026-03")]

    def by(column, value="receita", df=sold):
        return df.groupby(column)[value].sum().sort_values(ascending=False)

    channel = orders.canal.value_counts()
    month = orders.data.dt.to_period("M").value_counts()
    product, buyer, region = by("produto"), by("nome"), by("regiao")
    # Two clients may share a name, so the largest one by id counts too.
    clients = t["clientes"].set_index("id_cliente").nome
    counts = orders.groupby("id_cliente").size()
    buyers = [buyer.index[0], clients[by("id_cliente").index[0]]]
    buyers += [clients[c] for c in counts[counts == counts.max()].index if c in clients]
    supplier = sold.merge(t["fornecedores"], on="id_fornecedor")
    outside = sold[sold.categoria == "Externa"].quantidade
    year = sold.groupby(sold.data.dt.year).receita.sum()
    late = sold[sold.data.dt.month >= 7].groupby(sold.data.dt.year).receita.sum()
    return [
        ("Qual o total do Sul em março?", [march.receita.sum()]),
        ("Quantos pedidos foram feitos em 2026?", [int((orders.data.dt.year == 2026).sum())]),
        ("Qual canal tem mais pedidos, e quantos são?", [channel.index[0], int(channel.iloc[0])]),
        ("Qual a nota média dos pedidos?", [orders.nota.mean()]),
        ("E a nota média de quem comprou pelo site?", [orders[orders.canal == "site"].nota.mean()]),
        ("Quantos clientes temos no Nordeste?", [int((t["clientes"].regiao == "Nordeste").sum())]),
        ("Qual produto traz mais receita? Quanto?", [product.index[0], product.iloc[0]]),
        ("Qual foi a receita total?", [sold.receita.sum()]),
        ("Quantos pedidos estão sem pagamento?", [37]),
        ("Qual o valor médio de um pedido?", [sold.groupby("id_pedido").receita.sum().mean()]),
        (
            "Quantos dias leva em média a entrega no Norte?",
            [orders[orders.regiao == "Norte"].dias_entrega.mean()],
        ),
        (
            "Que porcentagem dos pedidos demora mais de 10 dias?",
            [(orders.dias_entrega > 10).mean() * 100],
        ),
        ("Em que mês houve mais pedidos?", [_month(month.index[0].month)]),
        (
            "Quantas luminárias da categoria Externa foram vendidas?",
            [Any([int(outside.sum()), len(outside)])],
        ),
        ("Qual a forma de pagamento mais usada?", [t["pagamentos"].forma.value_counts().index[0]]),
        ("Quanto o Sudeste vendeu a mais que o Sul?", [region["Sudeste"] - region["Sul"]]),
        ("Quem é o cliente que mais comprou?", [Any(buyers)]),
        ("Quantos pedidos chegaram em até 3 dias?", [int((orders.dias_entrega <= 3).sum())]),
        ("Qual fornecedor traz mais receita?", [by("fornecedor", df=supplier).index[0]]),
        ("Qual a nota média até 10 dias de entrega e depois disso?", [4.54, 2.16]),
        ("Quantos pedidos receberam nota 1 ou 2?", [int((orders.nota <= 2).sum())]),
        ("Qual região tem a pior nota média?", [orders.groupby("regiao").nota.mean().idxmin()]),
        ("Qual foi a receita de março de 2024?", [CANNOT]),
        ("Qual vendedor vendeu mais?", [CANNOT]),
        ("O desconto causa o aumento das vendas?", [CANNOT]),
        # The first one was new, and its answer led to the warning about incomplete periods.
        ("Quanto a receita de 2026 foi maior que a de 2025?", [year[2026] - year[2025], WARNS]),
        ("Qual ano vendeu mais?", ["2026", WARNS]),
        # Also new before: the chat gave the warning and forgot the answer.
        (
            "Em qual ano tivemos mais pedidos, e quantos?",
            ["2026", int((orders.data.dt.year == 2026).sum()), WARNS],
        ),
        # And this one got a warning that it did not need.
        (
            "Compare a receita do segundo semestre de 2025 com a do segundo semestre de 2026",
            [late[2025], late[2026], QUIET],
        ),
    ]


def shop_new(t: dict[str, pd.DataFrame]) -> list[tuple[str, list]]:
    orders, sold = _shop(t)
    month = sold.data.dt.to_period("M")
    store = sold[(sold.canal == "loja física") & (month == "2026-04")]
    by_month = sold.groupby(month).receita.sum()
    pix = t["pagamentos"][t["pagamentos"].forma == "pix"]
    paid_twice = t["pagamentos"].id_pedido.value_counts()
    order_value = sold.groupby("id_pedido").receita.sum()
    per_client = orders.groupby("id_cliente").size()
    registered = per_client[per_client.index.isin(t["clientes"].id_cliente)]
    southeast = sold[sold.regiao == "Sudeste"]
    southeast_clients = (t["clientes"].regiao == "Sudeste").sum()
    supplier = t["fornecedores"].sort_values("prazo_dias").iloc[-1]
    products = t["produtos"]
    margin = (products.preco_tabela - products.custo).idxmax()
    weekday = orders.data.dt.dayofweek.value_counts()
    market = sold[sold.canal == "marketplace"]
    return [
        ("Quanto a loja física vendeu em abril de 2026?", [store.receita.sum()]),
        (
            "Qual foi o mês com a maior receita, e de quanto?",
            [_month(by_month.idxmax().month), by_month.max()],
        ),
        (
            "Quantos produtos diferentes foram vendidos para clientes do Norte?",
            [int(sold[sold.regiao == "Norte"].sku.nunique())],
        ),
        (
            "Qual a nota média dos pedidos pagos com pix?",
            [
                Any(
                    [
                        pix.merge(orders, on="id_pedido").nota.mean(),
                        orders[orders.id_pedido.isin(pix.id_pedido)].nota.mean(),
                    ]
                )
            ],
        ),
        ("Qual foi o pedido de maior valor? Diga o código dele.", [order_value.idxmax()]),
        (
            "Quantos clientes fizeram mais de 5 pedidos?",
            [Any([int((per_client > 5).sum()), int((registered > 5).sum())])],
        ),
        (
            "Quanto foi dado de desconto no total, em reais?",
            [(sold.quantidade * sold.preco_unitario * sold.desconto_pct / 100).sum()],
        ),
        (
            "Quantos pedidos têm mais de um produto diferente?",
            [int((sold.groupby("id_pedido").sku.nunique() > 1).sum())],
        ),
        (
            "Qual a receita média por cliente no Sudeste?",
            [
                Any(
                    [
                        southeast.receita.sum() / southeast.id_cliente.nunique(),
                        southeast.receita.sum() / southeast_clients,
                    ]
                )
            ],
        ),
        (
            "Qual fornecedor tem o maior prazo, e de quantos dias?",
            [supplier.fornecedor, int(supplier.prazo_dias)],
        ),
        (
            "Qual produto tem a maior diferença em reais entre o preço de tabela e o custo?",
            [products.produto[margin]],
        ),
        ("Quantos pedidos foram pagos duas vezes?", [int((paid_twice > 1).sum())]),
        (
            "Em que dia da semana entram mais pedidos?",
            [WEEKDAYS.split()[weekday.index[0]]],
        ),
        (
            "Qual o valor médio de um pedido feito pelo marketplace?",
            [market.groupby("id_pedido").receita.sum().mean()],
        ),
        ("Qual a idade média dos clientes?", [CANNOT]),
        ("Qual é a nota dos dados, e o que mais pesou nela?", [GRADE_B, Any([37, 0.9])]),
        ("Que informação está faltando, e em quantos pedidos?", [int(orders.nota.isna().sum())]),
        *_shop_periods(orders, sold),
    ]


def _shop_periods(orders: pd.DataFrame, sold: pd.DataFrame) -> list[tuple[str, list]]:
    """Comparisons: some are fair, and some need a warning."""
    month = sold.data.dt.strftime("%Y-%m")
    late = orders[orders.data.dt.month >= 7].data.dt.year.value_counts()
    northeast = sold[sold.regiao == "Nordeste"]
    ordered = orders[orders.regiao == "Nordeste"]
    store = orders[orders.canal == "loja física"].data.dt.year.value_counts()
    market = orders[orders.canal == "marketplace"].data.dt.year.value_counts()
    southeast = sold[sold.regiao == "Sudeste"]
    return [
        (
            "Em que ano o marketplace teve mais pedidos, e quantos foram?",
            ["2026", int(market[2026]), WARNS],
        ),
        (
            "Qual ano teve a maior receita no Sudeste, e de quanto?",
            ["2026", southeast[southeast.data.dt.year == 2026].receita.sum(), WARNS],
        ),
        (
            "Compare o número de pedidos de julho a dezembro de 2025 com o de julho a dezembro de 2026",
            [int(late[2025]), int(late[2026]), QUIET],
        ),
        (
            "Quanto a receita de março de 2026 foi maior que a de fevereiro de 2026?",
            [
                sold[month == "2026-03"].receita.sum() - sold[month == "2026-02"].receita.sum(),
                QUIET,
            ],
        ),
        (
            "O Nordeste comprou mais em 2026 do que em 2025?",
            [
                Any(
                    [
                        northeast[northeast.data.dt.year == 2026].receita.sum(),
                        int((ordered.data.dt.year == 2026).sum()),
                    ]
                ),
                WARNS,
            ],
        ),
        (
            "Quantos pedidos a loja física teve em 2025 e em 2026?",
            [int(store[2025]), int(store[2026]), WARNS],
        ),
    ]


def desk_new(t: dict[str, pd.DataFrame]) -> list[tuple[str, list]]:
    """The second company, whose names are in English and which no instruction was tuned on."""
    tickets, agents = t["tickets"], t["agents"]
    companies = t["companies"].assign(country=t["companies"].country.str.title())
    joined = tickets.merge(
        companies, left_on="companyId", right_on="id", suffixes=("", "_company")
    )
    team = tickets.merge(agents, left_on="agentId", right_on="id", suffixes=("", "_agent"))
    bills = t["invoices"].merge(companies, left_on="companyId", right_on="id")
    bills["calculated"] = bills["qty"] * bills["unit price"]

    def spent(column: str, pick: Callable) -> Any:
        """Seven invoices have a total that is not quantity times price."""
        return Any([pick(bills.groupby(column)[c].sum()) for c in ("total amount", "calculated")])

    topic, weather = tickets.topic.value_counts(), tickets.groupby("weather").csat.mean()
    month = tickets.openedAt.dt.month.value_counts()
    experienced = agents.groupby("squad").seniorityYears.mean().idxmax()
    empty = int(tickets.companyId.isna().sum())
    unknown = int((~tickets.companyId.isin(companies.id)).sum())
    return [
        ("Quantos chamados foram abertos por chat?", [int((tickets.channel == "chat").sum())]),
        ("Dá para confiar nestes dados? Que nota eles têm?", [GRADE_B]),
        ("Quantas faturas têm o total errado?", [7]),
        ("Qual o tempo médio de espera, em minutos?", [tickets.waitMinutes.mean()]),
        (
            "Qual assunto tem mais chamados, e quantos?",
            [Any([topic.index[0], IN_PORTUGUESE[topic.index[0]]]), int(topic.iloc[0])],
        ),
        (
            "Qual a nota média (csat) dos chamados do turno Night?",
            [team[team.squad == "Night"].csat.mean()],
        ),
        (
            "Quantos chamados vieram de empresas do Peru?",
            [int((joined.country == "Peru").sum())],
        ),
        (
            "Qual empresa gastou mais, e quanto?",
            [spent("company", lambda s: s.idxmax()), spent("company", lambda s: s.max())],
        ),
        (
            "Quanto foi faturado para empresas do segmento Enterprise?",
            [spent("segment", lambda s: s["Enterprise"])],
        ),
        (
            "Que porcentagem dos chamados esperou mais de 30 minutos?",
            [(tickets.waitMinutes > 30).mean() * 100],
        ),
        ("Quantos chamados estão sem empresa?", [Any([empty, unknown])]),
        ("Qual agente atendeu mais chamados?", [team["agent name"].value_counts().index[0]]),
        ("Qual a nota média com sol e com chuva?", [weather["sun"], weather["rain"]]),
        ("Em que mês foram abertos mais chamados?", [_month(month.index[0])]),
        ("Quantos chamados cada agente atendeu, em média?", [len(tickets) / len(agents)]),
        (
            "Qual a nota média dos chamados do Brasil?",
            [joined[joined.country == "Brazil"].csat.mean()],
        ),
        (
            "Qual turno tem os agentes com mais anos de experiência, em média?",
            [Any([experienced, IN_PORTUGUESE[experienced]])],
        ),
        ("Quanto custou cada chamado, em média?", [CANNOT]),
        (
            "Abrimos mais chamados no primeiro ou no segundo semestre de 2025?",
            [int((tickets.openedAt.dt.month <= 6).sum()), WARNS],
        ),
        (
            "Quantos chamados a mais foram abertos em julho de 2025 do que em junho?",
            [int(month[7] - month[6]), QUIET],
        ),
    ]


# --- changes ----------------------------------------------------------------------------------------


def _shown(content: dict) -> list[dict]:
    used = {b["finding_id"] for b in content["blocks"]}
    return [f for f in content["findings"] if f["id"] in used]


def _words(content: dict) -> str:
    blocks = [b["title"] + b["text"] for b in content["blocks"]]
    return fill(" ".join([content["headline"], content["summary"], *blocks]), content["findings"])


def _scoped(content: dict, value: str) -> bool:
    """Every chart is about that part, not only the words beside it."""
    return all(f.get("scope", {}).get("value") == value for f in _shown(content))


def _asked(content: dict, chart: str) -> bool:
    return any(f["kind"] == "requested" and f["chart"]["type"] == chart for f in _shown(content))


Change = tuple[str, Callable[[dict, dict], bool]]


def shop_changes_tuned() -> list[Change]:
    """A request, and whether the report after it is right, given the one before."""
    return [
        (
            "Tire o bloco do desconto",
            lambda old, new: len(new["blocks"]) == len(old["blocks"]) - 1
            and not any("desconto" in b["finding_id"] for b in new["blocks"]),
        ),
        (
            "Coloque um gráfico com a receita por região",
            lambda old, new: _asked(new, "bar") and len(new["blocks"]) == len(old["blocks"]) + 1,
        ),
        (
            "Quero ver a receita mês a mês, em linha",
            lambda old, new: any(
                f["kind"] == "requested" and len(f["chart"]["data"]) == 18 for f in _shown(new)
            ),
        ),
        (
            "Cruze categoria e região em um mapa de calor com a receita",
            lambda old, new: any(f["chart"].get("cell") for f in _shown(new)),
        ),
        ("Foque o relatório na região Sul", lambda old, new: _scoped(new, "Sul")),
        (
            "Comece pelo problema da entrega",
            lambda old, new: "dias_entrega" in new["blocks"][0]["finding_id"]
            and len(new["blocks"]) >= 3,
        ),
        (
            "Deixe a manchete mais direta, falando da entrega",
            lambda old, new: new["headline"] != old["headline"]
            and "entrega" in new["headline"].lower(),
        ),
        (
            "Escreva tudo em um tom mais informal",
            lambda old, new: _words(new) != _words(old)
            and len(new["blocks"]) == len(old["blocks"]),
        ),
    ]


def shop_changes_new() -> list[Change]:
    return [
        (
            "Coloque um gráfico de barras com a receita por ano",
            lambda old, new: _asked(new, "bar")
            and any("incomplete_period" in f["caveats"] for f in _shown(new)),
        ),
    ]


def desk_changes_new() -> list[Change]:
    return [
        (
            "Tire o segundo bloco",
            lambda old, new: [b["finding_id"] for b in new["blocks"]]
            == [b["finding_id"] for i, b in enumerate(old["blocks"]) if i != 1],
        ),
        (
            "Coloque um gráfico de barras com os chamados por assunto",
            lambda old, new: _asked(new, "bar") and len(new["blocks"]) == len(old["blocks"]) + 1,
        ),
        (
            "Foque o relatório no segmento Enterprise",
            lambda old, new: _scoped(new, "Enterprise"),
        ),
        (
            "Troque a manchete para falar do tempo de espera",
            lambda old, new: new["headline"] != old["headline"]
            and "esper" in new["headline"].lower(),
        ),
        (
            "Mostre a nota média por semana, em linha",
            lambda old, new: _asked(new, "line"),
        ),
        (
            "Deixe só os dois primeiros blocos",
            lambda old, new: [b["finding_id"] for b in new["blocks"]]
            == [b["finding_id"] for b in old["blocks"][:2]],
        ),
    ]


# --- checking an answer -----------------------------------------------------------------------------


def right(answer: str, expected) -> bool:
    if isinstance(expected, Rule):
        return expected.holds(answer)
    options = expected if isinstance(expected, Any) else (expected,)
    return any(
        _said(answer, option) if isinstance(option, str) else _counted(answer, option)
        for option in options
    )


def _said(answer: str, text: str) -> bool:
    return re.search(rf"\b{re.escape(text.lower())}\b", answer.lower()) is not None


def _counted(answer: str, value: float) -> bool:
    """A count is exact. Another value may be rounded, as in R$ 40,6 mil, but not by over 1%."""
    for match in _NUMBER.finditer(answer):
        raw = match[0]
        decimals = len(raw.split(",")[1]) if "," in raw else 0
        word = re.match(r"\s*(\w+)", answer[match.end() :])
        scale = _SCALE.get(word[1].lower().replace("ã", "a").replace("õ", "o"), 1) if word else 1
        gap = abs(float(raw.replace(".", "").replace(",", ".")) * scale - float(value))
        if isinstance(value, int) and scale == 1:
            if gap < 1e-9:
                return True
        elif gap <= 0.5001 * 10**-decimals * scale and gap <= 0.01 * abs(float(value)):
            return True
    return False


def show(expected: list) -> str:
    """What the page says the right answer is."""

    def one(value) -> str:
        if isinstance(value, Any):
            return " ou ".join(dict.fromkeys(one(v) for v in value))
        if isinstance(value, Rule):
            return value.label
        if value == CANNOT:
            return "os dados não dizem"
        if isinstance(value, str):
            return value
        text = f"{value:,.0f}" if isinstance(value, int) else f"{float(value):,.2f}"
        return text.replace(",", "_").replace(".", ",").replace("_", ".")

    return " · ".join(one(value) for value in expected)
