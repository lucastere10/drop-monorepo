import Papa from "papaparse"

import { ProtectionError } from "./errors"
import { toTable, type RawTable } from "./table"

const COMMA = ","
const DELIMITERS = [";", "\t", "|", COMMA] as const
type Delimiter = (typeof DELIMITERS)[number]
const NAMES: Record<Delimiter, string> = {
  ";": "ponto e vírgula",
  "\t": "tabulação",
  "|": "barra",
  ",": "vírgula",
}
/** Never in the text: `decodeText` refuses control characters. */
const NO_DELIMITER = "\u001f"
const SAMPLE_ROWS = 300

export function readCsv(file_name: string, bytes: Uint8Array): RawTable[] {
  let text = decodeText(file_name, bytes)
  const hint = /^sep=(.)\r?\n/i.exec(text)
  if (hint) text = text.slice(hint[0].length)
  const delimiter =
    DELIMITERS.find((d) => d === hint?.[1]) ?? findDelimiter(file_name, text)

  const { data: rows, errors } = Papa.parse<string[]>(text, {
    delimiter: delimiter ?? NO_DELIMITER,
  })
  if (errors.some((error) => error.type === "Quotes")) {
    throw new ProtectionError(
      "ambiguous_file",
      `“${file_name}” tem aspas que abrem e não fecham, e isso junta várias linhas em uma. Corrija e tente de novo.`,
      file_name
    )
  }
  checkWidths(file_name, rows, delimiter)
  const grid = rows.map((row) => row.map((cell) => cell.trim()))
  const table = toTable({ file_name, sheet: null }, grid)
  return table ? [table] : []
}

/** UTF-8 and UTF-16 announce themselves. Anything else is Latin-1, as Excel saves in Brazil. */
export function decodeText(file_name: string, bytes: Uint8Array): string {
  const unreadable = (why: string) =>
    new ProtectionError("unreadable_file", `“${file_name}” ${why}`, file_name)

  let text: string
  if (bytes[0] === 0xff && bytes[1] === 0xfe) {
    text = new TextDecoder("utf-16le").decode(bytes)
  } else if (bytes[0] === 0xfe && bytes[1] === 0xff) {
    text = new TextDecoder("utf-16be").decode(bytes)
  } else {
    try {
      text = new TextDecoder("utf-8", { fatal: true }).decode(bytes)
    } catch {
      text = new TextDecoder("windows-1252").decode(bytes)
      // "Ã£" is how "ã" in UTF-8 looks when read as Latin-1.
      if (/Ã[\u0080-\u00bf\u0152-\u2122]/.test(text)) {
        throw unreadable(
          "mistura duas codificações de texto, e os acentos sairiam errados. Salve de novo como CSV UTF-8."
        )
      }
    }
  }
  if (/[\u0000-\u0008\u000e-\u001f\u0080-\u009f]/.test(text)) {
    throw unreadable("não é um arquivo de texto. Salve de novo como CSV.")
  }
  return text
}

const sample = (text: string, delimiter: Delimiter) =>
  Papa.parse<string[]>(text, { delimiter, preview: SAMPLE_ROWS }).data

const isBlank = (row: string[]) => row.every((cell) => cell.trim() === "")

/** Returns null when the file has a single column. */
function findDelimiter(file_name: string, text: string): Delimiter | null {
  const fits = DELIMITERS.map((delimiter) => ({
    delimiter,
    rows: dataRows(sample(text, delimiter), delimiter),
  })).filter(({ rows }) => rows.length > 0 && rows[0].length > 1)
  const isPerfect = ({ rows }: (typeof fits)[number]) =>
    rows.every((row) => row.length === rows[0].length)

  const perfect = fits.filter(isPerfect)
  const [best, ...others] = perfect
  if (best && best.delimiter !== COMMA) {
    const clear = others.every(
      ({ delimiter }) => delimiter === COMMA && hasOnlyNormalCommas(best.rows)
    )
    if (clear) return best.delimiter
    throw unclearDelimiter(file_name)
  }
  // With "12,50" in every line, a comma can fit by chance a file that has another delimiter.
  const likely = fits.filter(
    ({ delimiter, rows }) =>
      delimiter !== COMMA || !mostHaveOtherDelimiter(rows)
  )
  if (best && likely.includes(best)) return best.delimiter
  if (likely.length > 0) {
    // Some line is broken. With the likely delimiter, the next step says which one.
    const share = ({ rows }: (typeof fits)[number]) =>
      rows.filter((row) => row.length === rows[0].length).length / rows.length
    return likely.reduce((a, b) => (share(b) > share(a) ? b : a)).delimiter
  }
  // A title above a table with commas looks like a single column with commas in the text.
  const [, ...below] = sample(text, COMMA).filter((row) => !isBlank(row))
  const looksLikeTable =
    below.length > 0 &&
    below.every((row) => row.length > 1 && row.length === below[0].length) &&
    !below.every((row) => /^-?\d+,\d+$/.test(row.join(",").trim()))
  if (looksLikeTable) throw unclearDelimiter(file_name)
  return null
}

const mostHaveOtherDelimiter = (rows: string[][]) =>
  rows.filter((row) => row.some((cell) => /[;\t|]/.test(cell))).length >
  rows.length / 2

/** Without the title above the table. */
function dataRows(rows: string[][], delimiter: Delimiter): string[][] {
  const filled = rows.filter((row) => !isBlank(row))
  if (delimiter === COMMA) return filled
  const isTitle = (row: string[]) =>
    row.filter((cell) => cell.trim() !== "").length === 1 &&
    !/[\t|]/.test(row.join(""))
  const start = filled.findIndex((row) => !isTitle(row))
  return start < 0 ? [] : filled.slice(start)
}

/** "12,50" and "Recife, PE": the commas left inside the cells do not separate columns. */
const hasOnlyNormalCommas = (rows: string[][]) =>
  rows.every((row) =>
    row.every((cell) => !/,/.test(cell.replace(/\d,\d|, /g, "")))
  )

const unclearDelimiter = (file_name: string) =>
  new ProtectionError(
    "ambiguous_file",
    `Não deu para saber o que separa as colunas de “${file_name}”. Salve de novo como CSV separado por ponto e vírgula.`,
    file_name
  )

/** A line with a field too many shifts every value after it to the wrong column. */
function checkWidths(
  file_name: string,
  rows: string[][],
  delimiter: Delimiter | null
) {
  if (delimiter === null) return
  const start = rows.indexOf(dataRows(rows, delimiter)[0])
  const width = rows[start]?.length ?? 0
  let line = 1
  rows.forEach((row, i) => {
    const extra = row.slice(width).some((cell) => cell.trim() !== "")
    if (i > start && !isBlank(row) && (row.length < width || extra)) {
      throw new ProtectionError(
        "ambiguous_file",
        `A linha ${line} de “${file_name}” tem ${row.length} colunas, mas os títulos são ${width} (separador: ${NAMES[delimiter]}). Corrija a linha e tente de novo.`,
        file_name
      )
    }
    line += 1 + row.join("").split("\n").length - 1
  })
}
