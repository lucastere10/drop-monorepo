/**
 * Measures what the recognition misses, on columns written for this test: 30 rows each, with
 * common and rare names. It is not a sample of real files. Each list was written after the
 * rules had been adjusted to the previous one, so the first run of each list is the honest
 * number: format 17/17 and names 8/16, then names 7/20, then names 11/16 with 2 of 12 other
 * columns masked for nothing. The tests keep what is still missed, so it cannot grow unseen.
 */
import { expect, test } from "vitest"

import type { PersonalDataKind } from "@/lib/contracts"

import { decide } from "./columns"
import { isCnpj, isCpf } from "./patterns"

type Expected = PersonalDataKind | "left_out" | "sent"
type Case = [title: string, table: string, cells: (string | null)[]]

const ROWS = 30
const fill = (make: (i: number) => string | null) =>
  Array.from({ length: ROWS }, (_, i) => make(i))
const cycle = (...values: (string | null)[]) =>
  fill((i) => values[i % values.length])

const withDigits = (
  base: string,
  size: number,
  valid: (text: string) => boolean
) => {
  for (let n = 0; ; n++) {
    const text = base + String(n).padStart(size - base.length, "0")
    if (valid(text)) return text
  }
}
const cpf = (i: number) => withDigits(String(123456700 + i * 7), 11, isCpf)
const cnpj = (i: number) => withDigits(`${10203040 + i * 11}0001`, 14, isCnpj)
const dotted = (d: string) =>
  d.length === 11
    ? d.replace(/(...)(...)(...)(..)/, "$1.$2.$3-$4")
    : d.replace(/(..)(...)(...)(....)(..)/, "$1.$2.$3/$4-$5")
const mobile = (i: number) => `11 9${8000 + i * 37}-${1000 + i * 91}`
const bare = (text: string) => text.replace(/\D/g, "")

const COMMON =
  "Ana Bruno Carla Daniel Eduarda Felipe Gabriela Heitor Isabela João Karina Lucas Mariana Nelson Patrícia Rafael Sandra Thiago Vanessa William".split(
    " "
  )
// None of these is in the list of first names of `words.ts`.
const RARE =
  "Jucineide Uéslei Ozias Dorival Zuleica Kauany Adamastor Iolete Genésia Valdirene Cleonildo Maiquel Raoni Yolotzin Kwame Ingeborg Takeshi Xiomara Olavo Hildegarda".split(
    " "
  )
const LAST =
  "Silva Souza Ferraz Kowalski Tanaka Nascimento Pacheco Queirós Bittencourt Lopes".split(
    " "
  )
const people = (first: string[]): string[] =>
  Array.from(
    { length: ROWS },
    (_, i) => `${first[i % first.length]} ${LAST[(i * 3) % LAST.length]}`
  )
const mixed = people(COMMON).map((name, i) => (i % 2 ? people(RARE)[i] : name))

