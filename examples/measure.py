"""Measure Drop against what is known, and write the numbers of the page /resultados.

    uv run --directory apps/api python ../../examples/measure.py            all parts
    uv run --directory apps/api python ../../examples/measure.py patterns chance
    uv run --directory apps/api python ../../examples/measure.py --ask "Sul"

`reports`, `questions` and `changes` call the real AI with the keys of `.env`, about US$ 0.25 in all.
`--ask` runs the questions and changes with that text and only prints them. The page is not edited by
hand: each part replaces its own piece of apps/web/app/resultados/results.json.
"""

from __future__ import annotations

import argparse
import json
import logging
import os
import re
import subprocess
import sys
import tempfile
import time
import unicodedata
from datetime import date
from io import StringIO
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
WEB = ROOT / "apps/web"
RESULTS = WEB / "app/resultados/results.json"
sys.path[:0] = [str(ROOT / "apps/api"), str(ROOT / "examples")]
os.environ.setdefault("DJANGO_SETTINGS_MODULE", "setup.settings.test")

import django

django.setup()

import pandas as pd
import questions as known
from core.services.findings import analyze, engine, stats
from core.services.report import numbers
from core.services.report.chat import Agent
from core.services.report.compose import compose
from core.services.report.facts import fill
from core.services.report.overview import overview
from core.services.report.service import with_facts
from core.services.report.tables import describe_tables
from django.conf import settings
from tests import support_desk
from tests.masked import SAMPLES, masked_vaga_lume
from tests.test_contracts import check as follows_contract
from tests.test_findings import shuffled
from workers.services.llm_factory import get_llm_client

SHOP, DESK = "Loja de luminárias", "Central de atendimento"
# Dollars per million tokens of gpt-5.6-luna, in and out.
PRICE = (0.20, 1.20)
ROUNDS = 20
REPORTS = 5


class Company:
    """Its tables, and what the chat needs besides them."""

    def __init__(self, tables: dict[str, pd.DataFrame], manifest: dict | None):
        self.tables, self.manifest = tables, manifest
        self.analysis = analyze(tables, manifest)
        written = compose(None, self.analysis.findings, self.analysis.quality, []).content
        self.content = with_facts(written, self.analysis, overview(tables, manifest))
        self.candidates = {
            "findings": self.analysis.findings,
            **describe_tables(tables, manifest),
        }


def companies() -> dict[str, Company]:
    sent = masked_vaga_lume()
    manifest = {"version": 1, "tables": [entry for entry, _ in sent]}
    shop = {}
    for entry, text in sent:
        df = pd.read_csv(StringIO(text))
        for column in entry["columns"]:
            if column["type"] == "date":
                df[column["name"]] = pd.to_datetime(df[column["name"]])
        shop[entry["id"]] = df
    return {SHOP: Company(shop, manifest), DESK: Company(support_desk.build(), None)}


class Meter:
    """The AI, counting what it costs."""

    def __init__(self):
        self.llm, self.cost, self.calls = get_llm_client(), 0.0, 0
        self.models: set[str] = set()

    def complete(self, request):
        result = self.llm.complete(request)
        self.calls += 1
        self.models.add(result["model"])
        self.cost += result.get("input_tokens", 0) * PRICE[0] / 1e6
        self.cost += result.get("output_tokens", 0) * PRICE[1] / 1e6
        return result


# --- without the AI ---------------------------------------------------------------------------------


