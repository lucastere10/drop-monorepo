"""Numbers inside a text.

The contract marks a number as {{finding_id#fact_id}}. Finding ids are long, so the AI sees and
writes {{F1.cut}} instead. Nobody types the number itself.
"""

from __future__ import annotations

import re
from datetime import date

from core.services.findings import words

MARK = re.compile(r"\{\{([^{}#]+)#([a-z][a-z0-9_]*)\}\}")
_SHORT = re.compile(r"\{\{\s*([A-Z]\d+)\s*[.#]\s*([a-z][a-z0-9_]*)\s*\}\}")
_DECIMALS = {"integer": 0, "decimal": 2, "percent": 1, "currency": 2}


def show(value: float | str, format: str) -> str:
    """The value as the person reads it. apps/web/components/report/facts.ts does the same."""
    if isinstance(value, str):
        if format != "date":
            return value
        return date.fromisoformat(value[:10]).strftime("%d/%m/%Y")
    digits = 0 if format == "currency" and abs(value) >= 1000 else _DECIMALS.get(format, 2)
    text = f"{value:,.{digits}f}"
    if format == "currency":
        sign = "-" if text.startswith("-") else ""
        return f"{sign}R$ {words.swap_marks(text.lstrip('-'))}"
    text = words.swap_marks(text.rstrip("0").rstrip(".") if "." in text else text)
    return f"{text}%" if format == "percent" else text


class Aliases:
    """Short names for findings, in the order they were given: F1, F2..."""

    def __init__(self, findings: list[dict] = ()):
        self.by_alias: dict[str, dict] = {}
        self._alias: dict[str, str] = {}
        for finding in findings:
            self.add(finding)

    def add(self, finding: dict) -> str:
        known = self._alias.get(finding["id"])
        alias = known or f"F{len(self.by_alias) + 1}"
        self.by_alias[alias] = finding
        self._alias[finding["id"]] = alias
        return alias

    def of(self, finding_id: str) -> str | None:
        return self._alias.get(finding_id)

    def get(self, alias: str) -> dict | None:
        return self.by_alias.get(str(alias).strip().strip("{}"))

    def expand(self, text: str) -> str:
        """From what the AI writes to what the contract stores."""

        def long(match: re.Match) -> str:
            finding = self.by_alias.get(match[1])
            return f"{{{{{finding['id']}#{match[2]}}}}}" if finding else match[0]

        return _SHORT.sub(long, text)

    def shorten(self, text: str) -> str:
        text = MARK.sub(
            lambda m: f"{{{{{self._alias[m[1]]}.{m[2]}}}}}" if m[1] in self._alias else m[0], text
        )
        # "{{finding#...}}" stands for all the marks of a finding, in the message of a problem.
        return re.sub(
            r"\{\{([^{}#]+)#\.\.\.\}\}", lambda m: self._alias.get(m[1], m[1]), text
        )


def facts_of(findings: list[dict]) -> dict[tuple[str, str], dict]:
    return {(f["id"], fact["id"]): fact for f in findings for fact in f["facts"]}


def fill(text: str, findings: list[dict]) -> str:
    facts = facts_of(findings)

    def value(match: re.Match) -> str:
        fact = facts.get((match[1], match[2]))
        return show(fact["value"], fact["format"]) if fact else match[0]

    return MARK.sub(value, text)


def needed(content: dict, findings: list[dict]) -> list[dict]:
    """What a report has to carry: the findings of its blocks, and any other a text cites."""
    texts = [content["headline"], content["summary"], *content["next_steps"]]
    for block in content["blocks"]:
        texts += [block["title"], block["text"]]
    used = {m[1] for text in texts for m in MARK.finditer(text)}
    used |= {block["finding_id"] for block in content["blocks"]}
    return [f for f in findings if f["id"] in used]


def prepare(finding: dict) -> dict:
    """A column called `vendas_2025` has a digit, and a text may only have digits in a fact."""
    labels = {side: finding["chart"][side]["label"] for side in "xy"}
    extra = [
        {"id": f"{side}_name", "label": "Nome da medida", "value": label, "format": "text"}
        for side, label in labels.items()
        if any(c.isdigit() for c in label)
    ]
    return {**finding, "facts": [*finding["facts"], *extra]} if extra else finding


_KINDS = {
    "threshold": "ponto de virada",
    "relation": "duas medidas que andam juntas",
    "category_cross": "cruzamento de categorias",
    "change_over_time": "mudança no tempo",
    "concentration": "concentração em poucos itens",
    "before_after": "antes e depois de uma data",
    "group_difference": "diferença entre grupos",
    "requested": "gráfico pedido pela pessoa",
}
_CAVEATS = {
    "small_sample": "poucas linhas: trate como indício",
    "many_empty_values": "muitos valores vazios",
    "not_a_cause": "andam juntos, mas não prova causa",
    "depends_on_quality_issue": "depende de dados com problema",
    "incomplete_period": "um dos períodos está incompleto: não diga que ele cresceu ou caiu",
}


def unit_of(fact: dict) -> str:
    """ "10" says little without "dias", and the mark only brings the number."""
    if fact["format"] not in ("integer", "decimal"):
        return ""
    return next((words.UNITS[t] for t in words.tokens(fact["label"]) if t in words.UNITS), "")


def describe(alias: str, finding: dict) -> dict:
    """A finding as the AI reads it."""
    out = {
        "achado": alias,
        "tipo": _KINDS[finding["kind"]],
        "colunas": [f"{c['table']}.{c['name']}" for c in finding["columns"]],
        "linhas": finding["n"],
        "forca": finding["strength"],
        "fatos": [
            {
                "marca": f"{{{{{alias}.{fact['id']}}}}}",
                "o_que_e": fact["label"],
                "valor": show(fact["value"], fact["format"]),
                **({"unidade": unit} if (unit := unit_of(fact)) else {}),
            }
            for fact in finding["facts"]
        ],
    }
    if finding.get("scope"):
        out["somente"] = f"{finding['scope']['label']}: {finding['scope']['value']}"
    if finding["caveats"]:
        out["cuidados"] = [_CAVEATS[c] for c in finding["caveats"]]
    return out
