"""Ask the chat questions whose answers are known, and count how many it gets right.

It calls the real AI, with the keys of `.env`, and costs a few cents. The expected values are worked
out here with pandas, straight from the files, and never with the queries of the chat.

    uv run --directory apps/api python ../../examples/vaga-lume/ask.py [part of a question]
"""

from __future__ import annotations

import io
import logging
import os
import re
import sys
import time
from collections.abc import Callable
from pathlib import Path

API = Path(__file__).resolve().parents[2] / "apps/api"
sys.path.insert(0, str(API))
os.environ.setdefault("DJANGO_SETTINGS_MODULE", "setup.settings.test")

import django

django.setup()

import pandas as pd

from core.services.findings import analyze
from core.services.report.chat import Agent
from core.services.report.compose import compose
from core.services.report.facts import fill
from core.services.report.tables import describe_tables
from tests.masked import masked_vaga_lume
from tests.test_contracts import check as follows_contract
from workers.services.llm_factory import get_llm_client

# Dollars per million tokens of gpt-5.6-luna, in and out.
PRICE = (0.20, 1.20)


def load() -> tuple[dict[str, pd.DataFrame], dict]:
    tables = masked_vaga_lume()
    manifest = {"version": 1, "tables": [entry for entry, _ in tables]}
    data = {}
    for entry, text in tables:
        df = pd.read_csv(io.StringIO(text))
        for column in entry["columns"]:
            if column["type"] == "date":
                df[column["name"]] = pd.to_datetime(df[column["name"]])
        data[entry["id"]] = df
    return data, manifest


def questions(t: dict[str, pd.DataFrame]) -> list[tuple[str, list]]:
    """Each expected item is a value, or a tuple when more than one reading is fair."""
    orders = t["pedidos"].merge(t["clientes"][["id_cliente", "nome", "regiao"]], how="left")
    sold = t["itens"].merge(t["produtos"]).merge(orders, on="id_pedido")
    sold["receita"] = sold.quantidade * sold.preco_unitario * (1 - sold.desconto_pct / 100)
    paid = t["pagamentos"].merge(orders[["id_pedido", "regiao", "data"]], on="id_pedido")
    march = sold[(sold.regiao == "Sul") & (sold.data.dt.strftime("%Y-%m") == "2026-03")]
    march_paid = paid[(paid.regiao == "Sul") & (paid.data_y.dt.strftime("%Y-%m") == "2026-03")]
    march_orders = march.id_pedido.nunique()
    by = lambda c, v="receita", df=sold: df.groupby(c)[v].sum().sort_values(ascending=False)
    channel = orders.canal.value_counts()
    month = orders.data.dt.to_period("M").value_counts()
    names = "janeiro fevereiro março abril maio junho julho agosto setembro outubro novembro dezembro"
    top_month = names.split()[month.index[0].month - 1]
    product, buyer = by("produto"), by("nome")
    # Two clients may share a name, so the largest one by id counts too.
    clients = t["clientes"].set_index("id_cliente").nome
    counts = orders.groupby("id_cliente").size()
    buyers = [buyer.index[0], clients[by("id_cliente").index[0]]]
    buyers += [clients[c] for c in counts[counts == counts.max()].index if c in clients]
    region = by("regiao")
    supplier = sold.merge(t["fornecedores"], on="id_fornecedor")
    late = (orders.dias_entrega > 10).mean() * 100
    lamp = sold[sold.categoria == "Externa"].quantidade.sum()
    pay = t["pagamentos"].forma.value_counts()
    low = orders[orders.nota <= 2]
    return [
        ("Qual o total do Sul em março?", [(march.receita.sum(), march_paid.valor.sum(), march_orders)]),
        ("Quantos pedidos foram feitos em 2026?", [int((orders.data.dt.year == 2026).sum())]),
        ("Qual canal tem mais pedidos, e quantos são?", [channel.index[0], int(channel.iloc[0])]),
        ("Qual a nota média dos pedidos?", [orders.nota.mean()]),
        ("E a nota média de quem comprou pelo site?", [orders[orders.canal == "site"].nota.mean()]),
        ("Quantos clientes temos no Nordeste?", [int((t["clientes"].regiao == "Nordeste").sum())]),
        ("Qual produto traz mais receita? Quanto?", [product.index[0], product.iloc[0]]),
        ("Qual foi a receita total?", [(sold.receita.sum(), t["pagamentos"].valor.sum())]),
        ("Quantos pedidos estão sem pagamento?", [37]),
        ("Qual o valor médio de um pedido?", [(sold.groupby("id_pedido").receita.sum().mean(), t["pagamentos"].valor.mean())]),
        ("Quantos dias leva em média a entrega no Norte?", [orders[orders.regiao == "Norte"].dias_entrega.mean()]),
        ("Que porcentagem dos pedidos demora mais de 10 dias?", [late]),
        ("Em que mês houve mais pedidos?", [top_month]),
        ("Quantas luminárias da categoria Externa foram vendidas?", [(int(lamp), int((sold.categoria == "Externa").sum()))]),
        ("Qual a forma de pagamento mais usada?", [pay.index[0]]),
        ("Quanto o Sudeste vendeu a mais que o Sul?", [region["Sudeste"] - region["Sul"]]),
        ("Quem é o cliente que mais comprou?", [tuple(buyers)]),
        ("Quantos pedidos chegaram em até 3 dias?", [int((orders.dias_entrega <= 3).sum())]),
        ("Qual fornecedor traz mais receita?", [by("fornecedor", df=supplier).index[0]]),
        ("Qual a nota média até 10 dias de entrega e depois disso?", [4.54, 2.16]),
        ("Quantos pedidos receberam nota 1 ou 2?", [len(low)]),
        ("Qual região tem a pior nota média?", [orders.groupby("regiao").nota.mean().idxmin()]),
        ("Qual foi a receita de março de 2024?", ["não"]),
        ("Qual vendedor vendeu mais?", ["não"]),
        ("O desconto causa o aumento das vendas?", ["não"]),
    ]


