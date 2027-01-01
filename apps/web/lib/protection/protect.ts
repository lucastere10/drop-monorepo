/** The whole protection, without the worker around it. */
import type {
  ColumnType,
  PersonalDataKind,
  ProtectedColumnPreview,
  ProtectedTable,
  ProtectedUpload,
  ProtectFiles,
} from "@/lib/contracts"

import { decide, type Decision } from "./columns"
import { ProtectionError } from "./errors"
import { identify, KnownNames, maskLabels } from "./mask"
import {
  findDocumentOrEmail,
  findPersonalData,
  type PersonalData,
} from "./patterns"
import { readFile } from "./read"
import { uniqueNames, where, type RawTable } from "./table"
import { Tokens } from "./tokens"
import {
  AmbiguousValue,
  fileHabits,
  toTexts,
  typeColumn,
  type FileHabits,
} from "./values"
import { nameKey } from "./words"
import { disarm, writeCsv } from "./write-csv"

type Column = {
  name: string
  decision: Decision
  cells: (string | null)[]
  type: ColumnType
  /** Row to what must be masked in it. */
  found: Map<number, PersonalData>
}
type Table = { raw: RawTable; id: string; names: string[]; columns: Column[] }

const SAMPLES = 4
const MAX_ID = 60

export const protect: ProtectFiles = async (files, onProgress) => {
  const raws: RawTable[] = []
  for (const file of files) {
    onProgress({ step: "reading", file_name: file.name })
    raws.push(...(await readFile(file)))
  }

  onProgress({ step: "searching" })
  const tokens = new Tokens()
  const known = new KnownNames()
  const habits = raws.map(columnsOf).map(fileHabits)
  const tables = raws.map((raw) => decideColumns(raw, known))
  tables.forEach((table, i) => locate(table, known, habits[i]))
  const sources = nameTables(tables, known, tokens)

  const previews = tables.flatMap((table) => previewColumns(table, tokens))
  onProgress({ step: "found", columns: previews })

  const manifest: ProtectedUpload = { version: 1, tables: [] }
  const texts = new Map<string, string>()
  tables.forEach((table, i) => {
    const { entry, csv } = maskTable(table, sources[i], tokens)
    manifest.tables.push(entry)
    texts.set(table.id, csv)
  })
  checkNothingLeft(manifest, texts)
  onProgress({ step: "protected", columns: previews })

  return {
    manifest,
    files: new Map(
      [...texts].map(([id, csv]) => [id, new Blob([csv], { type: "text/csv" })])
    ),
    originals: tokens.originals,
  }
}

const columnsOf = (raw: RawTable) =>
  raw.header.map((_, c) => toTexts(raw.rows.map((row) => row[c])))

const baseOf = (file_name: string) => file_name.replace(/\.[^.]+$/, "")
/** Names that Excel gives to a sheet say nothing about it. */
const isDefaultSheet = (sheet: string | null) =>
  !sheet || /^(planilha|plan|sheet|folha|tabela)\s*\d*$/i.test(sheet)

function decideColumns(raw: RawTable, known: KnownNames): Table {
  const label = isDefaultSheet(raw.sheet) ? baseOf(raw.file_name) : raw.sheet!
  const columns = columnsOf(raw).map((cells, c): Column => {
    const name = raw.header[c]
    const decision = decide(name, label, cells)
    if (decision.action === "protect" && decision.kind === "name") {
      for (const text of cells) if (text !== null) known.add(text)
    }
    return { name, decision, cells, type: "text", found: new Map() }
  })
  return { raw, id: "", names: raw.header, columns }
}

/** Finds what to mask, cell by cell, and gives the other columns their type. */
function locate(table: Table, known: KnownNames, habits: FileHabits) {
  for (const column of table.columns) {
    const { decision, cells, found } = column
    if (decision.action === "drop") continue
    if (decision.action === "protect") {
      cells.forEach((text, row) => {
        const data = text === null ? null : identify(decision.kind, text)
        if (data) found.set(row, data)
        else cells[row] = null
      })
      continue
    }

    const typed = typeOrExplain(table.raw, column, habits)
    const search = memo(
      (text: string) => findPersonalData(text) ?? known.find(text)
    )
    cells.forEach((text, row) => {
      const value = typed.values[row]
      const data =
        (text === null ? null : search(text)) ??
        (value === null ? null : search(value))
      if (data) found.set(row, data)
    })
    if (found.size > 0) continue
    column.type = typed.type
    column.cells = typed.values
  }
}

function typeOrExplain(raw: RawTable, column: Column, habits: FileHabits) {
  try {
    return typeColumn(column.cells, habits)
  } catch (error) {
    if (!(error instanceof AmbiguousValue)) throw error
    throw new ProtectionError(
      "ambiguous_file",
      `Na coluna “${column.name}” de ${where(raw)}, ${error.message} e tente de novo.`,
      raw.file_name
    )
  }
}

