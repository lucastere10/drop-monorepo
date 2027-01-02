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
# `Nº do pedido` is a code too, when its values do not repeat.
NUMBER_WORDS = _words("no nr nro num numero number")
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
# Money that goes with a sale but is never the sum of its lines.
EXTRA_WORDS = _words(
    "frete freight shipping entrega imposto impostos tax taxa fee tarifa juros multa custo cost lucro "
    "profit margem comissao commission"
)
# The ones of them that an order total usually includes.
FEE_WORDS = _words("frete freight shipping imposto impostos tax taxa fee juros multa")
# A register has one row per thing, so the same document twice is a mistake.
REGISTER_WORDS = _words(
    "cliente customer client fornecedor supplier vendor funcionario employee colaborador aluno student "
    "paciente patient empresa company usuario user pessoa person people contato contact vendedor seller "
    "agent agente membro member produto product"
)
# Filled only when something happened, so an empty cell is not a gap.
OPTIONAL_WORDS = _words(
    "obs observacao observacoes comentario comentarios comment comments note notes complemento motivo "
    "reason cancelamento cancelado cancelled canceled churn devolucao devolvido return returned refund "
    "estorno cupom coupon voucher indicacao referral apelido nickname demissao desligamento termino "
    "encerramento encerrado closed resolved fim end saida deleted excluido"
)
SHARE_WORDS = _words(
    "participacao share ocupacao occupancy presenca frequencia attendance conclusao completion "
    "aproveitamento"
)
DURATION_WORDS = _words(
    "entrega delivery espera wait duracao duration tempo time atendimento handling idade age prazo"
)
# These may be below zero: early is a negative delay.
SIGNED_WORDS = _words(
    "atraso delay vencimento due saldo balance diferenca difference variacao change restante restantes "
    "remaining ajuste adjustment"
)
# Dates that are expected to be far ahead or far behind the others.
FAR_DATE_WORDS = _words(
    "vencimento due validade expira expiracao expiration expires previsao previsto prevista expected "
    "agendado agendamento scheduled fim end termino contrato contract nascimento birth birthday birthdate "
    "fundacao founded garantia warranty"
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
    "matricula": "matrícula",
    "historico": "histórico",
    "lancamento": "lançamento",
    "lancamentos": "lançamentos",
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
    "diario real extra extras"
)
MONTHS = (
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


_FEMININE = _words("filial rede base fonte classe parte chave fase loja")
_MASCULINE = _words("dia sistema problema programa mapa tema idioma cinema")


def feminine(word: str) -> bool:
    """By how the word ends, which is right for almost every name of a table or column."""
    last = singular((tokens(word) or [""])[0])
    if last in _FEMININE | _MASCULINE:
        return last in _FEMININE
    return last.endswith(("a", "cao", "sao", "dade", "gem", "tude"))


def rows_of(table: str) -> str:
    """The rows of a table, to start a sentence: `Pedidos`, or `Linhas de Work stress`."""
    return label(table) if _is_plural(table) else f"Linhas de {label(table)}"


def one_of(table: str) -> str | None:
    """`pedidos` gives `pedido`. None when the name of the table is not the name of its rows."""
    found = tokens(table)
    return _accented(singular(found[0])) if len(found) == 1 and _is_plural(table) else None


def _is_plural(table: str) -> bool:
    found = tokens(table)
    return bool(found) and any(
        len(w) > 3 and w.endswith("s") and not w.endswith(("ss", "us", "is"))
        for w in (found[0], found[-1])
    )


def listing(names: list[str], most: int = 4) -> str:
    """`a, b e c`, or `a, b e mais 5`."""
    if len(names) > most:
        names = [*names[: most - 1], f"mais {len(names) - most + 1}"]
    return names[0] if len(names) == 1 else f"{', '.join(names[:-1])} e {names[-1]}"


def clip(text: str, most: int) -> str:
    return text if len(text) <= most else f"{text[: most - 1].rstrip()}…"


def number(value: float) -> str:
    """1234.5 as `1.234,5`."""
    return swap_marks(f"{value:,.2f}".rstrip("0").rstrip("."))


def swap_marks(text: str) -> str:
    """From the English marks, `1,234.5`, to the Brazilian ones."""
    return text.replace(",", "_").replace(".", ",").replace("_", ".")


def day(value: date, *, whole_month: bool) -> str:
    month = f"{MONTHS[value.month - 1]} de {value.year}"
    return month if whole_month else f"{value.day} de {month}"
