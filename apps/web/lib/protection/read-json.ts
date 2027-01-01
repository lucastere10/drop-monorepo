import { ProtectionError } from "./errors"
import { decodeText } from "./read-csv"
import { toTable, type Cell, type RawTable } from "./table"

type Json = null | boolean | number | string | Json[] | { [key: string]: Json }
type JsonObject = { [key: string]: Json }

const isObject = (value: Json): value is JsonObject =>
  typeof value === "object" && value !== null && !Array.isArray(value)
const isListOfObjects = (value: Json): value is JsonObject[] =>
  Array.isArray(value) && value.length > 0 && value.every(isObject)

/** A list of objects, or an object where each list is a table. */
export function readJson(file_name: string, bytes: Uint8Array): RawTable[] {
  const data = parse(file_name, decodeText(file_name, bytes))
  if (Array.isArray(data) && data.length === 0) return []
  if (isListOfObjects(data)) return tablesOf(file_name, null, data)
  if (isObject(data)) {
    const lists = Object.entries(data).filter(([, v]) => isListOfObjects(v))
    const others = Object.entries(data).filter(
      ([, v]) => Array.isArray(v) && v.length > 0 && !isListOfObjects(v)
    )
    if (lists.length > 0 && others.length === 0) {
      return lists.flatMap(([name, rows]) =>
        tablesOf(file_name, name, rows as JsonObject[])
      )
    }
  }
  throw new ProtectionError(
    "ambiguous_file",
    `“${file_name}” não tem formato de tabela. Use uma lista de objetos, como [{"produto": "A", "valor": 10}].`,
    file_name
  )
}

function parse(file_name: string, text: string): Json {
  // `source` keeps the digits that a number cannot hold. Older browsers do not have it.
  const exact = (_key: string, value: Json, context?: { source?: string }) =>
    typeof value === "number" &&
    Number.isInteger(value) &&
    !Number.isSafeInteger(value) &&
    context?.source
      ? context.source
      : value
  try {
    return JSON.parse(
      text.replace(/^\ufeff/, ""),
      exact as Parameters<typeof JSON.parse>[1]
    )
  } catch {
    throw new ProtectionError(
      "unreadable_file",
      `“${file_name}” não é um JSON válido.`,
      file_name
    )
  }
}

function tablesOf(
  file_name: string,
  sheet: string | null,
  objects: JsonObject[]
): RawTable[] {
  const rows = objects.map((object) => new Map(flatten(file_name, object)))
  const header = [...new Set(rows.flatMap((row) => [...row.keys()]))]
  const table = toTable({ file_name, sheet }, [
    header,
    ...rows.map((row) => header.map((key) => row.get(key) ?? null)),
  ])
  return table ? [table] : []
}

/** `{"cliente": {"nome": "Ana"}}` becomes the column `cliente.nome`. */
function flatten(
  file_name: string,
  object: JsonObject,
  prefix = ""
): [string, Cell][] {
  return Object.entries(object).flatMap(([key, value]): [string, Cell][] => {
    const name = prefix + key
    if (isObject(value)) return flatten(file_name, value, `${name}.`)
    if (!Array.isArray(value)) return [[name, value]]
    if (value.every((item) => item === null || typeof item !== "object")) {
      return [[name, value.join("; ")]]
    }
    throw new ProtectionError(
      "ambiguous_file",
      `O campo “${name}” de “${file_name}” tem uma lista dentro de cada linha. Separe essa lista em outro arquivo.`,
      file_name
    )
  })
}
