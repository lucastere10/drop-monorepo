/** The five Vaga-lume files together, up to the bytes that reach the server. */
import { readdirSync, readFileSync, writeFileSync } from "node:fs"
import { createServer } from "node:http"
import type { AddressInfo } from "node:net"

import Papa from "papaparse"
import { beforeAll, expect, test } from "vitest"

import type { ProtectionProgress, ProtectionResult } from "@/lib/contracts"

import { protect } from "./protect"
import { sendProtected } from "./send"

const SAMPLES = "public/samples/vaga-lume"
const truth = JSON.parse(
  readFileSync("../../examples/vaga-lume/truth.json", "utf8")
)
const example = JSON.parse(
  readFileSync("../../contracts/examples/protected-upload.json", "utf8")
)

/** Parsed here with another reader, so a reading mistake does not hide itself. */
const people = Papa.parse<Record<string, string>>(
  readFileSync(`${SAMPLES}/clientes.csv`, "utf8"),
  { header: true, delimiter: ";", skipEmptyLines: true }
).data

let result: ProtectionResult
let body: string
const progress: ProtectionProgress[] = []
const tables = new Map<string, Record<string, string>[]>()

beforeAll(async () => {
  const files = readdirSync(SAMPLES).map(
    (name) => new File([readFileSync(`${SAMPLES}/${name}`)], name)
  )
  expect(files).toHaveLength(5)
  result = await protect(files, (step) => progress.push(step))

  for (const [id, blob] of result.files) {
    const rows = Papa.parse<Record<string, string>>(await blob.text(), {
      header: true,
      skipEmptyLines: true,
    }).data
    tables.set(id, rows)
  }

  const server = createServer((request, response) => {
    const chunks: Buffer[] = [Buffer.from(request.rawHeaders.join("\n"))]
    request.on("data", (chunk) => chunks.push(chunk))
    request.on("end", () => {
      body = Buffer.concat(chunks).toString("utf8")
      response.end(JSON.stringify({ id: "1", expires_at: "", tables: [] }))
    })
  })
  await new Promise<void>((resolve) => server.listen(0, resolve))
  const { port } = server.address() as AddressInfo
  await sendProtected(result, `http://localhost:${port}/api/uploads`)
  server.close()
  // examples/measure.py looks for people in it too, with another program.
  if (process.env.SAVE_SENT) writeFileSync(process.env.SAVE_SENT, body)
})

test("makes the six tables of the answer key", () => {
  const sizes = Object.fromEntries(
    result.manifest.tables.map((table) => [table.id, table.n_rows])
  )
  expect(sizes).toEqual(truth.tables)
  for (const [id, rows] of tables) expect(rows).toHaveLength(truth.tables[id])
})

test("writes the manifest of the contract example", () => {
  const byId = (a: { id: string }, b: { id: string }) =>
    a.id.localeCompare(b.id)
  expect(result.manifest.version).toBe(1)
  expect(result.manifest.tables.toSorted(byId)).toEqual(
    example.tables.toSorted(byId)
  )
})

test("no byte sent has a person in it", () => {
  const plain = (text: string) =>
    text.normalize("NFD").replace(/\p{M}/gu, "").toLowerCase()
  const sent = plain(body)
  const sentDigits = body.replace(/[.\-() ]/g, "")
  expect(sent).toContain("pessoa 0001")
  expect(body.length).toBeGreaterThan(400_000)

  for (const person of people) {
    for (const column of ["nome", "email", "cpf", "telefone"]) {
      expect(sent).not.toContain(plain(person[column]))
    }
    expect(sent).not.toContain(plain(person.nome).replaceAll(" ", "."))
    expect(sentDigits).not.toContain(person.cpf.replace(/\D/g, ""))
    expect(sentDigits).not.toContain(person.telefone.replace(/\D/g, ""))
  }

  const notes = new Set(people.map((p) => p.observacoes).filter(Boolean))
  expect(notes.size).toBeGreaterThan(3)
  for (const note of notes) {
    const parts = note.split(" ")
    for (let i = 0; i + 3 <= parts.length; i++) {
      expect(sent).not.toContain(plain(parts.slice(i, i + 3).join(" ")))
    }
  }
})

test("the files still link to each other", () => {
  const column = (ref: string) => {
    const [table, name] = ref.split(".")
    return tables.get(table)!.map((row) => row[name])
  }
  for (const [left, right] of truth.links) {
    const known = new Set(column(right))
    const lost = column(left).filter((value) => !known.has(value))
    const expected =
      left === "pedidos.id_cliente"
        ? truth.errors.orders_with_unknown_client.length
        : 0
    expect(lost).toHaveLength(expected)
  }
})

test("the nine clients registered twice keep one CPF token each", () => {
  const masked = tables.get("clientes")!
  const tokensOf = new Map<string, Set<string>>()
  people.forEach((person, i) => {
    const tokens = tokensOf.get(person.cpf) ?? new Set()
    tokensOf.set(person.cpf, tokens.add(masked[i].cpf))
  })
  expect(tokensOf.size).toBe(1200)
  expect(new Set([...tokensOf.values()].flatMap((s) => [...s])).size).toBe(1200)

  const counts = new Map<string, number>()
  for (const { cpf } of masked) counts.set(cpf, (counts.get(cpf) ?? 0) + 1)
  const repeated = [...counts].filter(([, n]) => n > 1).map(([cpf]) => cpf)
  expect(repeated.map((cpf) => result.originals.get(cpf)).toSorted()).toEqual(
    truth.errors.clients_registered_twice
  )
})

test("numbers and dates keep their value", () => {
  const source = Papa.parse<Record<string, string>>(
    readFileSync(`${SAMPLES}/pagamentos.csv`, "utf8"),
    { header: true, delimiter: ";", skipEmptyLines: true }
  ).data
  tables.get("pagamentos")!.forEach((row, i) => {
    const [day, month, year] = source[i].data.split("/")
    expect(row.data).toBe(`${year}-${month}-${day}`)
    expect(Number(row.valor)).toBe(Number(source[i].valor.replace(",", ".")))
  })
  const empty = tables.get("pedidos")!.filter((row) => row.nota === "")
  expect(empty).toHaveLength(truth.empty_ratings)
})

test("reports each step, with real values only for the screen", () => {
  const steps = progress.map((p) => p.step)
  expect(steps).toEqual([
    ...Array(5).fill("reading"),
    ...["searching", "found", "protected"],
  ])
  const found = progress.find((p) => p.step === "found")!
  expect(found.columns.map((c) => `${c.table}.${c.name}:${c.kind}`)).toEqual([
    "clientes.nome:name",
    "clientes.cpf:cpf",
    "clientes.email:email",
    "clientes.telefone:phone",
  ])
  expect(found.columns[0].samples[0]).toEqual({
    original: people[0].nome,
    masked: "Pessoa 0001",
  })
})