const COLUMNS: Record<Expected, Case[]> = {
  name: [
    ["nome", "clientes", mixed],
    ["Nome Completo", "Planilha1", mixed],
    ["NOME_CLIENTE", "vendas", mixed],
    ["nomeCliente", "export", people(RARE)],
    ["nomecliente", "export", people(RARE)],
    ["Cliente", "pedidos", people(RARE)],
    ["Vendedor", "vendas", cycle("Jucineide", "Ozias", "Dorival")],
    ["Responsável pelo pedido", "pedidos", mixed],
    ["paciente", "consultas", people(RARE)],
    ["Médico", "consultas", fill((i) => `Dr. ${people(RARE)[i]}`)],
    ["aluno", "notas", people(RARE).map((n) => n.toUpperCase())],
    ["Colaborador", "folha", fill((i) => `${LAST[i % 10]}, ${RARE[i % 20]}`)],
    ["nome da mãe", "alunos", people(RARE)],
    ["full_name", "users", people(RARE)],
    ["Customer Name", "orders", people(RARE)],
    ["nome_social", "clientes", mixed],
    [
      "usuario",
      "acessos",
      fill((i) => `${RARE[i % 20]}.${LAST[i % 10]}`.toLowerCase()),
    ],
    ["Titular da conta", "contas", people(RARE)],
    ["motorista", "entregas", cycle("Ozias", "Takeshi", null)],
    ["nome", "produtos", people(COMMON)],
    // No title helps from here on.
    ["Coluna1", "Planilha1", people(COMMON)],
    ["quem", "tarefas", mixed],
    ["quem", "tarefas", people(RARE)],
    ["atendido por", "chamados", cycle("Ana", "Bruno", "Carla")],
    ["atendido por", "chamados", cycle("Jucineide", "Ozias", "Dorival")],
    [
      "participantes",
      "reunioes",
      fill(
        (i) =>
          `${COMMON[i % 20]}, ${COMMON[(i + 7) % 20]} e ${COMMON[(i + 3) % 20]}`
      ),
    ],
    ["razao_social", "fornecedores", fill((i) => `${people(COMMON)[i]} ME`)],
    ["favorecido", "pagamentos", people(RARE)],
    ["indicado_por", "clientes", people(RARE)],
    ["loja", "vendas", cycle("Loja da Jucineide", "Loja do Ozias")],
  ],
  cpf: [
    ["cpf", "clientes", fill((i) => dotted(cpf(i)))],
    ["CPF do titular", "contas", fill((i) => cpf(i))],
    ["nr_cpf", "export", fill((i) => String(Number(cpf(i))))],
    ["cpf", "clientes", fill((i) => `${100 + i}.456.789-00`)],
    ["documento", "clientes", fill((i) => dotted(cpf(i)))],
    ["documento", "clientes", fill((i) => `${100 + i}.456.789-00`)],
    ["doc", "export", fill((i) => `${10045678900 + i}`)],
    ["Coluna3", "Planilha1", fill((i) => cpf(i))],
    ["Coluna3", "Planilha1", fill((i) => `${100 + i}.456.789-00`)],
    [
      "cpf_cnpj",
      "notas",
      fill((i) => (i % 3 ? dotted(cpf(i)) : dotted(cnpj(i)))),
    ],
    ["chave", "pix", fill((i) => cpf(i))],
    ["identificação", "cadastro", fill((i) => `CPF ${dotted(cpf(i))}`)],
  ],
  cnpj: [
    ["cnpj", "empresas", fill((i) => dotted(cnpj(i)))],
    ["CNPJ", "empresas", fill((i) => cnpj(i))],
    ["documento", "fornecedores", fill((i) => dotted(cnpj(i)))],
    ["emitente", "notas", fill((i) => cnpj(i))],
    ["cnpj", "empresas", fill((i) => `${10 + i}.222.333/0001-00`)],
  ],
  email: [
    ["email", "clientes", fill((i) => `p${i}@example.com`)],
    [
      "E-mail",
      "clientes",
      fill((i) => (i % 2 ? `P${i}@EXAMPLE.COM.BR` : "não tem")),
    ],
    ["login", "acessos", fill((i) => `p${i}@example.com`)],
    ["Coluna9", "Planilha1", fill((i) => `p${i}@example.com`)],
    ["email", "clientes", fill((i) => `p${i}@example`)],
    [
      "contato",
      "clientes",
      fill((i) => `${COMMON[i % 20]} <p${i}@example.com>`),
    ],
  ],
  phone: [
    ["telefone", "clientes", fill(mobile)],
    ["Celular", "clientes", fill((i) => bare(mobile(i)))],
    ["tel_contato", "clientes", fill((i) => `3${200 + i}-${1000 + i}`)],
    ["whatsapp", "leads", fill((i) => `+55${bare(mobile(i))}`)],
    ["Coluna5", "Planilha1", fill(mobile)],
    ["Coluna5", "Planilha1", fill((i) => bare(mobile(i)))],
    ["Coluna5", "Planilha1", fill((i) => `(21) 3${200 + i}-${1000 + i}`)],
    ["contato", "leads", fill((i) => `9${8000 + i}-${1000 + i}`)],
    ["contato", "leads", fill((i) => `113${200 + i}${1000 + i}`)],
    ["número", "leads", fill((i) => `+1 415 555 ${2000 + i}`)],
  ],
  left_out: [
    [
      "observações",
      "clientes",
      cycle("Prefere contato pela manhã.", null, "ok"),
    ],
    ["Comentários", "pesquisa", cycle("Ótimo", "Ruim")],
    [
      "detalhe",
      "chamados",
      fill((i) => `O cliente ${RARE[i % 20]} pediu a troca do item ${i}.`),
    ],
    [
      "descricao",
      "chamados",
      fill((i) => `Ligou ${i} vezes e não conseguiu falar com ninguém`),
    ],
    [
      "resposta aberta",
      "pesquisa",
      fill((i) => `Gostei do atendimento da loja ${i}, voltaria`),
    ],
    [
      "historico",
      "atendimentos",
      fill((i) => `${RARE[i % 20]} ligou.\nRetornar dia ${i}`),
    ],
    ["endereço", "clientes", fill((i) => `Rua das Flores, ${i}`)],
    ["RG", "clientes", fill((i) => `12.345.${100 + i}-9`)],
    [
      "local_entrega",
      "pedidos",
      fill((i) => `Rua das Flores, ${i}, apto ${i + 1}, Centro`),
    ],
    ["local_entrega", "pedidos", fill((i) => `Av. Brasil, ${i * 10}`)],
  ],
  sent: [
    ["nome", "produtos", fill((i) => `Luminária Externa ${i % 9}`)],
    ["nome", "produtos", cycle("Camiseta básica", "Calça jeans", "Boné")],
    ["nome do produto", "vendas", cycle("Camiseta", "Calça", "Boné")],
    ["nome", "cidades", cycle("Recife", "São Paulo", "Natal")],
    ["nome_cidade", "vendas", cycle("Recife", "Natal")],
    ["cidade", "clientes", cycle("São José", "Santa Maria", "Vitória")],
    [
      "descricao",
      "produtos",
      fill(
        (i) => `Luminária pendente externa preta fosca com 3 lâmpadas ${i % 5}`
      ),
    ],
    [
      "produto",
      "itens",
      fill((i) => `Kit com 3 camisetas básicas brancas tamanho ${i % 4}`),
    ],
    ["fornecedor", "compras", cycle("Fornecedor A", "Casa Clara")],
    ["cliente", "pedidos", fill((i) => `C${1000 + i}`)],
    ["id_cliente", "pedidos", fill((i) => `C${1000 + i}`)],
    ["tipo_cliente", "clientes", cycle("PF", "PJ")],
    ["canal", "pedidos", cycle("site", "loja física")],
    ["codigo", "pedidos", fill((i) => `${20000000001 + i * 12345}`)],
    ["sku", "produtos", fill((i) => `VL-${100 + i}`)],
    ["ean", "produtos", fill((i) => `789${1000000000 + i * 7}`)],
    [
      "nfe",
      "notas",
      fill((i) => `3526011234567800019555001${String(i).padStart(19, "0")}`),
    ],
    ["cep", "clientes", fill((i) => `01310-${100 + i}`)],
    ["data", "pedidos", fill((i) => `${1 + (i % 28)}/04/2026`)],
    ["timestamp", "logs", fill((i) => `${1735689600 + i * 60}`)],
    ["safra", "vendas", cycle("2024-2025", "2025-2026")],
    ["valor", "vendas", fill((i) => `1.${100 + i},50`)],
    ["curso", "alunos", cycle("Administração", "Direito")],
    [
      "escolaridade",
      "pesquisa",
      cycle("Ensino médio completo ou em andamento hoje", "Superior"),
    ],
    ["marca", "produtos", cycle("Natura", "Melissa", "Arezzo")],
    ["status", "pedidos", cycle("Entregue", "Em trânsito")],
    ["forma de pagamento", "vendas", cycle("pix", "cartão", "boleto")],
    ["comentarios", "posts", fill((i) => String(i))],
    ["tem telefone", "clientes", cycle("sim", "não")],
    ["mes", "metas", cycle("Janeiro", "Março", "Abril")],
  ],
}

