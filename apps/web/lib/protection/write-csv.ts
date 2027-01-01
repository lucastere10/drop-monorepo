import type { Cell } from "./table"

const FORMULA = /^'?[=+\-@\t\r](?![\d.,]+%?$)[\s\S]/

/**
 * A spreadsheet would run a text that starts like this as a formula. The quote on the left
 * disarms it. The API refuses a text without the quote, and takes it off when it reads the
 * table: change both together (core/services/protected_upload.py).
 */
export const disarm = (text: string) => (FORMULA.test(text) ? `'${text}` : text)

/** UTF-8, comma, one line per row, empty for null. */
export function writeCsv(header: string[], columns: Cell[][]): string {
  const size = columns[0]?.length ?? 0
  const lines = [header.map(disarm).map(quote).join(",")]
  for (let row = 0; row < size; row++) {
    const cells = columns.map((column) => quote(String(column[row] ?? "")))
    // A blank line would be skipped by most readers.
    lines.push(cells.length === 1 && cells[0] === "" ? '""' : cells.join(","))
  }
  return lines.join("\n") + "\n"
}

const quote = (text: string) =>
  /[",\n\r]|^\s|\s$/.test(text) ? `"${text.replaceAll('"', '""')}"` : text