def patterns(all_companies: dict[str, Company]) -> list[dict]:
    """What was planted in the two companies, and whether it was found with the right numbers."""
    truth = json.loads((ROOT / "examples/vaga-lume/truth.json").read_text("utf-8"))
    want = {f["kind"]: f["expect"] for f in truth["findings"]}
    cut, top, fall = want["threshold"], want["concentration"], want["change_over_time"]
    cross, more = want["category_cross"], want["relation"]
    faster, north = want["before_after"], want["group_difference"]
    planted = [
        (SHOP, "threshold:pedidos.dias_entrega>pedidos.nota",
         "A nota cai quando a entrega passa de 10 dias",
         {"cut": cut["last_good_day"], "until": cut["mean_until"], "after": cut["mean_after"]}),
        (SHOP, "concentration:produtos.sku>receita",
         "Oito dos 40 produtos trazem mais da metade da receita",
         {"top": top["top_items"], "total": top["of_items"], "share": top["revenue_share_pct"]}),
        (SHOP, "change_over_time:pedidos.data>pedidos.canal",
         "A loja física perde pedidos a partir de abril de 2026",
         {"group": fall["value"], "since": fall["from"], "before": fall["orders_per_month_before"],
          "after": fall["orders_per_month_after"]}),
        (SHOP, "category_cross:clientes.regiao>produtos.categoria",
         "O Nordeste prefere luminárias externas",
         {"group": cross["pair"][0], "category": cross["pair"][1], "share": cross["share_pct"]}),
        (SHOP, "relation:itens.desconto_pct>itens.quantidade",
         "Com mais desconto, o cliente leva mais unidades",
         {"mean_low": more["mean_units_no_discount"], "mean_high": more["mean_units_20pct"]}),
        (SHOP, "before_after:pedidos.data>pedidos.dias_entrega:clientes.regiao",
         "A entrega no Sul fica mais rápida a partir de junho de 2026",
         {"group": faster["group"], "since": faster["from"], "before": faster["mean_before"],
          "after": faster["mean_after"]}),
        (SHOP, "group_difference:clientes.regiao>pedidos.dias_entrega",
         "O Norte espera mais pela entrega",
         {"group": north["group"], "mean": north["mean"], "elsewhere": north["mean_elsewhere"]}),
        (DESK, "threshold:tickets.waitminutes>tickets.csat",
         "A nota cai quando a espera passa de 37,5 minutos", {"cut": support_desk.SLOW_MINUTES}),
        (DESK, "change_over_time:tickets.openedat>tickets.channel",
         "O chat cresce a partir de julho de 2025",
         {"group": "chat", "since": support_desk.CHAT_OPENS.isoformat()}),
        (DESK, "before_after:tickets.openedat>tickets.replies:agents.squad",
         "O turno da noite passa a resolver com menos respostas em agosto de 2025",
         {"group": "Night", "since": support_desk.NEW_TOOL.isoformat()}),
        (DESK, "category_cross:companies.segment>tickets.topic",
         "Empresas grandes perguntam mais sobre integração",
         {"group": "Enterprise", "category": "integration"}),
        (DESK, "group_difference:companies.country>tickets.firstreplyminutes",
         "O Peru espera mais pela primeira resposta", {"group": support_desk.FAR_COUNTRY}),
        (DESK, "relation:agents.seniorityyears>tickets.handlingminutes",
         "Agentes experientes resolvem mais rápido", {"direction": "diminui"}),
        (DESK, "concentration:companies.id>invoices.total_amount",
         "Poucas empresas trazem a maior parte do faturamento", {}),
    ]
    out = []
    for company, id, text, numbers_wanted in planted:
        found = next((f for f in all_companies[company].analysis.findings if f["id"] == id), None)
        facts = {fact["id"]: fact["value"] for fact in found["facts"]} if found else {}
        ok = found is not None and all(facts.get(k) == v for k, v in numbers_wanted.items())
        out.append({"company": company, "text": text, "found": ok})
    return out


def errors(all_companies: dict[str, Company]) -> list[dict]:
    """The mistakes planted in the tables, and how many rows with them were found."""
    truth = json.loads((ROOT / "examples/vaga-lume/truth.json").read_text("utf-8"))
    wrong = truth["errors"]
    planted = [
        (SHOP, "missing_match", "pedidos.id_pedido", "Pedidos sem pagamento",
         len(wrong["orders_without_payment"])),
        (SHOP, "missing_match", "pedidos.id_cliente", "Pedidos de clientes sem cadastro",
         len(wrong["orders_with_unknown_client"])),
        (SHOP, "duplicate", "pagamentos.id_pedido", "Pedidos pagos duas vezes",
         len(wrong["orders_paid_twice"])),
        (SHOP, "value_mismatch", "pagamentos.valor", "Pagamentos com valor errado",
         len(wrong["payments_with_wrong_value"])),
        (SHOP, "duplicate", "clientes.cpf", "Clientes cadastrados duas vezes",
         len(wrong["clients_registered_twice"])),
        (SHOP, "empty_values", "pedidos.nota", "Pedidos sem nota", truth["empty_ratings"]),
        (SHOP, "different_spelling", "clientes.cidade", "Cidades escritas de outra forma", 40),
        (DESK, "missing_match", "tickets.companyId", "Chamados de empresas sem cadastro", 14),
        (DESK, "empty_values", "tickets.companyId", "Chamados sem empresa", 31),
        (DESK, "different_spelling", "companies.country", "Países escritos de outra forma", 12),
        (DESK, "value_mismatch", "invoices.total amount", "Faturas com total errado", 7),
    ]
    return [
        {
            "company": company,
            "text": text,
            "planted": count,
            "found": sum(
                q["count"]
                for q in all_companies[company].analysis.quality
                if q["code"] == code and q["columns"][0] == column
            ),
        }
        for company, code, column, text, count in planted
    ]