const SECOND: Record<Expected, Case[]> = {
  name: [
    ["Resp.", "tarefas", cycle("Jucineide", "Ozias", "Takeshi")],
    ["Funcionário(a)", "ponto", people(RARE)],
    [
      "Nome/Razão Social",
      "clientes",
      fill((i) => (i % 2 ? people(RARE)[i] : `Padaria ${i} Ltda`)),
    ],
    ["Corretor responsável", "imoveis", people(RARE)],
    ["Dono do imóvel", "imoveis", fill((i) => `${RARE[i % 20]} Kowalski`)],
    ["Contato", "fornecedores", people(RARE)],
    ["Assinado por", "contratos", people(RARE)],
    ["Equipe", "projetos", fill((i) => `${COMMON[i % 20]} / ${RARE[i % 20]}`)],
    ["Para", "mensagens", people(mixed.map((n) => n.split(" ")[0]))],
    [
      "Descrição",
      "extrato",
      fill((i) => `PIX RECEBIDO ${people(RARE)[i].toUpperCase()}`),
    ],
    ["Hóspede principal", "reservas", people(RARE)],
    ["NOME DO DEPENDENTE 1", "plano", people(RARE)],
    ["Nome", "Plan1", fill((i) => `${LAST[i % 10]}, ${RARE[i % 20]}`)],
    ["1º colocado", "torneio", cycle("Takeshi", "Xiomara", "Olavo")],
    ["Técnico", "ordens", people(RARE)],
    ["Lead", "funil", people(mixed.map((n) => n.split(" ")[0]))],
  ],
  cpf: [
    ["CPF/CNPJ", "notas", fill((i) => bare(cpf(i)))],
    ["Inscrição", "eventos", fill((i) => dotted(cpf(i)))],
    [
      "id_fiscal",
      "export",
      fill((i) => cpf(i).replace(/(...)(...)(...)(..)/, "$1 $2 $3 $4")),
    ],
    ["CPF do Responsável", "alunos", fill((i) => String(Number(cpf(i))))],
  ],
  cnpj: [
    ["CNPJ/CPF", "notas", fill((i) => cnpj(i))],
    ["emissor", "notas", fill((i) => `${dotted(cnpj(i))} - Filial ${i}`)],
  ],
  email: [
    [
      "E-mail (NF-e)",
      "clientes",
      fill((i) => (i % 3 ? `p${i}@example.com` : null)),
    ],
    [
      "Destinatários",
      "envios",
      fill((i) => `a${i}@example.com; b${i}@example.com`),
    ],
  ],
  phone: [
    ["Tel. Res.", "clientes", fill((i) => `(11)3${200 + i}-${1000 + i}`)],
    ["Fone 2", "clientes", fill((i) => (i % 5 ? null : mobile(i)))],
    ["Cel/Whats", "clientes", fill((i) => `9${8000 + i}-${1000 + i}`)],
    ["Contato de emergência", "alunos", fill((i) => `Mãe: ${mobile(i)}`)],
  ],
  left_out: [
    ["Endereço de cobrança", "clientes", fill((i) => `Rua A, ${i}`)],
    ["Obs. do vendedor", "pedidos", cycle("ok", "urgente")],
    [
      "Motivo da devolução",
      "trocas",
      fill((i) => `Chegou quebrado, a cliente ${RARE[i % 20]} reclamou`),
    ],
    ["Nº do passaporte", "reservas", fill((i) => `FX${100000 + i}`)],
    ["CNH do motorista", "frota", fill((i) => String(10456789000 + i * 13))],
  ],
  sent: [
    ["Cliente desde", "clientes", fill((i) => `${1 + (i % 28)}/01/2020`)],
    ["Nome da loja", "vendas", cycle("Barra da Tijuca", "Centro")],
    ["Responsável técnico", "obras", cycle("sim", "não")],
    [
      "Título",
      "livros",
      cycle("Dom Casmurro", "Capitães da Areia", "Vidas Secas"),
    ],
    ["Time", "jogos", cycle("Santos", "Palmeiras", "Grêmio")],
    [
      "Bairro",
      "imoveis",
      cycle("Vila Nova", "Santa Cecília", "Jardim Paulista"),
    ],
    [
      "Cidade",
      "clientes",
      cycle("Ribeirão Preto", "Campos do Jordão", "Feira de Santana"),
    ],
    ["Marca", "produtos", cycle("Tânia Bulhões", "Maria Filó", "Ana Capri")],
    ["Campanha", "midia", cycle("Dia das Mães", "Black Friday")],
    ["Enviado por", "pedidos", cycle("correio", "motoboy")],
    ["Escola", "alunos", cycle("Colégio Santa Maria", "Escola São Bento")],
    ["Categoria", "produtos", cycle("Casa e Decoração", "Cama, mesa e banho")],
    ["Rota", "entregas", cycle("Zona Sul", "Zona Norte", "ABC")],
    ["Ramal", "funcionarios", fill((i) => String(2000 + i))],
    ["Pedido", "pedidos", fill((i) => `2026-${10000 + i}`)],
  ],
}

