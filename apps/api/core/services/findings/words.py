"""What column names and values say, in Portuguese and English, and how to write them in pt-BR."""

from __future__ import annotations

import re
import unicodedata
from datetime import date


def _words(text: str) -> frozenset[str]:
    return frozenset(text.split())


ID_WORDS = _words(
    "id ids cod codigo code uuid guid sku ean cpf cnpj rg email mail telefone celular phone fone "
    "cep zip matricula protocolo chave key cnh placa"
)
# An identifier word that says nothing about which entity it identifies.
GENERIC_ID_WORDS = _words("id ids cod codigo code uuid guid chave key numero number num")
PLACE_WORDS = _words(
    "cidade city municipio uf estado state regiao region bairro distrito pais country provincia "
    "filial unidade_federativa"
)
COORDINATES = _words("lat latitude lon lng long longitude")
YEAR_WORDS = _words("ano year")

PERCENT_WORDS = _words("pct perc percent percentual porcentagem percentage taxa rate")
MONEY_WORDS = _words(
    "preco price valor value receita revenue faturamento custo cost salario salary amount lucro "
    "profit gasto despesa ticket mensalidade frete renda income venda vendas sales"
)
PRICE_WORDS = _words("preco price valor tarifa")
QUANTITY_WORDS = _words("quantidade qtd qtde quant quantity qty unidades units pecas")
DISCOUNT_WORDS = _words("desconto desc discount")
SUM_WORDS = (
    _words(
        "valor value total receita revenue faturamento venda vendas sales amount lucro profit gasto "
        "despesa consumo volume"
    )
    | QUANTITY_WORDS
)
# One of these makes a value a rate, which cannot be added up.
RATE_WORDS = _words(
    "unitario unit unitaria medio media average avg mean preco price tabela taxa rate"
)
# Words for what a business wants to explain, so they go on the vertical axis.
OUTCOME_WORDS = (
    _words(
        "nota avaliacao satisfacao rating score satisfaction nps resultado result desempenho "
        "performance pontuacao produtividade lucro profit margem receita revenue vendas sales "
        "faturamento cancelamentos reclamacoes complaints"
    )
    | QUANTITY_WORDS
)
LABEL_WORDS = _words("nome name produto product titulo title descricao description item")

UNITS = {
    "dias": "dias",
    "dia": "dias",
    "days": "dias",
    "horas": "horas",
    "hours": "horas",
    "minutos": "minutos",
    "minutes": "minutos",
    "min": "minutos",
    "meses": "meses",
    "months": "meses",
    "anos": "anos",
    "years": "anos",
    "semanas": "semanas",
    "weeks": "semanas",
    "km": "km",
    "kg": "kg",
}

_ACCENTS = {
    "preco": "preço",
    "precos": "preços",
    "regiao": "região",
    "codigo": "código",
    "numero": "número",
    "unitario": "unitário",
    "unitaria": "unitária",
    "medio": "médio",
    "media": "média",
    "mes": "mês",
    "salario": "salário",
    "funcionario": "funcionário",
    "funcionarios": "funcionários",
    "usuario": "usuário",
    "usuarios": "usuários",
    "servico": "serviço",
    "servicos": "serviços",
    "periodo": "período",
    "area": "área",
    "pais": "país",
    "municipio": "município",
    "experiencia": "experiência",
    "frequencia": "frequência",
    "distancia": "distância",
    "saude": "saúde",
    "horario": "horário",
    "veiculo": "veículo",
    "medico": "médico",
    "medicos": "médicos",
    "clinica": "clínica",
    "genero": "gênero",
    "nivel": "nível",
    "orgao": "órgão",
    "mao": "mão",
    "liquido": "líquido",
    "maximo": "máximo",
    "minimo": "mínimo",
    "cpf": "CPF",
    "cnpj": "CNPJ",
    "uf": "UF",
    "sku": "SKU",
    "nps": "NPS",
    "cep": "CEP",
    "id": "ID",
}
_TAKES_DE = _words(
    "dias horas minutos meses anos semanas tempo prazo data valor preco custo taxa tipo forma "
    "numero quantidade nota canal area horario nivel total"
)
_ADJECTIVES = _words(
    "unitario unitaria medio media total bruto liquido final inicial maximo minimo mensal anual "
    "diario real"
)
_MONTHS = (
    "janeiro",
    "fevereiro",
    "março",
    "abril",
    "maio",
    "junho",
    "julho",
    "agosto",
    "setembro",
    "outubro",
    "novembro",
    "dezembro",
)


def plain(text: object) -> str:
    """Lower case, no accents."""
    decomposed = unicodedata.normalize("NFKD", str(text))
    return "".join(c for c in decomposed if not unicodedata.combining(c)).casefold().strip()


def tokens(name: str) -> list[str]:
    spaced = re.sub(r"(?<=[a-z0-9])(?=[A-Z])", " ", str(name))
    return re.findall(r"[a-z]+|\d+|%", plain(spaced))


def slug(name: str) -> str:
    return re.sub(r"[^a-z0-9]+", "_", plain(name)).strip("_") or "coluna"


def singular(word: str) -> str:
    for end, new in (("oes", "ao"), ("aes", "ao"), ("ais", "al"), ("eis", "el"), ("ens", "em")):
        if word.endswith(end) and len(word) > len(end) + 1:
            return word[: -len(end)] + new
    if word.endswith("ies") and len(word) > 4:
        return word[:-3] + "y"
    if word.endswith(("res", "zes", "ses")) and len(word) > 4:
        return word[:-2]
    return word[:-1] if word.endswith("s") and len(word) > 3 else word


def _accented(word: str) -> str:
    if word in _ACCENTS:
        return _ACCENTS[word]
    for end, new in (("coes", "ções"), ("cao", "ção"), ("soes", "sões"), ("sao", "são")):
        if word.endswith(end) and len(word) > len(end) + 1:
            return word[: -len(end)] + new
    return word


def label(name: str) -> str:
    """`dias_entrega` reads as "Dias de entrega". A name that is already text stays as it is."""
    text = str(name).strip()
    if " " in text or not text.isascii():
        return text[:1].upper() + text[1:]
    words = [w for w in tokens(text) if w not in PERCENT_WORDS - {"taxa", "rate"} and w != "%"]
    if len(words) > 1 and words[0] in GENERIC_ID_WORDS:
        words = words[1:]
    if not words:
        return text
    if len(words) > 1 and words[0] in _TAKES_DE and words[1] not in _ADJECTIVES:
        words.insert(1, "em" if words[1] in UNITS else "de")
    out = " ".join(_accented(w) for w in words)
    return out[:1].upper() + out[1:]


def inline(text: str) -> str:
    """A label in the middle of a sentence. Acronyms keep their capitals."""
    return text if text[:2].isupper() else text[:1].lower() + text[1:]


def number(value: float) -> str:
    """1234.5 as `1.234,5`."""
    return swap_marks(f"{value:,.2f}".rstrip("0").rstrip("."))


def swap_marks(text: str) -> str:
    """From the English marks, `1,234.5`, to the Brazilian ones."""
    return text.replace(",", "_").replace(".", ",").replace("_", ".")


def day(value: date, *, whole_month: bool) -> str:
    month = f"{_MONTHS[value.month - 1]} de {value.year}"
    return month if whole_month else f"{value.day} de {month}"
