import { ProtectionError } from "./errors"
import { readCsv } from "./read-csv"
import { readExcel } from "./read-excel"
import { readJson } from "./read-json"
import type { RawTable } from "./table"

const startsWith = (bytes: Uint8Array, ...start: number[]) =>
  start.every((byte, i) => bytes[i] === byte)

/** The content decides the format, because people rename files. */
export async function readFile(file: File): Promise<RawTable[]> {
  const { name } = file
  const bytes = new Uint8Array(await file.arrayBuffer())
  const tables = await readBytes(name, bytes)
  if (tables.every((table) => table.rows.length === 0)) {
    throw new ProtectionError(
      "empty_file",
      `“${name}” não tem linhas de dados.`,
      name
    )
  }
  return tables.filter((table) => table.rows.length > 0)
}

async function readBytes(name: string, bytes: Uint8Array): Promise<RawTable[]> {
  const refuse = (message: string) =>
    new ProtectionError("unsupported_format", message, name)

  if (startsWith(bytes, 0x50, 0x4b)) return readExcel(name, bytes)
  // The old Excel, and also any Excel file with a password.
  if (startsWith(bytes, 0xd0, 0xcf, 0x11, 0xe0)) {
    throw refuse(
      `“${name}” está no formato antigo do Excel ou tem senha. Salve como .xlsx, sem senha.`
    )
  }
  if (startsWith(bytes, 0x25, 0x50, 0x44, 0x46)) {
    throw refuse(`“${name}” é um PDF. Use CSV, Excel (.xlsx) ou JSON.`)
  }
  const start = new TextDecoder().decode(bytes.subarray(0, 200)).trimStart()
  // Some systems export a web page and call it .xls.
  if (/^<(!doctype|html|table|\?xml|meta|style)/i.test(start)) {
    throw refuse(
      `“${name}” é uma página da web salva como planilha. Abra no Excel e salve como .xlsx.`
    )
  }
  if (/\.json$/i.test(name)) return readJson(name, bytes)
  if (/\.(csv|txt|tsv)$/i.test(name)) return readCsv(name, bytes)
  throw refuse(`“${name}” não é CSV, Excel (.xlsx) nem JSON.`)
}