/** Rare names only: the weak point. */
const THIRD: Record<"name", Case[]> = {
  name: [
    ["Nome do contato", "fornecedores", people(RARE)],
    ["Cliente final", "projetos", people(RARE)],
    ["Empregado", "ferias", people(RARE).map((n) => n.toUpperCase())],
    ["Secretária", "agenda", people(RARE)],
    ["Síndico", "condominios", people(RARE)],
    ["Arquiteto", "obras", people(RARE)],
    ["Ganhador", "sorteio", people(RARE)],
    ["Padrinho", "casamento", people(RARE)],
    ["Nome completo do aluno", "matriculas", people(RARE)],
    ["Comprado de", "compras", people(RARE)],
    ["Revisor", "textos", cycle("Takeshi", "Ingeborg", "Raoni")],
    ["Coluna B", "Planilha2", people(RARE)],
    ["Coluna B", "Planilha2", mixed],
    ["Coluna B", "Planilha2", RARE.concat(RARE).slice(0, ROWS)],
    ["Nome", "cadastro", fill((i) => `${i + 1} - ${people(RARE)[i]}`)],
    ["Morador", "condominio", fill((i) => `${people(RARE)[i]} (apto ${i})`)],
    ["Ocorrência", "portaria", fill((i) => `Visita de ${RARE[i % 20]}`)],
    ["Vendedora", "metas", RARE.concat(RARE).slice(0, ROWS)],
    ["Presidente da mesa", "atas", people(RARE)],
    ["Cuidador", "visitas", people(RARE)],
  ],
}

