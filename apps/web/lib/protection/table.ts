import { ProtectionError } from "./errors"
import { findPersonalData } from "./patterns"
import { parseDate, parseNumber } from "./values"
import { isFirstName, words } from "./words"

/** Dates from Excel arrive as ISO text. */
export type Cell = string | number | boolean | null

export type RawTable = {
  file_name: string
  sheet: string | null
  header: string[]
  rows: Cell[][]
}

type Source = { file_name: string; sheet: string | null }

const TOTAL_ROW = /^(sub)?(total|totais|soma)( geral)?:?$/i
const MAX_TITLE_ROWS = 20

const isBlank = (cell: Cell | undefined) =>
  cell === null || cell === undefined || cell === ""
const filled = (row: Cell[]) => row.filter((cell) => !isBlank(cell)).length

export const where = ({ file_name, sheet }: Source) =>
  sheet ? `“${file_name}”, aba “${sheet}”` : `“${file_name}”`

/**
 * Finds the titles and the data in a grid of cells. Returns null when there is nothing in it.
 * Report titles above the table and total rows below it are not data, so they are left out.
 */
export function toTable(
  source: Source,
  grid: Cell[][],
  hasMergedCells: (row: number) => boolean = () => false
): RawTable | null {
  const first = grid.findIndex((row) => filled(row) > 0)
  if (first < 0) return null

  const start = headerIndex(grid, first)
  // "Vendas" merged over "Jan" and "Fev" in the next line: no column has a complete title.
  if (hasMergedCells(start)) {
    throw new ProtectionError(
      "ambiguous_file",
      `Os títulos de ${where(source)} têm células mescladas. Deixe um título em cada coluna, em uma linha só.`,
      source.file_name
    )
  }
  const titles = grid[start]
  checkSingleTable(source, grid, start)

  const same = (row: Cell[]) => titles.every((cell, i) => row[i] === cell)
  const rows = grid
    .slice(start + 1)
    // Files joined by hand repeat the titles in the middle.
    .filter((row) => filled(row) > 0 && !same(row))
  while (rows.length > 1 && isTotalRow(rows[rows.length - 1])) rows.pop()

  const width = rows.reduce(
    (max, row) => Math.max(max, row.length),
    titles.length
  )
  const used = Array.from({ length: width }, (_, i) => i).filter(
    (i) => !isBlank(titles[i]) || rows.some((row) => !isBlank(row[i]))
  )
  const nameless = used.filter((i) => isBlank(titles[i]))
  if (nameless.length > used.length / 2) {
    throw new ProtectionError(
      "ambiguous_file",
      `Não achei a linha de títulos em ${where(source)}. Deixe os nomes das colunas na primeira linha da tabela.`,
      source.file_name
    )
  }

  const table = {
    ...source,
    header: uniqueNames(
      used.map((i) =>
        isBlank(titles[i])
          ? `coluna_${i + 1}`
          : String(titles[i]).replace(/\s+/g, " ").trim()
      )
    ),
    rows: rows.map((row) => used.map((i) => row[i] ?? null)),
  }
  checkHasTitles(source, table)
  return table
}

/** Skips lines such as "Relatório de vendas", which fill less than half of the columns. */
function headerIndex(grid: Cell[][], first: number): number {
  const counts = grid.slice(first, first + 200).map(filled)
  const usual = [...counts].filter(Boolean).sort((a, b) => a - b)[
    Math.floor(counts.filter(Boolean).length / 2)
  ]
  if (usual < 2) return first
  for (let i = first; i < first + MAX_TITLE_ROWS && i < grid.length; i++) {
    const count = filled(grid[i])
    const isTitle = count <= usual / 2 && (usual > 2 || !isBlank(grid[i][0]))
    if (count > 0 && !isTitle) return i
  }
  return first
}

function isTotalRow(row: Cell[]): boolean {
  const label = row.find((cell) => !isBlank(cell))
  return typeof label === "string" && TOTAL_ROW.test(label.trim())
}

/** Two tables in one sheet would become one table with mixed columns. */
function checkSingleTable(source: Source, grid: Cell[][], start: number) {
  const isText = (cell: Cell) => typeof cell === "string" && /\p{L}/u.test(cell)
  for (let i = start + 2; i < grid.length; i++) {
    const row = grid[i]
    if (filled(grid[i - 1]) > 0 || filled(row) < 2) continue
    if (!row.every((cell) => isBlank(cell) || isText(cell))) continue
    const above = grid.slice(start + 1, i - 1)
    const wasNumber = (c: number) => {
      const column = above
        .map((line) => line[c])
        .filter((cell) => !isBlank(cell))
      return column.length > 0 && !column.some(isText)
    }
    if (row.some((cell, c) => !isBlank(cell) && wasNumber(c))) {
      throw new ProtectionError(
        "ambiguous_file",
        `Há mais de uma tabela em ${where(source)}. Deixe uma tabela por aba ou por arquivo.`,
        source.file_name
      )
    }
  }
}

/**
 * Without a line of titles, the first person in the file would become the column names, and
 * those are sent.
 */
function checkHasTitles(source: Source, { header, rows }: RawTable) {
  const body = rows.slice(0, 500)
  const repeated = header.filter(
    (name, c) => /\p{L}/u.test(name) && body.some((row) => row[c] === name)
  ).length
  const hasPerson = header.some((name) => isFirstName(words(name)[0]))
  const isColumnOf = (c: number, test: (text: string) => unknown) => {
    const column = body.map((row) => row[c]).filter((cell) => !isBlank(cell))
    return column.length > 0 && column.every((cell) => test(String(cell)))
  }
  const isYear = (text: string) => /^(19|20)\d\d$/.test(text)
  const isDay = (text: string) => /^\d{1,2}$/.test(text)
  const days = header.filter(isDay).length
  const isNumber = (name: string, c: number) =>
    parseNumber(name) !== null &&
    isColumnOf(c, parseNumber) &&
    // "2025" and "2026", or "1" to "31", are common titles.
    !(isYear(name) && !isColumnOf(c, isYear)) &&
    !(isDay(name) && days > 2)
  const hasValue =
    header.some(isNumber) ||
    header.some(
      (name, c) =>
        findPersonalData(name) || (parseDate(name) && isColumnOf(c, parseDate))
    )
  if (hasValue || repeated > 1 || (repeated > 0 && hasPerson)) {
    throw new ProtectionError(
      "ambiguous_file",
      `A primeira linha de ${where(source)} parece ter dados, e não títulos. Inclua uma linha com os nomes das colunas.`,
      source.file_name
    )
  }
}

export function uniqueNames(names: string[]): string[] {
  const seen = new Set<string>()
  return names.map((name) => {
    let unique = name
    for (let n = 2; seen.has(unique); n++) unique = `${name} (${n})`
    seen.add(unique)
    return unique
  })
}
