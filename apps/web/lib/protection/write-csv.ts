import type { Cell } from "./table"
import { parseNumber } from "./values"

/**
 * A spreadsheet would run a text that starts like this as a formula. The quote on the left
 * disarms it, and the API takes it off when it reads the table.
 */
export function disarm(text: string): string {
  const isFormula = /^'?[=+\-@\t\r]/.test(text) && text.length > 1
  return isFormula && parseNumber(text) === null ? `'${text}` : text
}

/** UTF-8, comma, one line per row, empty for null. */
export function writeCsv(header: string[], columns: Cell[][]): string {
  const size = columns[0]?.length ?? 0
  const lines = [header.map(quote).join(",")]
  for (let row = 0; row < size; row++) {
    const cells = columns.map((column) => quote(String(column[row] ?? "")))
    // A blank line would be skipped by most readers.
    lines.push(cells.length === 1 && cells[0] === "" ? '""' : cells.join(","))
  }
  return lines.join("\n") + "\n"
}

const quote = (text: string) =>
  /[",\n\r]|^\s|\s$/.test(text) ? `"${text.replaceAll('"', '""')}"` : text
