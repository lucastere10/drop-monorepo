"""Plain sentences for each kind of finding.

They take the place of a text the AI did not get right, and of the whole report when no AI answers.
"""

from __future__ import annotations

from collections import Counter

from core.services.findings import words
from core.services.report.facts import unit_of

NOTHING = {
    "headline": "Nenhum padrão forte apareceu nestes dados",
    "summary": (
        "O Drop cruzou as colunas dos arquivos e não achou nada forte o bastante para afirmar. "
        "Isso costuma acontecer com poucas linhas ou com poucas colunas para comparar."
    ),
}
SUMMARY = (
    "O Drop cruzou as colunas dos arquivos, descartou o que poderia ser coincidência e separou "
    "os padrões mais fortes."
)


def pick(findings: list[dict], most: int = 5) -> list[dict]:
    """The strongest, without letting one kind take the whole report."""
    seen: Counter = Counter()
    out = []
    for finding in findings:
        seen[finding["kind"]] += 1
        if seen[finding["kind"]] <= 2 and len(out) < most:
            out.append(finding)
    return out


def block(finding: dict) -> tuple[str, str]:
    """Title and text, with the marks of the contract."""
    facts = {fact["id"]: fact for fact in finding["facts"]}
    x, y = (_name(finding, side) for side in "xy")

    def f(id: str) -> str:
        unit = unit_of(facts[id]) if id in facts else ""
        return f"{{{{{finding['id']}#{id}}}}}{unit and ' ' + unit}"

    kind = finding["kind"]
    if kind == "threshold":
        return (
            f"{_cap(y)} muda depois de certo ponto de {x}",
            f"Até {f('cut')}, a média é {f('until')}. Acima disso, é {f('after')}.",
        )
    if kind == "relation":
        return (
            f"{_cap(x)} e {y} andam juntos",
            f"Na ponta mais baixa de {x}, a média de {y} é {f('mean_low')}. Na mais alta, é "
            + f("mean_high")
            + ".",
        )
    if kind == "category_cross":
        return (
            f"{f('group')} se destaca em {f('category')}",
            f"Em {f('group')}, {f('share')} é {f('category')}. No restante, {f('elsewhere')}.",
        )
    if kind == "change_over_time":
        who = f"{f('group')}: " if "group" in facts else ""
        when = f"Desde {f('since')}" if "since" in facts else "No fim do período"
        return (
            f"{_cap(y) if not who else who + 'mudança'} ao longo do tempo",
            f"{who}a média por período era {f('before')}. {when}, é {f('after')}.",
        )
    if kind == "concentration":
        return (
            f"Poucos itens concentram {y}",
            f"{f('top')} de {f('total')} respondem por {f('share')} do total.",
        )
    if kind == "before_after":
        return (
            f"{f('group')} mudou mais do que o restante",
            f"Em {f('group')}, a média era {f('before')}. Desde {f('since')}, é {f('after')}.",
        )
    if kind == "group_difference":
        return (
            f"{f('group')} é diferente do restante",
            f"Em {f('group')}, a média é {f('mean')}. No restante, é {f('elsewhere')}.",
        )
    return f"{_cap(y)} por {x}", "Gráfico feito a pedido, a partir dos dados enviados."


def next_steps(quality: list[dict], blocks: list[dict]) -> list[str]:
    steps = []
    if blocks:
        steps.append("Levar o primeiro achado a quem conhece a operação e perguntar o porquê.")
    if quality:
        steps.append("Conferir as ressalvas sobre os dados antes de decidir com eles.")
    return steps


def _name(finding: dict, side: str) -> str:
    label = finding["chart"][side]["label"]
    if any(c.isdigit() for c in label):
        return f"{{{{{finding['id']}#{side}_name}}}}"
    return words.inline(label.replace("_", " "))


def _cap(text: str) -> str:
    return text if text.startswith("{") else text[:1].upper() + text[1:]
