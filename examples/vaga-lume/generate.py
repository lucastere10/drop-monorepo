"""Build the Vaga-lume example: a made-up lamp store with planted findings and errors.

Everything is fictional. CPFs use the 000.000.xxx range, emails use example.com.
Running it again writes the same tables. `truth.json` lists what Drop should find.

    uv run python examples/vaga-lume/generate.py
"""

from __future__ import annotations

import csv
import json
import random
from collections import defaultdict
from datetime import date, datetime, timedelta
from pathlib import Path

from openpyxl import Workbook

HERE = Path(__file__).parent
OUT = HERE.parents[1] / "apps/web/public/samples/vaga-lume"
START, END = date(2025, 7, 1), date(2026, 12, 31)
STORE_CLOSED = date(2026, 4, 1)
NEW_CARRIER = date(2026, 6, 1)
SLOW_DAYS = 10

FIRST = "Ana Bruno Carla Davi Elisa Fabio Gabriela Heitor Iris Joao Karina Lucio Marina Nelson Olivia Paulo Rita Samuel Tania Vitor".split()
MIDDLE = "Alves Barros Campos Duarte Esteves Farias Gomes Hora Izidoro Jardim".split()
LAST = "Lima Moraes Nunes Oliveira Prado Queiroz Ramos Silveira Teixeira Vieira".split()
CITIES = {
    "Sudeste": ["São Paulo", "Campinas", "Belo Horizonte", "Rio de Janeiro"],
    "Sul": ["Curitiba", "Porto Alegre", "Joinville"],
    "Nordeste": ["Recife", "Salvador", "Fortaleza"],
    "Centro-Oeste": ["Goiânia", "Brasília"],
    "Norte": ["Belém", "Manaus"],
}
REGION_WEIGHT = {"Sudeste": 42, "Sul": 20, "Nordeste": 20, "Centro-Oeste": 10, "Norte": 8}
DELIVERY = {"Sudeste": 5, "Sul": 11, "Nordeste": 8, "Centro-Oeste": 7, "Norte": 12}
AREA_CODE = {"Sudeste": "11", "Sul": "41", "Nordeste": "81", "Centro-Oeste": "62", "Norte": "91"}
CATEGORIES = ["Decorativa", "Externa", "Industrial", "Smart"]
NOTES = [
    "Prefere contato pela manhã.",
    "Pediu para falar com {name} antes da entrega.",
    "Cliente antigo, comprava na loja da rua.",
    "Recebe no trabalho, portaria 2.",
]


def cpf(n: int) -> str:
    digits = [int(d) for d in f"{n:09d}"]
    for size in (10, 11):
        rest = sum(d * w for d, w in zip(digits, range(size, 1, -1), strict=True)) * 10 % 11
        digits.append(rest % 10)
    s = "".join(map(str, digits))
    return f"{s[:3]}.{s[3:6]}.{s[6:9]}-{s[9:]}"


def br(value: float) -> str:
    return f"{value:.2f}".replace(".", ",")


def day(value: date) -> str:
    return value.strftime("%d/%m/%Y")


