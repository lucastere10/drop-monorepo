import Papa from "papaparse"
import { expect, test } from "vitest"

import type { ProtectionErrorCode } from "./errors"
import { protect } from "./protect"
import { xlsx } from "./xlsx-fixture"

const csv = (text: string, name = "dados.csv") => new File([text], name)

/** The tables as the API receives them: column types and rows. */
async function read(...files: File[]) {
  const { manifest, files: blobs } = await protect(files, () => {})
  const tables = []
  for (const table of manifest.tables) {
    const text = await blobs.get(table.id)!.text()
    const [header, ...rows] = Papa.parse<string[]>(text.trimEnd(), {
      delimiter: ",",
    }).data
    expect(header).toEqual(table.columns.map((column) => column.name))
    expect(rows).toHaveLength(table.n_rows)
    tables.push({
      id: table.id,
      types: Object.fromEntries(table.columns.map((c) => [c.name, c.type])),
      rows,
      dropped: table.dropped_columns,
    })
  }
  return tables
}
const readOne = async (file: File) => (await read(file))[0]

const expectError = (file: File, code: ProtectionErrorCode, message: RegExp) =>
  expect(protect([file], () => {})).rejects.toMatchObject({
    code,
    message: expect.stringMatching(message),
  })

test.each([
  [";", "1.234,56", "0,5"],
  ["\t", "1.234,56", "0,5"],
  ["|", "1234,56", "0,5"],
  [",", "1234.56", "0.5"],
  [",", '"1,234.56"', "0.5"],
  [",", '"1.234,56"', '"0,5"'],
])("reads %j with %j", async (d, big, small) => {
  const text = [`sku${d}preco`, `A1${d}${big}`, `A2${d}${small}`].join("\r\n")
  expect(await readOne(csv(text))).toMatchObject({
    types: { sku: "text", preco: "decimal" },
    rows: [
      ["A1", "1234.56"],
      ["A2", "0.5"],
    ],
  })
})

test("reads UTF-8, UTF-8 with mark, UTF-16 and Latin-1 the same way", async () => {
  const text = "cidade;canal\nSão Paulo;balcão\nGoiânia;site\n"
  const latin1 = new Uint8Array([...text].map((c) => c.charCodeAt(0)))
  const utf16 = new Uint8Array(Buffer.from("\ufeff" + text, "utf16le"))
  for (const bytes of [text, "\ufeff" + text, latin1, utf16]) {
    const table = await readOne(new File([bytes], "a.csv"))
    expect(table.types).toEqual({ cidade: "text", canal: "text" })
    expect(table.rows[0]).toEqual(["São Paulo", "balcão"])
  }
})

test("reads Brazilian and ISO dates", async () => {
  const table = await readOne(
    csv(
      "br;iso;hora;curta;utc;mes\n" +
        "05/04/2026;2026-04-05;05/04/2026 08:30;5/4/26;2026-04-05T10:00:00Z;abr/26\n" +
        "25/12/2026;2026-12-25;25/12/2026 18:05;25/12/26;2026-12-25T10:00:00Z;dez/26\n"
    )
  )
  expect(table.types).toEqual({
    ...{ br: "date", iso: "date", hora: "datetime", curta: "date" },
    ...{ utc: "datetime", mes: "text" },
  })
  expect(table.rows[0]).toEqual([
    ...["2026-04-05", "2026-04-05", "2026-04-05T08:30:00", "2026-04-05"],
    ...["2026-04-05T10:00:00", "abr/26"],
  ])
})

test("reads month first only when the file proves it", async () => {
  const proven = await readOne(
    csv("a;b\n04/25/2026;04/05/2026\n04/05/2026;04/06/2026")
  )
  expect(proven.rows).toEqual([
    ["2026-04-25", "2026-04-05"],
    ["2026-04-05", "2026-04-06"],
  ])
  const open = await readOne(csv("a;b\n04/05/2026;x"))
  expect(open.rows[0][0]).toBe("2026-05-04")
  await expectError(
    csv("a;b\n25/04/2026;x\n04/25/2026;y"),
    "ambiguous_file",
    /dia antes do mês/
  )
})

test("codes with zeros on the left stay text", async () => {
  const table = await readOne(
    csv(
      "cep;loja;nfe\n01310100;007;35260112345678000195550010000000011234567890\n20040002;012;1"
    )
  )
  expect(table.types).toEqual({ cep: "text", loja: "text", nfe: "text" })
  expect(table.rows[0][0]).toBe("01310100")
  expect(table.rows[0][1]).toBe("007")
})

test("keeps negatives as numbers and disarms formulas", async () => {
  const table = await readOne(
    csv(
      'saldo;ajuste;nota\n-5,20;-3;"=HYPERLINK(""http://x"")"\n(1.234,50);4;@soma\n7,00;-1;-5\n'
    )
  )
  expect(table.types).toMatchObject({ saldo: "decimal", ajuste: "integer" })
  expect(table.rows).toEqual([
    ["-5.20", "-3", '\'=HYPERLINK("http://x")'],
    ["-1234.50", "4", "'@soma"],
    ["7.00", "-1", "-5"],
  ])
})

