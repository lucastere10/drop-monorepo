import { readdirSync, readFileSync } from "node:fs"

import Papa from "papaparse"
import { expect, test } from "vitest"

import { isCpf } from "./patterns"
import { protect } from "./protect"
import { toForm } from "./send"
import { xlsx } from "./xlsx-fixture"

const csv = (text: string, name = "dados.csv") => new File([text], name)

async function run(...files: File[]) {
  const result = await protect(files, () => {})
  const tables = await Promise.all(
    result.manifest.tables.map(async (table) => ({
      ...table,
      rows: Papa.parse<Record<string, string>>(
        await result.files.get(table.id)!.text(),
        { header: true, skipEmptyLines: true }
      ).data,
    }))
  )
  const kinds = Object.fromEntries(
    tables.flatMap((t) => t.columns.map((c) => [c.name, c.protection?.kind]))
  )
  const dropped = tables.flatMap((t) => t.dropped_columns.map((c) => c.name))
  const sent = await new Response(toForm(result)).text()
  return { ...result, tables, kinds, dropped, sent }
}

test("one person typed in different ways has one token in every file", async () => {
  const { tables } = await run(
    csv(
      "nome;cpf;email;fone\n" +
        "José  da Silva;000.000.304-22;Jose@Example.com;(11) 98765-4321\n" +
        "Ana Lima;529.982.247-25;ana@example.com;(21) 3456-7890\n",
      "clientes.csv"
    ),
    // A spreadsheet took the zeros off the CPF.
    xlsx("vendas.xlsx", {
      vendas: {
        rows: [
          ["Cliente", "CPF", "E-mail", "Celular", "valor"],
          ["ANA LIMA", 52998224725, "ana@example.com ", "+55 21 3456-7890", 10],
          ["jose da silva", 30422, "jose@example.com", "11987654321", 20],
        ],
      },
    })
  )
  const [clients, sales] = tables.map((t) => t.rows)
  expect(Object.values(sales[1]).slice(0, 4)).toEqual(Object.values(clients[0]))
  expect(Object.values(sales[0]).slice(0, 4)).toEqual(Object.values(clients[1]))
  expect(clients[0]).toEqual({
    ...{ nome: "Pessoa 0001", cpf: "CPF 0001" },
    ...{ email: "E-mail 0001", fone: "Telefone 0001" },
  })
})

test("names of products, cities and companies are not people", async () => {
  const { kinds } = await run(
    csv(
      "nome;preco\nLuminária Externa;10,5\nAbajur Smart;20,5",
      "produtos.csv"
    ),
    csv("nome do produto;nome_cidade\nCamiseta;Recife\nBoné;Natal"),
    csv("nome;uf\nRecife;PE\nSão Paulo;SP", "cidades.csv"),
    csv(
      "fornecedor;nome_fantasia\nFornecedor A;Casa Clara\nFornecedor B;Loja Sol"
    )
  )
  expect(new Set(Object.values(kinds))).toEqual(new Set([undefined]))
})

test("`nome` alone is a person, even one that no list knows", async () => {
  const { kinds, sent } = await run(
    csv("nome;nota\nYolotzin Ferraz;5\nKwame Osei;4")
  )
  expect(kinds).toEqual({ nome: "name", nota: undefined })
  expect(sent).not.toMatch(/Yolotzin|Kwame/)
})

test("a code for the client is not a name", async () => {
  const { kinds, tables } = await run(
    csv("cliente;tipo_cliente;vendedor\nC0001;novo;12\nC0002;antigo;7\n")
  )
  expect(new Set(Object.values(kinds))).toEqual(new Set([undefined]))
  expect(tables[0].rows[0].cliente).toBe("C0001")
})

test("codes of 11 digits that are not a CPF are sent as they are", async () => {
  const codes = Array.from({ length: 2000 }, (_, i) =>
    String(10_000_019_900 + i * 7)
  )
  const valid = codes.filter(isCpf)
  const invalid = codes.filter((code) => !isCpf(code))
  expect(valid.length).toBeGreaterThan(0)

  const clean = await run(
    csv(["pedido;x", ...invalid.map((c) => `${c};a`)].join("\n"))
  )
  expect(clean.kinds).toEqual({ pedido: undefined, x: undefined })
  expect(clean.tables[0].columns[0].type).toBe("integer")
  expect(clean.tables[0].rows.map((row) => row.pedido)).toEqual(invalid)

  // About 1 in 100 passes the check by chance. Those cells are masked, and only those.
  const mixed = await run(
    csv(["pedido;x", ...codes.map((c) => `${c};a`)].join("\n"))
  )
  expect(mixed.tables[0].columns[0]).toEqual({
    name: "pedido",
    type: "text",
    protection: { kind: "cpf", masked_values: valid.length },
  })
  expect(valid.length / codes.length).toBeLessThan(0.02)
})

test("finds personal data under any title", async () => {
  const { kinds, tables } = await run(
    csv(
      "documento;campo1;campo2;quem\n" +
        "529.982.247-25;a@example.com;(11) 98765-4321;Ana Lima\n" +
        "11.222.333/0001-81;b@example.com;(21) 98765-4321;Bruno Sá\n" +
        "123;c@example.com;(31) 98765-4321;Carla Dias\n"
    )
  )
  expect(kinds).toEqual({
    ...{ documento: "cpf", campo1: "email", campo2: "phone", quem: "name" },
  })
  // In a column of documents, one typed wrong is masked too.
  expect(tables[0].rows.map((row) => row.documento)).toEqual([
    ...["CPF 0001", "CNPJ 0001", "CPF 0002"],
  ])
})

