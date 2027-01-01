"""What a text of the report may not have. Each problem is a sentence the AI can act on."""

from __future__ import annotations

import re

from core.services.findings import words
from core.services.report.facts import MARK, facts_of, show

LIMITS = {"headline": 90, "summary": 400, "title": 90, "text": 480, "step": 180}

_NUMBER_WORDS = re.compile(
    r"\b(dois|duas|tres|quatro|cinco|seis|sete|oito|nove|dez|onze|doze|treze|quatorze|catorze|"
    r"quinze|dezesseis|dezessete|dezoito|dezenove|vinte|trinta|quarenta|cinquenta|sessenta|"
    r"setenta|oitenta|noventa|cem|cento|duzent[oa]s|trezent[oa]s|quinhent[oa]s|mil|milhao|milhoes|"
    r"metade|dobro|triplo|terco)\b"
)
_COLUMN_NAME = re.compile(r"\b[a-z0-9]+(?:_[a-z0-9]+)+\b")
_FROM_TO = re.compile(r"\bde (?:\w+ ){0,2}?§(\d+)§(?: [^\s§.]+){0,4}? para §(\d+)§")
_UP = re.compile(r"\b(sob\w+|subi\w+|sobe\w*|aument\w+|cresc\w+|dobr\w+)\b")
_DOWN = re.compile(r"\b(cai\w*|caem|diminu\w+|reduz\w+|queda|despenc\w+|encolh\w+|derrub\w+)\b")


# "Discount raises the sales". The same verb without an object, or in the past, tells what happened.
_CAUSE = re.compile(
    r"\b((?:causam?|provocam?|geram?|derrubam?|reduzem?|aumentam?|elevam?|diminuem?|melhoram?|"
    r"pioram?|prejudicam?|impulsionam?|afetam?|impactam?) (?:[oa]s?|n[oa]s?))\b"
    r"|\b(por causa d\w+|lev(?:a|am) a|faz(?:em)? (?:cair|subir|crescer|aumentar|diminuir))\b"
)


def tidy(text: str, findings: list[dict]) -> str:
    """Small slips that need no second try: a unit the fact already has, and bold marks."""
    facts = facts_of(findings)
    text = re.sub(r"\s+", " ", str(text)).replace("**", "").strip()

    def unit(match: re.Match) -> str:
        fact = facts.get((match["id"], match["fact"]))
        kept = match["mark"]
        if fact and isinstance(fact["value"], str):
            return match[0]
        before, after = match["before"] or "", match["after"] or ""
        if fact and fact["format"] == "currency":
            before = ""
        if fact and fact["format"] == "percent":
            after = ""
        return f"{before}{kept}{after}"

    return re.sub(
        r"(?P<before>R\$ ?)?(?P<mark>\{\{(?P<id>[^{}#]+)#(?P<fact>[a-z][a-z0-9_]*)\}\})(?P<after> ?%)?",
        unit,
        text,
    )


def problems(
    text: str, findings: list[dict], part: str, own: str | None = None
) -> list[str]:
    """`text` with the marks of the contract. An empty list means it may be shown.

    `own` is the finding of a block: its text has to be about the chart beside it.
    """
    facts = facts_of(findings)
    cited = [(m[1], m[2]) for m in MARK.finditer(text)]
    out = [f"A marca {{{{{i}#{f}}}}} não existe." for i, f in cited if (i, f) not in facts]
    if own and (strange := sorted({i for i, f in cited if (i, f) in facts and i != own})):
        marks = ", ".join(f"{{{{{i}#...}}}}" for i in strange)
        out.append(f"O texto cita {marks}, mas o gráfico deste bloco é de outro achado.")
    bare = MARK.sub(" ", text)
    if not text.strip():
        out.append("O texto está vazio.")
    if "{" in bare or "}" in bare:
        out.append("Há uma marca mal escrita. O formato é {{F1.fato}}, com marcas da lista.")
        bare = re.sub(r"[{}]", " ", bare)
    if found := re.findall(r"\d+(?:[.,]\d+)*", bare):
        out.append(f"Número digitado: {', '.join(found)}. Use a marca do fato, ou tire o número.")
    if found := _NUMBER_WORDS.findall(words.plain(bare)):
        out.append(
            f"Número por extenso: {', '.join(found)}. Use a marca do fato, ou diga sem o número."
        )
    if found := _COLUMN_NAME.findall(bare):
        out.append(f"Nome técnico de coluna: {', '.join(found)}. Escreva em linguagem comum.")
    if found := [a or b for a, b in _CAUSE.findall(words.plain(MARK.sub("x", text)))]:
        out.append(
            f"A frase afirma causa: {', '.join(found)}. Os dados só mostram o que acontece junto."
        )
    size = len(MARK.sub(lambda m: _shown(facts, m), text))
    if size > LIMITS[part]:
        out.append(f"Texto longo: {size} caracteres, e o limite é {LIMITS[part]}.")
    return out + _wrong_way(text, facts)


def _shown(facts: dict, match: re.Match) -> str:
    fact = facts.get((match[1], match[2]))
    return show(fact["value"], fact["format"]) if fact else match[0]


def _wrong_way(text: str, facts: dict) -> list[str]:
    """"Cai de 4 para 9": the numbers are right and the sentence is wrong."""
    values: list[float | None] = []

    def note(match: re.Match) -> str:
        value = facts.get((match[1], match[2]), {}).get("value")
        values.append(value if isinstance(value, (int, float)) else None)
        return f"§{len(values) - 1}§"

    out = []
    for sentence in re.split(r"(?<=[.!?;]) ", words.plain(MARK.sub(note, text))):
        up, down = bool(_UP.search(sentence)), bool(_DOWN.search(sentence))
        if up == down:
            continue
        for match in _FROM_TO.finditer(sentence):
            first, last = values[int(match[1])], values[int(match[2])]
            if first is None or last is None or first == last:
                continue
            if up != (last > first):
                said, real = ("sobe", "cai") if up else ("cai", "sobe")
                out.append(f"A frase diz que o valor {said}, mas ele {real}. Corrija o sentido.")
    return out
