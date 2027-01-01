/** Decides what happens to each column: sent as it is, masked, or left out. */
import type { PersonalDataKind, ProtectedTable } from "@/lib/contracts"

import {
  digitsOf,
  findPersonalData,
  isBareMobile,
  isCnpj,
  isCpf,
} from "./patterns"
import { parseDate, parseNumber } from "./values"
import { isFirstName, looksLikeFullName, words } from "./words"

export type Decision =
  | { action: "keep" }
  | {
      action: "drop"
      reason: ProtectedTable["dropped_columns"][number]["reason"]
    }
  | { action: "protect"; kind: PersonalDataKind }

const set = (text: string) => new Set(text.trim().split(/\s+/))

const CPF_TITLE = set("cpf cpfcnpj cic")
const CNPJ_TITLE = set("cnpj cgc cnpjcpf")
/** May hold any document, so the number has to look like one. */
const DOCUMENT_TITLE = set("documento documentos doc docs")
const CONTACT_TITLE = set("contato contatos contact")
const EMAIL_TITLE = set("email emails mail")
const PHONE_TITLE = set(
  "telefone telefones tel fone fones celular celulares cel whatsapp whats wpp zap phone mobile fax"
)
/** Nobody fills these with a category: they are for writing anything. */
const FREE_TEXT_TITLE = set(`
  observacao observacoes obs comentario comentarios anotacao anotacoes mensagem mensagens
  depoimento relato parecer justificativa reclamacao feedback recado notes comment comments
  message remarks
`)
/**
 * Personal, but of a kind that has no token in the contract. Left out, because sending them
 * would break the promise. Words such as `conta` stay out of the list: they have other meanings.
 */
const OTHER_PERSONAL_TITLE = set(`
  rg cnh passaporte pis pasep nis nit ctps endereco enderecos logradouro rua address street
  senha password pix iban
`)
const PERSON_TITLE = set(`
  cliente clientes paciente aluno aluna estudante funcionario funcionaria colaborador
  colaboradora empregado empregada vendedor vendedora responsavel titular medico medica
  professor professora docente usuario usuaria username login contato comprador compradora
  sobrenome apelido mae pai filiacao conjuge dependente beneficiario beneficiaria assinante
  hospede passageiro motorista entregador atendente operador gerente socio socia
  candidato candidata inquilino proprietario proprietaria locatario locador testemunha
  advogado advogada destinatario remetente solicitante requerente supervisor supervisora
  membro doador doadora tutor tutora associado corretor corretora consultor consultora
  instrutor instrutora enfermeiro enfermeira segurado pessoa autor autora
  customer client patient student employee user person owner contact seller buyer driver
  participante participantes integrante integrantes convidado convidada favorecido favorecida
  tecnico tecnica resp dono dona pagador recebedor sacado cedente avalista fiador quem
  firstname lastname fullname surname cli vend func
`)
const NAME_TITLE = set("nome nomes name names nm")
/** `tipo_cliente` and `cidade_cliente` are about the client, but are not a name. */
const OTHER_TITLE = set(`
  id cod codigo code numero num nro tipo type status situacao segmento segment categoria
  category ativo active canal channel origem nivel faixa grupo group classe perfil sexo genero
  gender idade age desde data date dt nota score avaliacao quantidade qtd qtde total valor
  value preco price custo cargo funcao setor departamento area equipe time turno plano plan
  cidade city municipio bairro uf estado state pais country regiao region cep loja store
  filial unidade empresa company fantasia fornecedor supplier marca brand modelo
  produto produtos product item itens sku servico service curso disciplina materia turma
  projeto campanha evento arquivo file banco agencia rede site url categoria colecao linha
  taxa percentual pct media mes ano satisfacao renda income fidelidade novo nova
`)
/** What `nome` names when the table or another word of the title says so. */
const THINGS = set(`
  produto produtos product products item itens sku servico servicos service curso cursos
  disciplina materia livro livros filme filmes musica peca pecas material materiais artigo
  modelo marca marcas categoria categorias cidade cidades city cities municipio municipios
  bairro bairros estado estados pais paises regiao regioes loja lojas filial filiais unidade
  unidades empresa empresas company fornecedor fornecedores supplier escola escolas hospital
  banco bancos projeto projetos campanha campanhas evento eventos departamento departamentos
  setor setores equipe equipes cargo cargos conta contas plano planos estoque catalogo cardapio
  prato receita ingrediente equipamento veiculo veiculos imovel imoveis canal canais
`)

