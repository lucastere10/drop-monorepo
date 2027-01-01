import type { Finding, ValueFormat } from "@/lib/contracts"

const LOCALE = "pt-BR"
const INTEGER = new Intl.NumberFormat(LOCALE, { maximumFractionDigits: 0 })
const DECIMAL = new Intl.NumberFormat(LOCALE, { maximumFractionDigits: 2 })
const PERCENT = new Intl.NumberFormat(LOCALE, { maximumFractionDigits: 1 })
const CURRENCY = new Intl.NumberFormat(LOCALE, { style: "currency", currency: "BRL" })
const CURRENCY_ROUND = new Intl.NumberFormat(LOCALE, {
  style: "currency",
  currency: "BRL",
  maximumFractionDigits: 0,
})

export const formatCount = (value: number) => INTEGER.format(value)

/** Percent comes ready from the code: 56.3 means 56,3%. Dates come as 2026-06-01. */
export function formatValue(value: number | string, format: ValueFormat): string {
  if (typeof value === "string") {
    const date = format === "date" ? /^(\d{4})-(\d{2})-(\d{2})/.exec(value) : null
    return date ? `${date[3]}/${date[2]}/${date[1]}` : value
  }
  switch (format) {
    case "integer":
      return INTEGER.format(value)
    case "percent":
      return `${PERCENT.format(value)}%`
    case "currency":
      return (Math.abs(value) >= 1000 ? CURRENCY_ROUND : CURRENCY).format(value)
    default:
      return DECIMAL.format(value)
  }
}

export type TextPart = { text: string; isFact: boolean }

/** Splits a report text on its {{finding_id#fact_id}} marks and puts each value in place. */
export function fillFacts(text: string, findings: Finding[]): TextPart[] {
  // A split with two groups gives: text, finding id, fact id, text, finding id, ...
  const pieces = text.split(/\{\{([^#{}]+)#([^{}]+)\}\}/)
  const parts: TextPart[] = []
  for (let i = 0; i < pieces.length; i += 3) {
    if (pieces[i]) parts.push({ text: pieces[i], isFact: false })
    if (i + 2 < pieces.length) {
      parts.push({ text: factText(findings, pieces[i + 1], pieces[i + 2]), isFact: true })
    }
  }
  return parts
}

function factText(findings: Finding[], findingId: string, factId: string): string {
  const fact = findings.find((f) => f.id === findingId)?.facts.find((f) => f.id === factId)
  if (fact) return formatValue(fact.value, fact.format)
  // The API checks every mark before it sends a report, so this is a bug and not a user error.
  console.error(`Report cites an unknown fact: ${findingId}#${factId}`)
  return "(sem valor)"
}