test("currency, percent and missing values", async () => {
  const table = await readOne(
    csv("a;b;c;d\nR$ 1.234;12,5%;n/d;sim\nR$ 950;3%;10;n/d\n-;0%;#N/D;não")
  )
  expect(table.types).toMatchObject({
    a: "integer",
    b: "decimal",
    c: "integer",
  })
  expect(table.rows).toEqual([
    ["1234", "12.5", "", "sim"],
    ["950", "3", "10", "n/d"],
    ["", "0", "", "não"],
  ])
})

test("a number with two readings uses the rest of the file, or is refused", async () => {
  const clear = await readOne(csv("km;valor\n1.234;10,50\n2.345;3,20"))
  expect(clear.rows[0]).toEqual(["1234", "10.50"])
  const point = await readOne(csv("km,valor\n1.234,10.50\n2.345,3.20"))
  expect(point.rows[0]).toEqual(["1.234", "10.50"])
  await expectError(
    csv("km;loja\n1.234;A\n2.345;B"),
    "ambiguous_file",
    /“km”.*1\.234.*1234 ou 1 vírgula 234/
  )
})

test("lines that do not match the titles are refused, with the line number", async () => {
  await expectError(
    csv('a;b;c\n1;"x\ny";3\n1;2\n'),
    "ambiguous_file",
    /linha 4 .* 2 colunas.* são 3/
  )
  await expectError(csv("a;b\n1;2\n1;2;3"), "ambiguous_file", /linha 3/)
  await expectError(csv('a;b\n1;"x\n2;y\n3;z'), "ambiguous_file", /aspas/)
})

test("one broken line does not change which delimiter is used", async () => {
  const rows = Array.from({ length: 50 }, (_, i) => `${i};12,50;x`)
  await expectError(
    csv(["id;valor, R$;nome", ...rows, "9;1,5"].join("\n")),
    "ambiguous_file",
    /linha 52/
  )
})

test("decides between two delimiters, or refuses", async () => {
  const list = await readOne(csv("local;nota\nRecife, PE;5\nNatal, RN;4"))
  expect(list.rows[0]).toEqual(["Recife, PE", "5"])
  await expectError(
    csv("a,b;c\n1,2;3\n4,5;6"),
    "ambiguous_file",
    /separa as colunas/
  )
})

test("a single column is fine, and a title above commas is refused", async () => {
  expect((await readOne(csv("valor\n12,50\n13,20"))).rows).toEqual([
    ["12.50"],
    ["13.20"],
  ])
  const gaps = await readOne(csv("nota,x\n5,\n,\n4,\n"))
  expect(gaps.rows).toHaveLength(2)
  await expectError(
    csv("Vendas do mês\nid,canal\n1,site\n2,loja"),
    "ambiguous_file",
    /separa as colunas/
  )
})

test("ignores the title above the table and the total below it", async () => {
  const table = await readOne(
    csv(
      "Relatório de vendas, 2026;;\n;;\nloja;mes;valor\nA;jan;10,5\nB;jan;20\nTotal;;30,5\n"
    )
  )
  expect(table.types).toEqual({ loja: "text", mes: "text", valor: "decimal" })
  expect(table.rows).toEqual([
    ["A", "jan", "10.5"],
    ["B", "jan", "20"],
  ])
})

test("a file without titles is refused instead of sending a person as a title", async () => {
  await expectError(
    csv("Ana Lima;1200,50\nRui Sá;900,00"),
    "ambiguous_file",
    /títulos/
  )
  await expectError(
    csv("Ana Lima;ana@example.com\nRui;rui@example.com"),
    "ambiguous_file",
    /títulos/
  )
  await expectError(
    csv("Ana Lima;Recife\nRui Sá;Recife\nAna Lima;Natal"),
    "ambiguous_file",
    /títulos/
  )
  const years = await readOne(csv("loja;2025;2026\nA;10;20\nB;30;40"))
  expect(years.types).toEqual({
    loja: "text",
    2025: "integer",
    2026: "integer",
  })
})