/** Titles of things that are written like a person's name: "Porto Alegre", "Dom Casmurro". */
const NAMED_TITLE = set("descricao description titulo title assunto destino")

const has = (title: string[], list: Set<string>) =>
  title.some((word) => list.has(word))

/** `nomecliente` and `nmcliente` are common in databases. */
function titleWords(name: string): string[] {
  return words(name).flatMap((word) => {
    const parts = /^(nome|nm|cpf|cnpj|email|telefone|fone|tel)(.{3,})$/.exec(
      word
    )
    return parts && (PERSON_TITLE.has(parts[2]) || THINGS.has(parts[2]))
      ? [parts[1], parts[2]]
      : [word]
  })
}

/** `indicado por`, `criado_por` and `approved_by` end with who did it. */
const isPersonTitle = (title: string[]) =>
  has(title, PERSON_TITLE) || /^(por|by)$/.test(title.at(-1) ?? "")

const LETTERS_ONLY = /^[\p{L}\p{M}.'’´` -]{2,}$/u
/** "Kwame Osei" and "KWAME DE OSEI", but not "Camiseta básica". */
const NAME_SHAPE =
  /^\p{Lu}[\p{L}'’]+(\s+(d[aeo]s?|e|von|van|del?|\p{Lu}[\p{L}'’]*\.?)){1,5}$/u
const YES_OR_NO = set("sim nao yes no s n true false verdadeiro falso")
const STREET =
  /^(r\.|rua|av\.?|avenida|travessa|tv\.|alameda|al\.|rodovia|rod\.|estrada|praça)\s.*\d/i