def chance(all_companies: dict[str, Company]) -> dict:
    """Every column shuffled on its own: whatever is found is false."""
    out = {"rounds": 0, "tests": 0, "false": 0, "false_without_correction": 0}
    for company in all_companies.values():
        for seed in range(ROUNDS):
            tables = shuffled(company.tables, 1000 + seed, redraw_links=True)
            result = analyze(tables, company.manifest)
            # As most tools do: 5% for each test, no matter how many were tried.
            with patch.object(engine, "ALPHA", 0.05), patch.object(
                stats, "adjust", lambda values, n: pd.Series(values, dtype=float).to_numpy()
            ):
                naive = analyze(tables, company.manifest)
            out["rounds"] += 1
            out["tests"] += result.tests
            out["false"] += len(result.findings)
            out["false_without_correction"] += len(naive.findings)
        print(f"  {out}", flush=True)
    return out


def protection(_: dict[str, Company]) -> dict:
    """The code of the browser masks the files, and another program looks for people in the bytes."""
    people = pd.read_csv(SAMPLES / "clientes.csv", sep=";", dtype=str)
    with tempfile.TemporaryDirectory() as folder:
        sent_to = Path(folder) / "sent"
        subprocess.run(
            "pnpm exec vitest run lib/protection/vaga-lume.test.ts",
            cwd=WEB, shell=True, check=True, capture_output=True,
            env={**os.environ, "SAVE_SENT": str(sent_to)},
        )
        body = sent_to.read_text("utf-8")

    def plain(text: str) -> str:
        text = unicodedata.normalize("NFD", text)
        return "".join(c for c in text if not unicodedata.combining(c)).lower()

    values = people[["nome", "cpf", "email", "telefone"]].to_numpy().ravel()

    def seen_in(text: str) -> int:
        words, digits = plain(text), re.sub(r"[.\-() ]", "", text)
        alone = [re.sub(r"\D", "", v) for v in values]
        return sum(
            plain(v) in words or (len(d) >= 10 and d in digits)
            for v, d in zip(values, alone, strict=True)
        )

    # The same search finds everyone in the original file, or it would prove nothing.
    assert seen_in((SAMPLES / "clientes.csv").read_text("utf-8")) == len(values)
    return {"values": len(values), "leaked": seen_in(body), "bytes": len(body.encode())}


# --- with the AI ------------------------------------------------------------------------------------


class _Refusals(logging.Handler):
    """Counts the passages that the check sent back to the AI."""

    def __init__(self):
        super().__init__()
        self.count = 0

    def emit(self, record):
        fields = getattr(record, "fields", {})
        if fields.get("event") == "report.draft":
            self.count += fields["problems"]


def reports(all_companies: dict[str, Company]) -> list[dict]:
    out = []
    writer = logging.getLogger("core.services.report.compose")
    for name, company in all_companies.items():
        tables = [{"nome": t, "linhas": len(df)} for t, df in company.tables.items()]
        for _ in range(REPORTS):
            meter, refusals, started = Meter(), _Refusals(), time.monotonic()
            writer.addHandler(refusals)
            made = compose(meter, company.analysis.findings, company.analysis.quality, tables)
            writer.removeHandler(refusals)
            seconds = time.monotonic() - started
            follows_contract("report", made.content)
            # The check again, from the outside: the text that a person reads against the facts.
            content, facts = made.content, numbers.Known()
            kinds = {}
            for finding in content["findings"]:
                for fact in finding["facts"]:
                    facts.add(fact["value"])
                    kinds["{{" + f"{finding['id']}#{fact['id']}" + "}}"] = fact["format"]
            parts = [content["headline"], content["summary"]]
            parts += [b[k] for b in content["blocks"] for k in ("title", "text")]
            marks = re.findall(r"\{\{.+?\}\}", "\n".join(parts))
            text = fill("\n".join(parts), content["findings"])
            out.append(
                {
                    "company": name,
                    "headline": fill(content["headline"], content["findings"]),
                    "by_ai": made.by_ai,
                    "drafts": meter.calls,
                    "refused": refusals.count,
                    # The others put in the name of a region or of a product.
                    "numbers": sum(kinds[mark] != "text" for mark in marks),
                    "unexplained": len(numbers.unknown(text, facts)),
                    "seconds": round(seconds, 1),
                    "cost": round(meter.cost, 5),
                }
            )
            print(f"  {out[-1]}", flush=True)
    return out