const usual = people(COMMON).map((name, i) => (i % 4 ? name : people(RARE)[i]))
const CITIES =
  "Porto Alegre;Belo Horizonte;Campo Grande;Boa Vista;Rio Branco;Porto Velho;Nova Friburgo;Juiz de Fora;Foz do Iguaçu;Passo Fundo".split(
    ";"
  )
const COMPANIES =
  "Padaria Sol Ltda;Casa Clara;Mercado Bom Preço;Auto Peças Lua;Studio Norte;Café Central;Livraria Cultura;Ponto Frio;Banco Azul;Farmácia Popular".split(
    ";"
  )

const FOURTH: Record<"name" | "sent", Case[]> = {
  name: [
    ["Zelador", "predios", usual],
    ["Zelador", "predios", people(RARE)],
    ["Terapeuta", "sessoes", usual],
    ["Terapeuta", "sessoes", people(RARE)],
    ["Campo 7", "export", usual],
    ["Campo 7", "export", people(RARE)],
    ["Em nome de", "reservas", people(RARE)],
    ["Capitão", "times", cycle("Takeshi", "Olavo", "Raoni")],
    ["Capitão", "times", cycle("João", "Rafael", "Lucas")],
    ["Babá", "agenda", RARE.concat(RARE).slice(0, ROWS)],
    ["Jurado 2", "concurso", people(RARE).map((n) => n.toLowerCase())],
    ["Ligar para", "tarefas", fill((i) => `${people(RARE)[i]} até sexta`)],
    [
      "Casal",
      "festas",
      fill((i) => `${COMMON[i % 20]} e ${COMMON[(i + 5) % 20]}`),
    ],
    ["Cliente (VIP)", "vendas", people(RARE)],
    ["Nome de guerra", "efetivo", RARE.concat(RARE).slice(0, ROWS)],
    ["Entregue a", "pedidos", fill((i) => `${RARE[i % 20]} (porteiro)`)],
  ],
  sent: [
    ["Destino", "viagens", fill((i) => CITIES[i % 10])],
    ["Destino", "viagens", CITIES],
    ["Parceiro", "contratos", COMPANIES],
    ["Parceiro", "contratos", fill((i) => COMPANIES[i % 10])],
    [
      "Obra",
      "biblioteca",
      ["Dom Casmurro", "Vidas Secas", "Grande Sertão", "O Cortiço", "Iracema"],
    ],
    ["Hotel", "viagens", fill((i) => `Hotel ${CITIES[i % 10]}`)],
    ["Insumo", "compras", cycle("Farinha de Trigo", "Açúcar", "Sal Grosso")],
    ["Defeito", "garantia", cycle("Não liga", "Tela quebrada", "Bateria")],
    ["Sabor", "sorvetes", cycle("Morango", "Doce de Leite", "Flocos")],
    ["Aeroporto", "voos", cycle("GRU", "CGH", "SDU")],
    ["Cor", "estoque", cycle("Azul Marinho", "Verde", "Preto Fosco")],
    ["Situação do pedido", "pedidos", cycle("Pago", "Em Separação")],
  ],
}