test("reads every sheet of an Excel file, with formats", async () => {
  const day = 46115 // 03/04/2026
  const tables = await read(
    xlsx("loja.xlsx", {
      Vendas: {
        rows: [
          ["Relatório de vendas", null, null, null, null, null],
          ["cod", "data", "quando", "turno", "valor", "cep"],
          [
            { value: 42, format: "00000" },
            { value: day, format: "dd/mm/yyyy" },
            { value: day + 0.4375, format: "dd/mm/yyyy hh:mm" },
            { value: 0.5, format: "hh:mm" },
            0.1 + 0.2,
            { value: 1310100, format: "00000-000" },
          ],
          [
            { value: 7, format: "00000" },
            { value: day + 1, format: "dd/mm/yyyy" },
            { value: day + 1.5, format: "dd/mm/yyyy hh:mm" },
            { value: 1.25, format: "[h]:mm" },
            -5,
            { value: 20040002, format: "00000-000" },
          ],
        ],
        merged: ["A1:F1"],
      },
      Vazia: { rows: [] },
      Planilha3: {
        rows: [
          ["regiao", "loja", "aberta"],
          ["Sul", "A", true],
          [null, "B", false],
        ],
        merged: ["A2:A3"],
      },
    })
  )
  expect(tables.map((t) => t.id)).toEqual(["vendas", "loja"])
  expect(tables[0].types).toEqual({
    ...{ cod: "text", data: "date", quando: "datetime", turno: "text" },
    ...{ valor: "decimal", cep: "text" },
  })
  expect(tables[0].rows).toEqual([
    [
      "00042",
      "2026-04-03",
      "2026-04-03T10:30:00",
      "12:00:00",
      "0.3",
      "01310100",
    ],
    [
      "00007",
      "2026-04-04",
      "2026-04-04T12:00:00",
      "30:00:00",
      "-5",
      "20040002",
    ],
  ])
  expect(tables[1].rows).toEqual([
    ["Sul", "A", "true"],
    ["Sul", "B", "false"],
  ])
})

test("Excel sheets that are not one table are refused", async () => {
  await expectError(
    xlsx("a.xlsx", {
      v: {
        rows: [
          ["loja", "Vendas", null],
          [null, "jan", "fev"],
          ["A", 1, 2],
        ],
        merged: ["B1:C1"],
      },
    }),
    "ambiguous_file",
    /mescladas/
  )
  await expectError(
    xlsx("a.xlsx", {
      v: {
        rows: [
          ...[
            ["loja", "valor"],
            ["A", 1],
            ["B", 2],
            [null, null],
          ],
          ...[
            ["vendedor", "meta"],
            ["C", 3],
          ],
        ],
      },
    }),
    "ambiguous_file",
    /mais de uma tabela/
  )
})

test("reads JSON, and keeps digits that a number cannot hold", async () => {
  const list = new File(
    [
      '[{"id": 1, "loja": {"uf": "SP"}, "nfe": 35260112345678901234}, {"id": 2, "tags": ["a", "b"]}]',
    ],
    "a.json"
  )
  expect(await readOne(list)).toMatchObject({
    types: { id: "integer", "loja.uf": "text", nfe: "text", tags: "text" },
    rows: [
      ["1", "SP", "35260112345678901234", ""],
      ["2", "", "", "a; b"],
    ],
  })
  const many = new File(
    ['{"vendas": [{"v": 1.5}], "lojas": [{"uf": "SP"}], "pagina": 1}'],
    "b.json"
  )
  expect((await read(many)).map((t) => t.id)).toEqual(["vendas", "lojas"])
  await expectError(
    new File(['{"a": 1}'], "c.json"),
    "ambiguous_file",
    /lista de objetos/
  )
  await expectError(
    new File(["{a"], "c.json"),
    "unreadable_file",
    /JSON válido/
  )
  await expectError(
    new File(['[{"id": 1, "itens": [{"sku": "A"}]}]'], "c.json"),
    "ambiguous_file",
    /“itens”/
  )
})

test("files that cannot be read give a clear error", async () => {
  const old = new Uint8Array([0xd0, 0xcf, 0x11, 0xe0, 0xa1])
  await expectError(
    new File([old], "a.xls"),
    "unsupported_format",
    /\.xlsx, sem senha/
  )
  await expectError(
    csv("PK\x03\x04lixo", "a.xlsx"),
    "unreadable_file",
    /corrompido/
  )
  await expectError(csv("%PDF-1.7", "a.csv"), "unsupported_format", /PDF/)
  await expectError(
    csv("<html><table>", "a.xls"),
    "unsupported_format",
    /página da web/
  )
  await expectError(
    csv("a;b\n\u0000\u0001;2"),
    "unreadable_file",
    /não é um arquivo de texto/
  )
  await expectError(csv("a;b\n"), "empty_file", /linhas de dados/)
  await expectError(csv(""), "empty_file", /linhas de dados/)
  await expectError(csv("x", "foto.png"), "unsupported_format", /não é CSV/)
  const mixed = new Uint8Array([
    ...Buffer.from("cidade;x\nSão;1\nBel"),
    0xe9,
    0x6d,
    0x3b,
    0x32,
  ])
  await expectError(
    new File([mixed], "a.csv"),
    "unreadable_file",
    /codificações/
  )
})

test("the same text typed with and without composed accents still links", async () => {
  const [a, b] = await read(
    csv("cidade;x\nSão Paulo;1", "a.csv"),
    csv("cidade;y\nSa\u0303o Paulo;2", "b.csv")
  )
  expect(a.rows[0][0]).toBe(b.rows[0][0])
})