/** Gives each table its id, and takes people out of the names of files, sheets and columns. */
function nameTables(tables: Table[], known: KnownNames, tokens: Tokens) {
  const bases = [...new Set(tables.map(({ raw }) => baseOf(raw.file_name)))]
  const maskedBases = maskLabels(bases, known, tokens)
  const sheets = tables.map(({ raw }) => raw.sheet ?? "")
  const maskedSheets = maskLabels(sheets, known, tokens)

  const used = new Set(["manifest"])
  return tables.map((table, i) => {
    table.names = uniqueNames(maskLabels(table.raw.header, known, tokens))
    const base = baseOf(table.raw.file_name)
    const maskedBase = maskedBases[bases.indexOf(base)]
    const sheet = maskedSheets[i]
    const both = toId(`${maskedBase}_${sheet}`)
    const wanted = isDefaultSheet(table.raw.sheet)
      ? toId(maskedBase)
      : /^\d+$/.test(sheet)
        ? both
        : toId(sheet)
    const options = [wanted, both]
    let id = options.find((option) => !used.has(option)) ?? wanted
    for (let n = 2; used.has(id); n++) id = `${wanted}_${n}`
    used.add(id)
    table.id = id
    return {
      file_name: maskedBase + table.raw.file_name.slice(base.length),
      sheet: table.raw.sheet === null ? null : sheet,
    }
  })
}

const toId = (text: string) =>
  nameKey(text)
    .replace(/[^a-z0-9]+/g, "_")
    .slice(0, MAX_ID)
    .replace(/^_+|_+$/g, "") || "tabela"

function kindOf({ decision, found }: Column): PersonalDataKind | null {
  if (found.size === 0) return null
  if (decision.action === "protect") return decision.kind
  const counts = new Map<PersonalDataKind, number>()
  for (const { kind } of found.values()) {
    counts.set(kind, (counts.get(kind) ?? 0) + 1)
  }
  return [...counts].sort((a, b) => b[1] - a[1])[0][0]
}

function previewColumns(
  table: Table,
  tokens: Tokens
): ProtectedColumnPreview[] {
  return table.columns.flatMap((column, c) => {
    const kind = kindOf(column)
    if (!kind) return []
    const samples = new Map<string, string>()
    for (const [row, data] of column.found) {
      if (samples.size === SAMPLES) break
      const original = column.cells[row]!
      samples.set(tokens.for(data.kind, data.key, original), original)
    }
    return {
      table: table.id,
      name: table.names[c],
      kind,
      samples: [...samples].map(([masked, original]) => ({ original, masked })),
    }
  })
}

function maskTable(
  table: Table,
  source: ProtectedTable["source"],
  tokens: Tokens
): { entry: ProtectedTable; csv: string } {
  const { raw, id, names, columns } = table
  const sent: { name: string; cells: (string | null)[] }[] = []
  const entry: ProtectedTable = {
    id,
    source,
    n_rows: raw.rows.length,
    columns: [],
    dropped_columns: [],
  }
  columns.forEach((column, c) => {
    const name = names[c]
    if (column.decision.action === "drop") {
      const { reason } = column.decision
      entry.dropped_columns.push({ name, reason })
      return
    }
    const cells = column.cells.map((text, row) => {
      const data = column.found.get(row)
      if (data && text !== null) return tokens.for(data.kind, data.key, text)
      return text !== null && column.type === "text" ? disarm(text) : text
    })
    const kind = kindOf(column)
    entry.columns.push({
      name,
      type: column.type,
      protection: kind && { kind, masked_values: column.found.size },
    })
    sent.push({ name, cells })
  })
  if (sent.length === 0) {
    throw new ProtectionError(
      "empty_file",
      `Em ${where(raw)} só há texto livre, dados pessoais sem código ou colunas vazias, e isso não é enviado.`,
      raw.file_name
    )
  }
  const csv = writeCsv(
    sent.map(({ name }) => name),
    sent.map(({ cells }) => cells)
  )
  return { entry, csv }
}

/** The API makes this same check. Here it stops the upload before any byte leaves. */
function checkNothingLeft(
  manifest: ProtectedUpload,
  texts: Map<string, string>
) {
  for (const text of [JSON.stringify(manifest), ...texts.values()]) {
    for (const line of text.split("\n")) {
      if (findDocumentOrEmail(line)) {
        throw new ProtectionError(
          "not_protected",
          "Um dado pessoal não pôde ser mascarado, e por isso nada foi enviado."
        )
      }
    }
  }
}

function memo<T>(compute: (text: string) => T): (text: string) => T {
  const results = new Map<string, T>()
  return (text) => {
    if (!results.has(text)) results.set(text, compute(text))
    return results.get(text)!
  }
}