test("masks the whole cell when a document is in the middle of a text", async () => {
  const { tables, sent } = await run(
    csv(
      "razao_social;uf\nPadaria Sol Ltda;SP\nRUI SA 52998224725;SP\nLoja Mar;RJ\nCasa Lua;RJ"
    )
  )
  expect(tables[0].rows[1].razao_social).toBe("CPF 0001")
  expect(tables[0].rows[0].razao_social).toBe("Padaria Sol Ltda")
  expect(sent).not.toContain("RUI")
})

test("a known name is masked outside its column", async () => {
  const { tables, sent } = await run(
    csv("nome;x\nYolotzin Ferraz;1\nKwame Osei;2", "clientes.csv"),
    csv(
      "pedido;etiqueta\n1;Entrega YOLOTZIN FERRAZ\n2;Balcão\n3;Site",
      "pedidos.csv"
    )
  )
  expect(tables[1].rows[0].etiqueta).toBe(tables[0].rows[0].nome)
  expect(tables[1].rows[1].etiqueta).toBe("Balcão")
  expect(sent.toLowerCase()).not.toContain("yolotzin")
})

test("people in the names of files, sheets and columns are masked", async () => {
  const { manifest, sent } = await run(
    xlsx("vendas_ana_lima.xlsx", {
      Bruno: {
        rows: [
          ["mes", "total"],
          ["jan", 1],
        ],
      },
      Carla: {
        rows: [
          ["mes", "total"],
          ["jan", 2],
        ],
      },
      Março: {
        rows: [
          ["mes", "Davi", "Elisa"],
          ["jan", 2, 3],
        ],
      },
    }),
    csv("a;b\nx;1", "52998224725.csv")
  )
  expect(sent).not.toMatch(/ana|lima|bruno|carla|davi|elisa|52998224725/i)
  expect(manifest.tables.map((t) => t.id)).toEqual([
    ...["pessoa_0002", "pessoa_0003", "marco", "cpf_0001"],
  ])
  expect(manifest.tables[0].source.file_name).toBe("vendas Pessoa 0001.xlsx")
})

test("columns that are not sent say why", async () => {
  const { manifest, kinds, sent } = await run(
    csv(
      "obs;rg;endereco;parecer final;vazia;resposta;motivo;entregar em;extrato\n" +
        "ok;12.345.678-9;Rua A, 10;;;Concordo;O cliente Rui ligou e pediu troca.;Av. Brasil, 5;PIX RECEBIDO RUI SA\n" +
        "vip;98.765.432-1;Rua B, 20;;;Discordo;Atraso.;Rua Chile, 8;TARIFA MENSAL\n"
    )
  )
  const [{ dropped_columns }] = manifest.tables
  expect(
    Object.fromEntries(dropped_columns.map((c) => [c.name, c.reason]))
  ).toEqual({
    ...{ obs: "free_text", motivo: "free_text" },
    ...{ rg: "personal_data", endereco: "personal_data" },
    ...{ "entregar em": "personal_data", extrato: "personal_data" },
    ...{ "parecer final": "empty", vazia: "empty" },
  })
  expect(kinds).toEqual({ resposta: undefined })
  expect(sent).not.toMatch(/12\.345|Rua|Brasil|RUI|Rui/)
})

test("a list of long answers is a category, not free text", async () => {
  const answers = ["Ensino médio completo ou em andamento hoje", "Superior"]
  const rows = Array.from({ length: 20 }, (_, i) => `${i};${answers[i % 2]}`)
  const { dropped, kinds } = await run(
    csv(["id;escolaridade", ...rows].join("\n"))
  )
  expect(dropped).toEqual([])
  expect(kinds).toHaveProperty("escolaridade", undefined)
})

test("`não informado` is empty, not a person", async () => {
  const { tables } = await run(
    csv("cliente;x\nRui Sá;1\nNão informado;2\n-;3\nRui Sa;4")
  )
  expect(tables[0].rows.map((row) => row.cliente)).toEqual([
    ...["Pessoa 0001", "", "", "Pessoa 0001"],
  ])
  expect(tables[0].columns[0].protection).toEqual({
    kind: "name",
    masked_values: 2,
  })
})

test("the other samples of the site have no personal data", async () => {
  const names = readdirSync("public/samples").filter((name) =>
    name.endsWith(".csv")
  )
  expect(names).toHaveLength(5)
  const { tables, dropped } = await run(
    ...names.map((name) =>
      csv(readFileSync(`public/samples/${name}`, "utf8"), name)
    )
  )
  expect(dropped).toEqual([])
  for (const { columns } of tables) {
    for (const column of columns) expect(column.protection).toBeNull()
  }
})

test("the map to the original values is not sent", async () => {
  const { originals, sent, manifest } = await run(
    csv("nome;x\nRui Sá;1\nAna Lima;2")
  )
  expect([...originals]).toEqual([
    ["Pessoa 0001", "Rui Sá"],
    ["Pessoa 0002", "Ana Lima"],
  ])
  expect(sent).not.toMatch(/Rui|Ana|originals/)
  expect(Object.keys(manifest)).toEqual(["version", "tables"])
})

test("a person named in the file name keeps the name typed in the cells", async () => {
  const csv = "cliente,valor\nAna Lima,10\nBruno Alves,20\n"
  const { manifest, originals } = await protect(
    [new File([csv], "vendas da Ana Lima.csv")],
    () => {}
  )
  const token = [...originals].find(([, original]) => original === "Ana Lima")?.[0]
  expect(token).toMatch(/^Pessoa \d{4}$/)
  expect(manifest.tables[0].source.file_name).toContain(token)
  expect([...originals.values()].sort()).toEqual(["Ana Lima", "Bruno Alves"])
})