def build(seed: int = 7) -> tuple[dict[str, list[dict]], dict]:
    rng = random.Random(seed)

    products = []
    for i in range(40):
        category = CATEGORIES[i % 4]
        price = round(rng.uniform(40, 420), 2)
        products.append(
            {
                "sku": f"VL-{i + 1:03d}",
                "produto": f"Luminária {category} {i // 4 + 1}",
                "categoria": category,
                "id_fornecedor": f"F{i % 6 + 1}",
                "preco_tabela": price,
                "custo": round(price * rng.uniform(0.48, 0.56), 2),
            }
        )
    best_sellers = {p["sku"] for p in products[:8]}

    clients = []
    for i in range(1200):
        region = rng.choices(list(REGION_WEIGHT), REGION_WEIGHT.values())[0]
        name = f"{rng.choice(FIRST)} {rng.choice(MIDDLE)} {rng.choice(LAST)}"
        clients.append(
            {
                "id_cliente": f"C{i + 1:04d}",
                "nome": name,
                "cpf": cpf(i + 1),
                "email": f"{name.lower().replace(' ', '.')}.{i + 1}@example.com",
                "telefone": f"({AREA_CODE[region]}) 90000-{i + 1:04d}",
                "cidade": rng.choice(CITIES[region]),
                "regiao": region,
                "cadastro": START - timedelta(days=rng.randint(0, 900)),
                "observacoes": rng.choice(NOTES).format(name=rng.choice(FIRST))
                if rng.random() < 0.15
                else "",
            }
        )

    orders, items, payments = [], [], []
    span = (END - START).days
    while len(orders) < 4000:
        when = START + timedelta(days=rng.randint(0, span))
        channel = rng.choices(["site", "marketplace", "loja física"], [45, 30, 25])[0]
        if channel == "loja física" and when >= STORE_CLOSED and rng.random() < 0.8:
            continue
        client = rng.choice(clients)
        region = client["regiao"]
        base = DELIVERY[region]
        if region == "Sul" and when >= NEW_CARRIER:
            base = 6
        took = max(1, round(rng.gauss(base, 2.2)))
        rating = rng.choices([5, 4, 3], [62, 30, 8])[0]
        if took > SLOW_DAYS:
            rating = rng.choices([1, 2, 3, 4], [26, 40, 26, 8])[0]
        number = f"P{len(orders) + 1:05d}"
        total = 0.0
        for _ in range(rng.choices([1, 2, 3], [45, 35, 20])[0]):
            weights = [
                (9 if p["sku"] in best_sellers else 1)
                * (4 if region == "Nordeste" and p["categoria"] == "Externa" else 1)
                for p in products
            ]
            product = rng.choices(products, weights)[0]
            discount = rng.choice([0, 0, 0, 5, 10, 15, 20])
            quantity = max(1, round(rng.gauss(1.4 + discount * 0.16, 0.8)))
            total += round(quantity * product["preco_tabela"] * (1 - discount / 100), 2)
            items.append(
                {
                    "id_pedido": number,
                    "sku": product["sku"],
                    "quantidade": quantity,
                    "preco_unitario": product["preco_tabela"],
                    "desconto_pct": discount,
                }
            )
        orders.append(
            {
                "id_pedido": number,
                "id_cliente": client["id_cliente"],
                "data": when,
                "canal": channel,
                "dias_entrega": took,
                "nota": rating,
            }
        )
        payments.append(
            {
                "id_pagamento": f"G{len(payments) + 1:05d}",
                "id_pedido": number,
                "data": when + timedelta(days=rng.randint(0, 3)),
                "valor": round(total, 2),
                "forma": rng.choice(["pix", "cartão", "boleto"]),
            }
        )

    # Errors. Each group uses different orders, so the counts do not overlap.
    picked = rng.sample(range(len(orders)), 37 + 12 + 18 + 25)
    unpaid, doubled, wrong, orphan = picked[:37], picked[37:49], picked[49:67], picked[67:]
    for i in wrong:
        payments[i]["valor"] = round(payments[i]["valor"] * rng.choice([0.9, 1.1]), 2)
    for n, i in enumerate(orphan):
        orders[i]["id_cliente"] = f"C9{n:03d}"
    extra = [
        {**payments[i], "id_pagamento": f"G{len(payments) + n + 1:05d}"}
        for n, i in enumerate(doubled)
    ]
    missing = {orders[i]["id_pedido"] for i in unpaid}
    payments = [p for p in payments if p["id_pedido"] not in missing] + extra
    no_rating = rng.sample(range(len(orders)), 320)
    for i in no_rating:
        orders[i]["nota"] = None
    sao_paulo = [c for c in clients if c["cidade"] == "São Paulo"]
    respelled = rng.sample(sao_paulo, 40)
    for n, c in enumerate(respelled):
        c["cidade"] = ["SAO PAULO", "S. Paulo"][n % 2]
    repeated = rng.sample(clients, 9)
    for n, c in enumerate(repeated):
        clients.append({**c, "id_cliente": f"C{1200 + n + 1:04d}"})

    suppliers = [
        {"id_fornecedor": f"F{i + 1}", "fornecedor": f"Fornecedor {'ABCDEF'[i]}", "prazo_dias": 7 + i * 3}
        for i in range(6)
    ]
    tables = {
        "clientes": clients,
        "pedidos": orders,
        "itens": items,
        "pagamentos": payments,
        "produtos": products,
        "fornecedores": suppliers,
    }
    errors = {
        "orders_without_payment": sorted(missing),
        "orders_paid_twice": sorted(orders[i]["id_pedido"] for i in doubled),
        "payments_with_wrong_value": sorted(orders[i]["id_pedido"] for i in wrong),
        "orders_with_unknown_client": sorted(orders[i]["id_pedido"] for i in orphan),
        "clients_registered_twice": sorted(c["cpf"] for c in repeated),
    }
    return tables, truth(tables, errors, best_sellers)