def changes() -> list[tuple[str, Callable[[dict, dict], bool]]]:
    """A request, and whether the report after it is right, given the one before."""

    def kinds(content: dict) -> list[str]:
        return [f["kind"] for f in content["findings"]]

    def texts(content: dict) -> str:
        blocks = [b["title"] + b["text"] for b in content["blocks"]]
        return fill(" ".join([content["headline"], content["summary"], *blocks]), content["findings"])

    def scoped(content: dict, value: str) -> bool:
        return any(f.get("scope", {}).get("value") == value for f in content["findings"])

    def first(content: dict) -> str:
        return content["blocks"][0]["finding_id"]

    return [
        (
            "Tire o bloco do desconto",
            lambda old, new: len(new["blocks"]) == len(old["blocks"]) - 1
            and not any("desconto" in b["finding_id"] for b in new["blocks"]),
        ),
        (
            "Coloque um gráfico com a receita por região",
            lambda old, new: "requested" in kinds(new)
            and any(f["chart"]["type"] == "bar" for f in new["findings"])
            and len(new["blocks"]) == len(old["blocks"]) + 1,
        ),
        (
            "Quero ver a receita mês a mês, em linha",
            lambda old, new: any(
                f["kind"] == "requested" and len(f["chart"]["data"]) == 18 for f in new["findings"]
            ),
        ),
        (
            "Cruze categoria e região em um mapa de calor com a receita",
            lambda old, new: any(f["chart"].get("cell") for f in new["findings"]),
        ),
        ("Foque o relatório na região Sul", lambda old, new: scoped(new, "Sul")),
        (
            "Comece pelo problema da entrega",
            lambda old, new: "dias_entrega" in first(new) and len(new["blocks"]) >= 3,
        ),
        (
            "Deixe a manchete mais direta, falando da entrega",
            lambda old, new: new["headline"] != old["headline"] and "entrega" in new["headline"].lower(),
        ),
        (
            "Escreva tudo em um tom mais informal",
            lambda old, new: texts(new) != texts(old) and len(new["blocks"]) == len(old["blocks"]),
        ),
    ]


def numbers(text: str) -> list[float]:
    scale = {"mil": 1e3, "milhão": 1e6, "milhões": 1e6}
    out = []
    for number, word in re.findall(r"(\d[\d.]*(?:,\d+)?)\s*(mil(?:h[ãõ]\w+)?)?", text):
        out.append(float(number.rstrip(".").replace(".", "").replace(",", ".")) * scale.get(word, 1))
    return out


def right(answer: str, expected) -> bool:
    options = expected if isinstance(expected, tuple) else (expected,)
    for option in options:
        if isinstance(option, str):
            if option.lower() in answer.lower():
                return True
        elif any(abs(n - float(option)) <= max(0.006 * abs(float(option)), 0.006) for n in numbers(answer)):
            return True
    return False


class Meter:
    """The AI, counting what it costs."""

    def __init__(self, llm):
        self.llm, self.cost = llm, 0.0

    def complete(self, request):
        result = self.llm.complete(request)
        self.cost += result.get("input_tokens", 0) * PRICE[0] / 1e6
        self.cost += result.get("output_tokens", 0) * PRICE[1] / 1e6
        return result


def main(only: str = "") -> None:
    logging.disable(logging.INFO)
    data, manifest = load()
    analysis = analyze(data, manifest)
    content = compose(None, analysis.findings, analysis.quality, []).content
    candidates = {"findings": analysis.findings, **describe_tables(data, manifest)}
    meter = Meter(get_llm_client())
    asked = [q for q in questions(data) if only.lower() in q[0].lower()]
    good = 0
    for question, expected in asked:
        started, cost = time.monotonic(), meter.cost
        agent = Agent(meter, content, candidates, data, manifest)
        answer = agent.answer(question, [])
        ok = all(right(answer.text, e) for e in expected) and not answer.unchecked
        good += ok
        print(
            f"{'certo ' if ok else 'ERRADO'} {time.monotonic() - started:4.1f}s "
            f"US$ {meter.cost - cost:.4f} {question}\n       {' '.join(answer.text.split())[:260]}"
        )
        if not ok:
            print(f"       esperado: {expected} | sem origem: {answer.unchecked}")
            for query in answer.queries:
                print(f"       {' '.join(query['sql'].split())[:300]}")
    if asked:
        print(f"\n{good} de {len(asked)} respostas certas. US$ {meter.cost / len(asked):.4f} cada.\n")

    wanted = [c for c in changes() if only.lower() in c[0].lower()]
    good, before = 0, meter.cost
    for request, holds in wanted:
        started = time.monotonic()
        answer = Agent(meter, content, candidates, data, manifest).answer(request, [])
        ok = answer.content is not None and holds(content, answer.content)
        good += ok
        print(f"{'certo ' if ok else 'ERRADO'} {time.monotonic() - started:4.1f}s {request}")
        print(f"       {' '.join(answer.text.split())[:220]}")
        if answer.content is not None:
            follows_contract("report", answer.content)
            for block in answer.content["blocks"]:
                title, text = (fill(block[k], answer.content["findings"]) for k in ("title", "text"))
                print(f"         - {title} | {text}")
    if wanted:
        cost = (meter.cost - before) / len(wanted)
        print(f"\n{good} de {len(wanted)} mudanças certas. US$ {cost:.4f} cada.")
    print(f"Total: US$ {meter.cost:.3f}")


if __name__ == "__main__":
    main(*sys.argv[1:2])
