import readExcelFile, {
  type Cell as ExcelCell,
} from "read-excel-file/universal-single-thread"

import { ProtectionError } from "./errors"
import { toTable, type Cell, type RawTable } from "./table"

const DAY_ZERO = Date.UTC(1899, 11, 31)
const SIXTY_DAYS = 60 * 24 * 3600

export async function readExcel(
  file_name: string,
  bytes: Uint8Array
): Promise<RawTable[]> {
  const sheets = await readExcelFile(bytes, { detailed: true }).catch(() => {
    throw new ProtectionError(
      "unreadable_file",
      `Não consegui abrir “${file_name}”. O arquivo pode estar corrompido.`,
      file_name
    )
  })
  return sheets.flatMap(({ sheet, cells, mergedCells }) => {
    const grid = cells.map((row) => row.map(toCell))
    fillMerged(grid, mergedCells)
    const table = toTable({ file_name, sheet }, grid, (row) =>
      mergedCells.some(
        ([[top, left], [bottom, right]]) =>
          right > left && top - 1 <= row && row <= bottom - 1
      )
    )
    return table ? [table] : []
  })
}

function toCell({ value, format }: ExcelCell): Cell {
  if (value instanceof Date) return dateToText(value, format)
  if (typeof value !== "number") return value
  const size = codeSize(format)
  if (size > 1 && Number.isInteger(value) && value >= 0) {
    return String(value).padStart(size, "0")
  }
  // Excel shows 15 digits: 0.1 + 0.2 is 0.3 on the screen.
  return Number(value.toPrecision(15))
}

/** Digits of a format such as `00000-000` or `000\.000\.000\-00`. It is a code, not a number. */
function codeSize(format: string | undefined): number {
  const core = (format ?? "")
    .split(";")[0]
    .replace(/"[^"]*"|\\.|\[[^\]]*\]/g, "")
  return /^0[0\-/() ]+$/.test(core) ? core.replace(/[^0]/g, "").length : 0
}

/** Times and durations are stored as a date in the first days of 1900. */
function dateToText(date: Date, format = ""): string {
  const seconds = Math.round((date.getTime() - DAY_ZERO) / 1000)
  const hasDay = /[dy]/i.test(format.replace(/\[.*?\]/g, ""))
  if (!hasDay && seconds >= 0 && seconds < SIXTY_DAYS) {
    return [seconds / 3600, (seconds / 60) % 60, seconds % 60]
      .map((n) => String(Math.floor(n)).padStart(2, "0"))
      .join(":")
  }
  const [day, time] = new Date(DAY_ZERO + seconds * 1000)
    .toISOString()
    .slice(0, 19)
    .split("T")
  return time === "00:00:00" ? day : `${day}T${time}`
}

type Merged = [[number, number], [number, number]][]

/** A merged cell shows one value over several rows, but only the first row has it. */
function fillMerged(grid: Cell[][], merged: Merged) {
  for (const [[top, left], [bottom, right]] of merged) {
    const value = grid[top - 1]?.[left - 1]
    if (value === null || value === undefined || left !== right) continue
    for (let row = top; row < Math.min(bottom, grid.length); row++) {
      grid[row][left - 1] = value
    }
  }
}