def truth(tables: dict[str, list[dict]], errors: dict, best_sellers: set[str]) -> dict:
    """Numbers are measured on the final tables, never copied from the settings above."""
    region = {c["id_cliente"]: c["regiao"] for c in tables["clientes"]}
    category = {p["sku"]: p["categoria"] for p in tables["produtos"]}
    buyer = {o["id_pedido"]: region.get(o["id_cliente"]) for o in tables["pedidos"]}

    def mean(values) -> float:
        values = list(values)
        return round(sum(values) / len(values), 2)

    rated = [o for o in tables["pedidos"] if o["nota"] is not None]
    south = [o for o in tables["pedidos"] if region.get(o["id_cliente"]) == "Sul"]
    took = defaultdict(list)
    for o in tables["pedidos"]:
        if o["id_cliente"] in region:
            took[region[o["id_cliente"]]].append(o["dias_entrega"])
    store = defaultdict(int)
    for o in tables["pedidos"]:
        if o["canal"] == "loja física":
            store[o["data"].strftime("%Y-%m")] += 1
    revenue, units, sold = defaultdict(float), defaultdict(list), defaultdict(int)
    for it in tables["itens"]:
        revenue[it["sku"]] += it["quantidade"] * it["preco_unitario"] * (1 - it["desconto_pct"] / 100)
        units[it["desconto_pct"]].append(it["quantidade"])
        sold[buyer[it["id_pedido"]], category[it["sku"]]] += 1

    def share(reg: str | None, cat: str) -> float:
        part = {k: n for k, n in sold.items() if k[0] and (k[0] == reg if reg else k[0] != "Nordeste")}
        return round(100 * sum(n for k, n in part.items() if k[1] == cat) / sum(part.values()), 1)

    return {
        "company": "Vaga-lume (empresa fictícia)",
        "tables": {name: len(rows) for name, rows in tables.items()},
        "links": [
            ["pedidos.id_cliente", "clientes.id_cliente"],
            ["itens.id_pedido", "pedidos.id_pedido"],
            ["itens.sku", "produtos.sku"],
            ["pagamentos.id_pedido", "pedidos.id_pedido"],
            ["produtos.id_fornecedor", "fornecedores.id_fornecedor"],
        ],
        "findings": [
            {
                "kind": "threshold",
                "columns": ["pedidos.dias_entrega", "pedidos.nota"],
                "expect": {
                    "last_good_day": SLOW_DAYS,
                    "mean_until": mean(o["nota"] for o in rated if o["dias_entrega"] <= SLOW_DAYS),
                    "mean_after": mean(o["nota"] for o in rated if o["dias_entrega"] > SLOW_DAYS),
                },
            },
            {
                "kind": "concentration",
                "columns": ["produtos.sku", "itens.quantidade", "itens.preco_unitario"],
                "expect": {
                    "top_items": len(best_sellers),
                    "of_items": len(tables["produtos"]),
                    "revenue_share_pct": round(
                        100 * sum(sorted(revenue.values(), reverse=True)[:8]) / sum(revenue.values()), 1
                    ),
                },
            },
            {
                "kind": "change_over_time",
                "columns": ["pedidos.data", "pedidos.canal"],
                "expect": {
                    "value": "loja física",
                    "from": STORE_CLOSED.isoformat(),
                    "orders_per_month_before": mean(n for m, n in store.items() if m < "2026-04"),
                    "orders_per_month_after": mean(n for m, n in store.items() if m >= "2026-04"),
                },
            },
            {
                "kind": "category_cross",
                "columns": ["clientes.regiao", "produtos.categoria"],
                "expect": {
                    "pair": ["Nordeste", "Externa"],
                    "share_pct": share("Nordeste", "Externa"),
                    "share_elsewhere_pct": share(None, "Externa"),
                },
            },
            {
                "kind": "relation",
                "columns": ["itens.desconto_pct", "itens.quantidade"],
                "expect": {
                    "direction": "positive",
                    "mean_units_no_discount": mean(units[0]),
                    "mean_units_20pct": mean(units[20]),
                },
            },
            {
                "kind": "before_after",
                "columns": ["pedidos.data", "pedidos.dias_entrega", "clientes.regiao"],
                "expect": {
                    "group": "Sul",
                    "from": NEW_CARRIER.isoformat(),
                    "mean_before": mean(o["dias_entrega"] for o in south if o["data"] < NEW_CARRIER),
                    "mean_after": mean(o["dias_entrega"] for o in south if o["data"] >= NEW_CARRIER),
                },
            },
            {
                "kind": "group_difference",
                "columns": ["clientes.regiao", "pedidos.dias_entrega"],
                "expect": {
                    "group": "Norte",
                    "mean": mean(took["Norte"]),
                    "mean_elsewhere": mean(d for r, days in took.items() if r != "Norte" for d in days),
                    "other_end": "Sudeste",
                    "mean_other_end": mean(took["Sudeste"]),
                },
            },
        ],
        "obvious": [
            {"columns": ["produtos.preco_tabela", "produtos.custo"], "why": "custo é parte do preço"},
            {"columns": ["pedidos.data", "pagamentos.data"], "why": "paga-se logo após pedir"},
        ],
        "not_findings": [
            ["pagamentos.forma", "pedidos.nota"],
            ["pagamentos.forma", "pedidos.dias_entrega"],
            ["pedidos.canal", "pedidos.nota"],
        ],
        "errors": errors,
        "empty_ratings": sum(o["nota"] is None for o in tables["pedidos"]),
        "city_spellings": {"São Paulo": ["S. Paulo", "SAO PAULO"]},
        "personal_data": {
            "name": ["clientes.nome"],
            "cpf": ["clientes.cpf"],
            "email": ["clientes.email"],
            "phone": ["clientes.telefone"],
            "free_text": ["clientes.observacoes"],
        },
    }


def write(tables: dict[str, list[dict]], facts: dict) -> None:
    OUT.mkdir(parents=True, exist_ok=True)

    def cell(value):
        if value is None:
            return ""
        if isinstance(value, float):
            return br(value)
        return day(value) if isinstance(value, date) else value

    for name in ("clientes", "pedidos", "itens", "pagamentos"):
        rows = tables[name]
        with (OUT / f"{name}.csv").open("w", encoding="utf-8", newline="") as f:
            out = csv.writer(f, delimiter=";", lineterminator="\n")
            out.writerow(rows[0])
            out.writerows([cell(v) for v in row.values()] for row in rows)

    book = Workbook()
    book.properties.created = book.properties.modified = datetime(2026, 12, 31)
    book.remove(book.active)
    for name in ("produtos", "fornecedores"):
        sheet = book.create_sheet(name)
        sheet.append(list(tables[name][0]))
        for row in tables[name]:
            sheet.append(list(row.values()))
    book.save(OUT / "produtos.xlsx")

    text = json.dumps(facts, ensure_ascii=False, indent=2)
    (HERE / "truth.json").write_text(text + "\n", encoding="utf-8", newline="\n")


if __name__ == "__main__":
    write(*build())
