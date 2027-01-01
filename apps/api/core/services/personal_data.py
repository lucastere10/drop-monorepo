"""CPF, CNPJ and e-mail inside a text. The second barrier of a protected upload.

The browser masks with the same rules, in apps/web/lib/protection/patterns.ts: change both
together. Both are tested with tests/personal_data_cases.json.
"""

from __future__ import annotations

import re

# "(?<!\d\.)" and "(?!\.\d)" leave the digits of a decimal number alone.
_START = r"(?<![0-9])(?<![0-9]\.)"
_END = r"(?![0-9])(?!\.[0-9])"
_CPF = re.compile(rf"{_START}[0-9]{{3}}[. ]?[0-9]{{3}}[. ]?[0-9]{{3}}[-/. ]?[0-9]{{2}}{_END}")
# Since July 2026 the first 12 characters of a CNPJ may be letters. Without punctuation, only
# capital letters count, or the end of any sentence could match.
_CNPJ = re.compile(
    rf"{_START}[0-9]{{2}}[. ]?[0-9]{{3}}[. ]?[0-9]{{3}}[/ ]?[0-9]{{4}}[- ]?[0-9]{{2}}{_END}"
    r"|(?<![0-9A-Za-z])[0-9A-Za-z]{2}\.[0-9A-Za-z]{3}\.[0-9A-Za-z]{3}/[0-9A-Za-z]{4}-[0-9]{2}(?![0-9])"
    r"|(?<![0-9A-Za-z])[0-9A-Z]{12}[0-9]{2}(?![0-9A-Za-z])(?!\.[0-9])"
)
# The sizes keep a long text without "@" from taking quadratic time.
_EMAIL = re.compile(r"[\w.%+'-]{1,64}@(?:(?:[^\W_]|-){1,63}\.){1,8}[^\W\d_]{2,24}")


def _check_digit(values: list[int], weights: range | tuple[int, ...]) -> int:
    rest = sum(v * w for v, w in zip(values, weights, strict=True)) % 11
    return 0 if rest < 2 else 11 - rest


def is_cpf(digits: str) -> bool:
    if len(digits) != 11 or len(set(digits)) == 1:
        return False
    d = [int(c) for c in digits]
    return (
        _check_digit(d[:9], range(10, 1, -1)) == d[9]
        and _check_digit(d[:10], range(11, 1, -1)) == d[10]
    )


_CNPJ_WEIGHTS = (6, 5, 4, 3, 2, 9, 8, 7, 6, 5, 4, 3, 2)


def is_cnpj(text: str) -> bool:
    if len(text) != 14 or len(set(text)) == 1:
        return False
    d = [ord(c) - 48 for c in text]
    return (
        _check_digit(d[:12], _CNPJ_WEIGHTS[1:]) == d[12]
        and _check_digit(d[:13], _CNPJ_WEIGHTS) == d[13]
    )


def find_personal_data(text: str) -> str | None:
    """The kind of the first CPF, CNPJ or e-mail found. Never the value, so it cannot leak."""
    if "@" in text and _EMAIL.search(text):
        return "email"
    for match in _CPF.finditer(text):
        if is_cpf(re.sub(r"[^0-9]", "", match[0])):
            return "cpf"
    for match in _CNPJ.finditer(text):
        document = re.sub(r"[^0-9A-Za-z]", "", match[0]).upper()
        # Systems that share one field for both pad a CPF with zeros.
        if document.startswith("000") and is_cpf(document[3:]):
            return "cpf"
        if is_cnpj(document):
            return "cnpj"
    return None
