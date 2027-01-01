"""Whether each number of a chat answer came from somewhere. An answer, unlike a report, is free
text, so here the numbers are compared instead of being put in by code."""

from __future__ import annotations

import re
from collections.abc import Iterable
from typing import Any

from core.services.findings import words

_DATE = re.compile(r"\b(\d{1,2})/(\d{1,2})/(\d{4})\b|\b(\d{4})-(\d{2})-(\d{2})\b")
# The numbers of a list: "1. Sul", "2) Norte".
_LIST = re.compile(r"^\s*\d{1,2}[.)]\s", re.MULTILINE)
# A code is a name, not an amount: "Pessoa 0012", "P00031", "VL-003".
_CODE = re.compile(r"\b(?:Pessoa|CPF|CNPJ|E-mail|Telefone) \d{4,}\b|\b(?=\w*[A-Za-z])[\w-]*\d[\w-]*\b")
_NUMBER = re.compile(
    r"(?<![\w.,])-?\d{1,3}(?:\.\d{3})+(?:,\d+)?(?!\w)|(?<![\w.,])-?\d+(?:,\d+)?(?!\w)"
)
_SCALE = {"mil": 1e3, "milhao": 1e6, "milhoes": 1e6, "mi": 1e6, "bilhao": 1e9, "bilhoes": 1e9}
_AFTER = re.compile(r"\s*([a-z]+)")


class Known:
    """Every number the answer may use."""

    def __init__(self) -> None:
        self.values: set[float] = set()
        self.dates: set[str] = set()

    def add(self, *values: Any) -> None:
        for value in values:
            if isinstance(value, bool) or value is None:
                continue
            if isinstance(value, (int, float)):
                self.values.add(float(value))
            elif isinstance(value, str):
                self.add_text(value)

    def add_rows(self, rows: Iterable[Iterable[Any]]) -> None:
        for row in rows:
            self.add(*row)

    def add_text(self, text: str) -> None:
        for match in _DATE.finditer(text):
            iso = _iso(match)
            self.dates.add(iso)
            self.values |= {float(iso[:4]), float(iso[5:7]), float(iso[8:])}
        for match in re.finditer(r"\d+(?:[.,]\d+)*", text):
            raw = match[0]
            # "1.234,5" and "1234.5": in SQL and in Portuguese the same digits differ.
            for form in {raw, raw.replace(".", "").replace(",", ".")}:
                try:
                    self.values.add(float(form))
                except ValueError:
                    continue

    def has(self, value: float, decimals: int, scale: float, percent: bool) -> bool:
        half = 0.5 * 10**-decimals * scale + 1e-9 * abs(value)
        near = value * scale
        if any(abs(abs(v) - abs(near)) <= half for v in self.values):
            return True
        # 0.563 in the query is 56,3% in the sentence.
        return percent and any(abs(abs(v) * 100 - abs(near)) <= half for v in self.values)


def unknown(answer: str, known: Known) -> list[str]:
    """The numbers of the answer that nothing explains, as they were written."""
    out = [
        m[0]
        for m in _DATE.finditer(answer)
        if _iso(m) not in known.dates and float(_iso(m)[:4]) not in known.values
    ]
    text = _CODE.sub(" ", _DATE.sub(" ", _LIST.sub("", answer)))
    for match in _NUMBER.finditer(text):
        raw = match[0]
        value = float(raw.replace(".", "").replace(",", "."))
        decimals = len(raw.split(",")[1]) if "," in raw else 0
        after = text[match.end() :]
        word = _AFTER.match(words.plain(after[:12]))
        scale = _SCALE.get(word[1], 1.0) if word else 1.0
        if not known.has(value, decimals, scale, after.lstrip().startswith("%")):
            out.append(raw)
    return list(dict.fromkeys(out))


def _iso(match: re.Match) -> str:
    if match[4]:
        return f"{match[4]}-{match[5]}-{match[6]}"
    return f"{match[3]}-{int(match[2]):02d}-{int(match[1]):02d}"
