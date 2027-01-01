import { formatValue } from "@/components/report/facts"

/** Numbers that name something, as a year or an id does, instead of counting it. */
const YEAR = /(^|[^a-z])(ano|year)([^a-z]|$)/i
const ID = /(^|[^a-z])(id|cod|codigo|código|code|sku)([^a-z]|$)|[a-z]I[dD]$/i

/** A cell of a query, as people read it. "2025" in a column of years is not an amount. */
export function queryCell(value: unknown, column: string): string {
  if (value === null || value === undefined) return ""
  if (typeof value !== "number") return `${value}`
  const isYear = YEAR.test(column) && Number.isInteger(value) && value >= 1900 && value <= 2100
  if (isYear || (ID.test(column) && Number.isInteger(value))) return `${value}`
  return formatValue(value, "decimal")
}
