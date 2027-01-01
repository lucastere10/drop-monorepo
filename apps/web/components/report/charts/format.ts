import type { ValueFormat } from "@/lib/contracts"

const MONTHS = [
  "janeiro",
  "fevereiro",
  "março",
  "abril",
  "maio",
  "junho",
  "julho",
  "agosto",
  "setembro",
  "outubro",
  "novembro",
  "dezembro",
]

const full = {
  integer: new Intl.NumberFormat("pt-BR", { maximumFractionDigits: 1 }),
  decimal: new Intl.NumberFormat("pt-BR", { maximumFractionDigits: 2 }),
  currency: new Intl.NumberFormat("pt-BR", {
    style: "currency",
    currency: "BRL",
  }),
}
const short = {
  integer: new Intl.NumberFormat("pt-BR", {
    notation: "compact",
    maximumFractionDigits: 1,
  }),
  currency: new Intl.NumberFormat("pt-BR", {
    style: "currency",
    currency: "BRL",
    notation: "compact",
    minimumFractionDigits: 0,
    maximumFractionDigits: 1,
  }),
}

/** Read the parts, never `new Date("2026-04-01")`: in Brazil that is still March. */
function dateParts(value: string) {
  const [year, month, day] = value.slice(0, 10).split("-").map(Number)
  return { year, month, day }
}

export function dayNumber(value: string) {
  const { year, month, day } = dateParts(value)
  return Date.UTC(year, month - 1, day) / 86_400_000
}

/** Whole months when every date is the first of a month. */
export function isMonthly(dates: string[]) {
  return dates.every((date) => dateParts(date).day === 1)
}

export function formatDate(value: string, monthly = false) {
  const { year, month, day } = dateParts(value)
  const name = `${MONTHS[month - 1]} de ${year}`
  return monthly ? name : `${day} de ${name}`
}

export function formatTickDate(value: string, monthly: boolean) {
  const { year, month, day } = dateParts(value)
  const name = MONTHS[month - 1].slice(0, 3)
  return monthly ? `${name} ${String(year).slice(2)}` : `${day} ${name}`
}

export function formatValue(value: number | string, format: ValueFormat) {
  if (format === "date") return formatDate(String(value))
  if (typeof value === "string" || format === "text") return String(value)
  if (format === "percent") return `${full.integer.format(value)}%`
  return full[format].format(value)
}

/** For axes and labels, where `R$ 480.509,02` does not fit. */
export function formatShort(value: number, format: ValueFormat) {
  if (format === "percent") return `${full.integer.format(value)}%`
  if (format === "currency") return short.currency.format(value)
  if (Math.abs(value) >= 10_000) return short.integer.format(value)
  return full.decimal.format(value)
}

/** A label in the middle of a sentence. Acronyms keep their capitals. */
export function inline(label: string) {
  return /^\p{Lu}\p{Lu}/u.test(label)
    ? label
    : label.charAt(0).toLowerCase() + label.slice(1)
}