/** "PIX RECEBIDO ANA LIMA": a bank statement has the name of the other person. */
const TRANSFER = /^(pix|ted|doc|tev|transf\S*)\s+\S+\s+\p{L}{2,}/iu
/** "C0001" and "Cliente 12" identify someone only inside the company. */
const CODE = /^\p{L}{0,8}[-_ .#]?\d+$/u

const isCode = (text: string) =>
  CODE.test(text) || parseNumber(text) !== null || parseDate(text) !== null

function looksLikeSentence(text: string): boolean {
  const count = text.split(/\s+/).length
  return (
    text.length > 80 ||
    /\n/.test(text) ||
    count > 5 ||
    (count > 3 && /[.!?…]$/.test(text))
  )
}
const looksWritten = (text: string) =>
  text.length > 150 ||
  /\n/.test(text) ||
  (text.split(/\s+/).length > 3 && /[.!?…]$/.test(text))

export function decide(
  name: string,
  table: string,
  cells: (string | null)[]
): Decision {
  const texts = cells.filter((cell): cell is string => cell !== null)
  if (texts.length === 0) return { action: "drop", reason: "empty" }

  const title = titleWords(name)
  const counts = new Map<string, number>()
  for (const text of texts) counts.set(text, (counts.get(text) ?? 0) + 1)
  /** Share of the filled cells. Each different text is tested once. */
  const share = (test: (text: string) => boolean) => {
    let sum = 0
    for (const [text, count] of counts) if (test(text)) sum += count
    return sum / texts.length
  }
  const freeText: Decision = { action: "drop", reason: "free_text" }
  const personal: Decision = { action: "drop", reason: "personal_data" }
  const hasLetters = share((text) => /\p{L}/u.test(text)) >= 0.5

  const isOther = has(title, OTHER_TITLE)
  if (has(title, FREE_TEXT_TITLE) && hasLetters) return freeText

  const byFormat = formats(title, counts, share)
  if (byFormat) return { action: "protect", kind: byFormat }

  const yesNo = share((text) => YES_OR_NO.has(words(text).join(" ")))
  if (has(title, OTHER_PERSONAL_TITLE) && yesNo < 0.5) return personal

  if (share((text) => STREET.test(text)) >= 0.5) return personal
  if (share((text) => TRANSFER.test(text)) >= 0.1) return personal

  const isPersonName = (text: string) =>
    LETTERS_ONLY.test(text) && isFirstName(words(text)[0])
  const firstNames = share(isPersonName)
  const person: Decision = { action: "protect", kind: "name" }
  const isThing = has(title, THINGS) || has(words(table), THINGS)

  if (isPersonTitle(title) && !isOther) {
    if (yesNo < 0.5 && share(isCode) < 0.5) return person
  } else if (has(title, NAME_TITLE)) {
    if (firstNames >= 0.3) return person
    if (!isThing && !isOther && yesNo < 0.5 && share(isCode) < 0.5)
      return person
  }

  const isList =
    counts.size <= 12 &&
    texts.length / counts.size >= 5 &&
    ![...counts.keys()].some((text) => words(text).some(isFirstName))
  const written = share(isThing ? looksWritten : looksLikeSentence)
  if (written >= 0.2 && !isList) return freeText

  // No title helps, but most cells look like a name.
  const fullNames = share(
    (text) => LETTERS_ONLY.test(text) && looksLikeFullName(text)
  )
  if (fullNames >= 0.6 || (firstNames >= 0.8 && counts.size > 2)) return person

  // Many different values, all written like a name, under a title that says nothing. They may
  // be something else, but a wrong label in a chart costs less than a name that leaks.
  const areVaried = counts.size >= 5 && counts.size / texts.length >= 0.5
  const shaped = share((text) => NAME_SHAPE.test(text))
  const isNamed = isThing || isOther || has(title, NAMED_TITLE)
  if (!isNamed && areVaried && shaped >= 0.8) return person

  return { action: "keep" }
}

function formats(
  title: string[],
  counts: Map<string, number>,
  share: (test: (text: string) => boolean) => number
): PersonalDataKind | null {
  const found = { name: 0, cpf: 0, cnpj: 0, email: 0, phone: 0 }
  let total = 0
  for (const [text, count] of counts) {
    total += count
    const data = findPersonalData(text)
    if (data) found[data.kind] += count
  }
  const [[kind, most]] = Object.entries(found).sort((a, b) => b[1] - a[1]) as [
    PersonalDataKind,
    number,
  ][]
  const all = Object.values(found).reduce((a, b) => a + b, 0)
  if (all / total >= 0.5) return kind

  // A spreadsheet that reads a CPF as a number drops the zeros on the left.
  const shortCpf = share(
    (text) => /^\d{3,11}$/.test(text) && isCpf(text.padStart(11, "0"))
  )
  const shortCnpj = share(
    (text) => /^\d{12,14}$/.test(text) && isCnpj(text.padStart(14, "0"))
  )
  const isLong = (min: number, max: number) => (text: string) => {
    const size = digitsOf(text).length
    return size >= min && size <= max && !/\p{L}{3}/u.test(text)
  }
  if (has(title, CPF_TITLE) || has(title, CNPJ_TITLE)) {
    const typed = share(isLong(8, 14))
    if (typed >= 0.5 || shortCpf + shortCnpj >= 0.5) {
      if (most > 0 && (kind === "cpf" || kind === "cnpj")) return kind
      return has(title, CPF_TITLE) ? "cpf" : "cnpj"
    }
  }
  // Typed wrong, or made up. The punctuation leaves no doubt of what it is.
  const dotted = share((text) => /^\d{3}\.\d{3}\.\d{3}-\d{2}$/.test(text))
  const isDocument = (text: string) => /^(\d{11}|\d{14})$/.test(text)
  if (dotted >= 0.5) return "cpf"
  if (has(title, DOCUMENT_TITLE) && share(isDocument) >= 0.5) return "cpf"
  if (counts.size > 4 && shortCpf >= 0.8) return "cpf"
  if (counts.size > 4 && shortCnpj >= 0.8) return "cnpj"

  if (has(title, EMAIL_TITLE) && share((t) => t.includes("@")) >= 0.2) {
    return "email"
  }
  const isPhoneTitle = has(title, PHONE_TITLE) || has(title, CONTACT_TITLE)
  if (isPhoneTitle && share(isLong(8, 14)) >= 0.5) return "phone"
  if (counts.size > 4 && share(isBareMobile) >= 0.8) return "phone"
  return null
}