function measure(columns: Partial<Record<Expected, Case[]>>) {
  const wrong: string[] = []
  for (const [expected, cases] of Object.entries(columns)) {
    for (const [title, table, cells] of cases) {
      const isSent = decide(title, table, cells).action === "keep"
      if (isSent !== (expected === "sent")) wrong.push(`${table}.${title}`)
    }
  }
  return wrong
}

test("the first list", () => {
  expect(measure(COLUMNS)).toEqual(["vendas.loja"])
})

test("the second list", () => {
  expect(measure(SECOND)).toEqual([
    ...["projetos.Equipe", "torneio.1º colocado"],
    // Masked without need: brands named after people, and a title that ends with "por".
    ...["produtos.Marca", "pedidos.Enviado por"],
  ])
})

test("the third list: rare names under titles that say nothing", () => {
  expect(measure(THIRD)).toEqual([
    ...["textos.Revisor", "Planilha2.Coluna B", "condominio.Morador"],
  ])
})

test("the fourth list", () => {
  expect(measure(FOURTH)).toEqual([
    // A rare first name alone, in lower case or with other words around it.
    ...["times.Capitão", "agenda.Babá", "concurso.Jurado 2"],
    ...["tarefas.Ligar para", "pedidos.Entregue a"],
    // Masked without need: companies.
    "contratos.Parceiro",
  ])
})
