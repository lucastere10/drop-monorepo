"""The grade of the data, and why. It follows the worst problem: an average hides 37 orders without
payment among 4.000, because the rest is 99% right."""

from __future__ import annotations

from core.services.findings import words
from core.services.findings.quality import Checks, Doubt, Issue

MAX_PASSED = 8
_LEAD = {
    "B": "Poucos problemas.",
    "C": "Dá para usar, com cuidado.",
    "D": "Confira antes de decidir.",
    "E": "Corrija antes de usar os totais.",
}


def health(checks: Checks) -> dict:
    worst = max([*checks.issues, *checks.doubts], key=_weight, default=None)
    grade = "ABCDE"[worst.level if worst else 0]
    return {
        "grade": grade,
        "reason": _reason(grade, worst, checks),
        "passed": [{"code": p.code, "message": p.message} for p in checks.passed[:MAX_PASSED]],
        "not_checked": [
            {"code": d.code, "message": words.clip(d.message, 200)}
            for d in sorted(checks.doubts, key=lambda d: -d.level)
        ],
    }


def _weight(item: Issue | Doubt) -> tuple:
    if isinstance(item, Doubt):
        return (item.level, 0, 0)
    return (item.level, 2 if item.effect == "total" else 1, item.share)


def _reason(grade: str, worst: Issue | Doubt | None, checks: Checks) -> str:
    if grade == "A":
        if not checks.passed:
            return "Estes dados têm pouco para conferir, e nada de errado apareceu."
        return "Nenhum problema nas verificações que se aplicam a estes dados."
    if isinstance(worst, Doubt):
        lead = "Quase tudo conferido." if grade == "B" else _LEAD[grade]
        return words.clip(f"{lead} Não deu para conferir {worst.what}.", 140)
    share = worst.share * 100
    shown = "menos de 0,1%" if share < 0.1 else f"{words.number(round(share, 1))}%"
    what = words.inline(worst.message)
    return f"{words.clip(f'{_LEAD[grade]} O que mais pesa: {what}', 120)} ({shown})."