def ask(all_companies: dict[str, Company], only: str = "") -> list[dict]:
    """Each question once, with no conversation before it."""
    shop, desk = (all_companies[c].tables for c in (SHOP, DESK))
    sets = [
        (SHOP, False, known.shop_tuned(shop)),
        (SHOP, True, known.shop_new(shop)),
        (DESK, True, known.desk_new(desk)),
    ]
    out = []
    for name, new, pairs in sets:
        company = all_companies[name]
        for question, expected in pairs:
            if only.lower() not in question.lower():
                continue
            meter, started = Meter(), time.monotonic()
            answer = Agent(
                meter, company.content, company.candidates, company.tables, company.manifest
            ).answer(question, [])
            ok = all(known.right(answer.text, e) for e in expected) and not answer.unchecked
            out.append(
                {
                    "company": name,
                    "new": new,
                    "question": question,
                    "expected": known.show(expected),
                    "answer": answer.text,
                    "right": ok,
                    "seconds": round(time.monotonic() - started, 1),
                    "cost": round(meter.cost, 5),
                }
            )
            print(f"  {'certo ' if ok else 'ERRADO'} {question}", flush=True)
            if only or not ok:
                print(f"         {' '.join(answer.text.split())}\n         esperado: {out[-1]['expected']}")
                print(f"         sem origem: {answer.unchecked}")
                for query in answer.queries:
                    print(f"         {' '.join(query['sql'].split())}")
    return out


def change(all_companies: dict[str, Company], only: str = "") -> list[dict]:
    """Each request once, always from the same report."""
    out = []
    for name, new, pairs in (
        (SHOP, False, known.shop_changes_tuned()),
        (SHOP, True, known.shop_changes_new()),
        (DESK, True, known.desk_changes_new()),
    ):
        company = all_companies[name]
        for request, holds in pairs:
            if only.lower() not in request.lower():
                continue
            meter, started = Meter(), time.monotonic()
            answer = Agent(
                meter, company.content, company.candidates, company.tables, company.manifest
            ).answer(request, [])
            ok = answer.content is not None and holds(company.content, answer.content)
            if answer.content is not None:
                follows_contract("report", answer.content)
            out.append(
                {
                    "company": name,
                    "new": new,
                    "question": request,
                    "answer": answer.text,
                    "right": ok,
                    "seconds": round(time.monotonic() - started, 1),
                    "cost": round(meter.cost, 5),
                }
            )
            print(f"  {'certo ' if ok else 'ERRADO'} {request}", flush=True)
            if only or not ok:
                print(f"         {' '.join(answer.text.split())}")
                for block in (answer.content or {}).get("blocks", []):
                    title = fill(block["title"], answer.content["findings"])
                    print(f"         - {title} | {fill(block['text'], answer.content['findings'])}")
    return out


PARTS = {
    "patterns": patterns,
    "errors": errors,
    "chance": chance,
    "protection": protection,
    "reports": reports,
    "questions": ask,
    "changes": change,
}


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("parts", nargs="*", choices=[*PARTS, []])
    parser.add_argument("--ask", default="")
    args = parser.parse_args()
    logging.getLogger().handlers.clear()
    logging.getLogger().addHandler(logging.NullHandler())
    data = companies()
    if args.ask:
        ask(data, args.ask)
        change(data, args.ask)
        return
    for part in args.parts or PARTS:
        print(part, flush=True)
        measured = PARTS[part](data)
        # Read again: another run may have written a different part meanwhile.
        results = json.loads(RESULTS.read_text("utf-8")) if RESULTS.exists() else {}
        results[part] = measured
        results["measured_on"] = date.today().isoformat()  # noqa: DTZ011
        results["model"] = settings.LLM_CONFIG["uses"]["report_chat"]["model"]
        RESULTS.parent.mkdir(exist_ok=True)
        RESULTS.write_text(json.dumps(results, ensure_ascii=False, indent=1) + "\n", "utf-8")


if __name__ == "__main__":
    main()
