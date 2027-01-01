import type { ColumnType } from "@/lib/contracts"

import type { Cell } from "./table"

/** Which character marks the decimals: "1.234,56" is `comma`, "1,234.56" is `point`. */
type DecimalStyle = "comma" | "point"
type DayOrder = "dmy" | "mdy"

/** What the other columns of the file say, for a column that alone is not clear. */
export type FileHabits = {
  decimal: DecimalStyle | null
  dayOrder: DayOrder | null
}

export type TypedColumn = { type: ColumnType; values: (string | null)[] }

/** The same text has two readings and nothing in the file settles it. */
export class AmbiguousValue extends Error {}

/** Written by systems for "no value". Only dropped from columns of numbers and dates. */
const NO_VALUE = new Set([
  ...["-", "--", "–", "—", ".", "?", "n/a", "na", "n/d", "nd", "s/n", "null"],
  ...["none", "nan", "nat", "#n/a", "#n/d", "#div/0!", "#valor!", "#value!"],
  ...["#ref!", "#nome?", "#name?", "#num!", "#núm!", "#nulo!", "#null!"],
  ...["00/00/0000", "0000-00-00", "01/01/0001", "0001-01-01"],
  ...["00/00/0000 00:00:00", "0000-00-00 00:00:00", "01/01/0001 00:00:00"],
  ...["0001-01-01t00:00:00", "0001-01-01 00:00:00"],
])
const BOOLEANS = new Map([
  ["true", "true"],
  ["verdadeiro", "true"],
  ["false", "false"],
  ["falso", "false"],
])

type ParsedNumber = {
  /** `null` when the text has no decimals or thousands to show it. */
  style: DecimalStyle | "ambiguous" | null
  percent: boolean
  toDecimal: (style: DecimalStyle) => string
}

const NUMBER =
  /^([-+−]?)\s*(R\$|US\$|\$|€|£)?\s*([-−]?)((?:\d|[.,](?=\d))+)(?:e([-+]?\d{1,3}))?\s*(%?)(-?)$/i

/** Returns null for anything that is not a number, such as codes with zeros on the left. */
export function parseNumber(text: string): ParsedNumber | null {
  const inParentheses = /^\((.+)\)$/.exec(text)
  const match = NUMBER.exec(inParentheses ? inParentheses[1].trim() : text)
  if (!match) return null
  const [, sign, currency, innerSign, body, exponent, percent, lastSign] = match
  const negative =
    inParentheses || [sign, innerSign, lastSign].some((s) => s && s !== "+")
  let style = decimalStyle(body)
  if (style === undefined) return null
  if (style === "ambiguous" && currency) {
    style = currency.toUpperCase() === "R$" ? "comma" : "point"
  }
  return {
    style,
    percent: percent === "%",
    toDecimal: (wanted) => {
      const used = style === "ambiguous" || style === null ? wanted : style
      const plain =
        used === "comma"
          ? body.replaceAll(".", "").replace(",", ".")
          : body.replaceAll(",", "")
      const number = plain.startsWith(".") ? `0${plain}` : plain
      const value = exponent
        ? fromNumber(Number(`${number}e${exponent}`))
        : number
      return negative && Number(value) !== 0 ? `-${value}` : value
    },
  }
}

/** `undefined` when it is not a number. */
function decimalStyle(body: string): ParsedNumber["style"] | undefined {
  if (/^0\d/.test(body)) return undefined
  if (/^\d+$/.test(body)) return null
  if (/^[1-9]\d{0,2}[.,]\d{3}$/.test(body)) return "ambiguous"
  if (/^\d*,\d+$/.test(body) || /^\d{1,3}(\.\d{3})+(,\d+)?$/.test(body)) {
    return "comma"
  }
  if (/^\d*\.\d+$/.test(body) || /^\d{1,3}(,\d{3})+(\.\d+)?$/.test(body)) {
    return "point"
  }
  return undefined
}

/** Numbers from Excel and JSON, without an exponent. */
export function fromNumber(value: number): string {
  const text = String(value)
  if (!text.includes("e")) return text
  return Math.abs(value) < 1
    ? value.toFixed(20).replace(/0+$/, "").replace(/\.$/, "")
    : BigInt(Math.round(value)).toString()
}

type ParsedDate = {
  numbers: [number, number, number]
  order: "ymd" | "unknown"
  time: string | null
  offset: string | null
}

const DATE =
  /^(?:(\d{4})([-/])(\d{1,2})\2(\d{1,2})|(\d{1,2})([-/.])(\d{1,2})\6(\d{4}|\d{2}))(?:(?:T|\s+|\s*,\s*|\s+às\s+)(\d{1,2}):(\d{2})(?::(\d{2})(?:[.,]\d+)?)?\s*(Z|[+-]\d{2}:?\d{2})?)?$/i

export function parseDate(text: string): ParsedDate | null {
  const m = DATE.exec(text)
  if (!m) return null
  const time = m[9]
    ? `${m[9].padStart(2, "0")}:${m[10]}:${m[11] ?? "00"}`
    : null
  if (time && !/^([01]\d|2[0-3]):[0-5]\d:[0-5]\d$/.test(time)) return null
  const offset = m[12]?.toUpperCase() ?? null
  if (m[1]) {
    const numbers = [Number(m[1]), Number(m[3]), Number(m[4])] as const
    return { numbers: [...numbers], order: "ymd", time, offset }
  }
  const year = m[8].length === 2 ? fullYear(Number(m[8])) : Number(m[8])
  return {
    numbers: [Number(m[5]), Number(m[7]), year],
    order: "unknown",
    time,
    offset,
  }
}

/** "26" is 2026 and "75" is 1975: a year far in the future is a birth date. */
function fullYear(short: number): number {
  const year = 2000 + short
  return year > new Date().getFullYear() + 20 ? year - 100 : year
}

function isoDate(year: number, month: number, day: number): string | null {
  const date = new Date(Date.UTC(year, month - 1, day))
  const real =
    year >= 1000 &&
    date.getUTCFullYear() === year &&
    date.getUTCMonth() === month - 1 &&
    date.getUTCDate() === day
  return real ? date.toISOString().slice(0, 10) : null
}

const toText = (cell: Cell): string | null => {
  if (cell === null) return null
  const text =
    typeof cell === "number"
      ? fromNumber(cell)
      : String(cell)
          .normalize("NFC")
          .replace(/[\u00a0\u2007\u202f]/g, " ")
          .replace(/[\u200b\u2060\ufeff]/g, "")
          .trim()
  return text === "" ? null : text
}
export const toTexts = (cells: Cell[]) => cells.map(toText)

/** What the clear values of each column show about the whole file. */
export function fileHabits(columns: (string | null)[][]): FileHabits {
  const decimals = new Set<DecimalStyle>()
  const orders = new Set<DayOrder>()
  for (const column of columns) {
    const texts = withoutNoValue(column)
    const numbers = texts.map(parseNumber)
    if (numbers.every((n) => n !== null)) {
      for (const n of numbers) {
        if (n.style && n.style !== "ambiguous") decimals.add(n.style)
      }
    }
    const dates = texts.map(parseDate)
    if (dates.every((d) => d !== null)) {
      const order = provenOrder(dates)
      if (order) orders.add(order)
    }
  }
  return {
    decimal: decimals.size === 1 ? [...decimals][0] : null,
    dayOrder: orders.size === 1 ? [...orders][0] : null,
  }
}

const isNoValue = (text: string) => NO_VALUE.has(text.toLowerCase())
const withoutNoValue = (column: (string | null)[]) =>
  column.filter((text): text is string => text !== null && !isNoValue(text))

/** One value that is not a number or a date is enough to keep the column as text. */
export function typeColumn(
  column: (string | null)[],
  habits: FileHabits
): TypedColumn {
  const texts = withoutNoValue(column)
  const asText = (): TypedColumn => ({ type: "text", values: column })
  if (texts.length === 0) return asText()
  const convert = (
    type: ColumnType,
    convertOne: (text: string) => string
  ): TypedColumn => ({
    type,
    values: column.map((text) =>
      text === null || isNoValue(text) ? null : convertOne(text)
    ),
  })

  if (texts.every((text) => BOOLEANS.has(text.toLowerCase()))) {
    return convert("boolean", (text) => BOOLEANS.get(text.toLowerCase())!)
  }

  const numbers = texts.map(parseNumber)
  if (numbers.every((n) => n !== null)) {
    const percents = numbers.filter((n) => n.percent).length
    if (percents > 0 && percents < numbers.length) return asText()
    const style = columnStyle(numbers, texts, habits)
    const typed = convert("decimal", (text) =>
      parseNumber(text)!.toDecimal(style)
    )
    const values = typed.values.filter((v) => v !== null)
    if (values.some((v) => v.includes("."))) return typed
    // Longer than a number can hold exactly, such as the key of an invoice.
    if (values.some((v) => v.replace("-", "").length > 15)) return asText()
    return { type: "integer", values: typed.values }
  }

  const dates = texts.map(parseDate)
  if (dates.every((d) => d !== null)) {
    const iso = datesToIso(column, dates, habits)
    if (iso) return iso
  }
  return asText()
}

function columnStyle(
  numbers: ParsedNumber[],
  texts: string[],
  habits: FileHabits
): DecimalStyle {
  const unclear = numbers.findIndex((n) => n.style === "ambiguous")
  const shown = new Set(
    numbers.map((n) => n.style).filter((s) => s === "comma" || s === "point")
  )
  if (unclear < 0) return "point"
  if (shown.size === 1) return [...shown][0]
  if (shown.size === 0 && habits.decimal) return habits.decimal
  const text = texts[unclear]
  const [left, right] = text.replace(/[^\d.,]/g, "").split(/[.,]/)
  throw new AmbiguousValue(
    `não dá para saber se “${text}” é ${left}${right} ou ${left} vírgula ${right}. ` +
      "Escreva os milhares sem ponto"
  )
}

function provenOrder(dates: ParsedDate[]): DayOrder | null {
  const open = dates.filter((d) => d.order === "unknown")
  const dayFirst = open.some((d) => d.numbers[0] > 12)
  const monthFirst = open.some((d) => d.numbers[1] > 12)
  if (dayFirst === monthFirst) return null
  return dayFirst ? "dmy" : "mdy"
}

function datesToIso(
  column: (string | null)[],
  dates: ParsedDate[],
  habits: FileHabits
): TypedColumn | null {
  const open = dates.filter((d) => d.order === "unknown")
  if (
    open.some((d) => d.numbers[0] > 12) &&
    open.some((d) => d.numbers[1] > 12)
  ) {
    throw new AmbiguousValue(
      "há datas com o dia antes do mês e outras com o mês antes do dia. Use sempre dia/mês/ano"
    )
  }
  // When every day is 12 or less nothing proves it, and dates here are written day first.
  const order = provenOrder(dates) ?? habits.dayOrder ?? "dmy"
  const offsets = new Set(dates.map((d) => d.offset))
  const onlyDates = dates.every((d) => !d.time || d.time === "00:00:00")

  const values: (string | null)[] = []
  for (const text of column) {
    if (text === null || isNoValue(text)) {
      values.push(null)
      continue
    }
    const { numbers, order: known, time, offset } = parseDate(text)!
    const [a, b, c] = numbers
    const day =
      known === "ymd"
        ? isoDate(a, b, c)
        : order === "dmy"
          ? isoDate(c, b, a)
          : isoDate(c, a, b)
    if (!day) return null
    if (onlyDates && offsets.size === 1) {
      values.push(day)
      continue
    }
    const local = `${day}T${time ?? "00:00:00"}`
    // With a single offset the local hour is the useful one. Mixed ones need the same clock.
    values.push(offsets.size === 1 ? local : toUtc(`${local}${offset ?? "Z"}`))
  }
  const type = onlyDates && offsets.size === 1 ? "date" : "datetime"
  return { type, values }
}

const toUtc = (text: string) =>
  new Date(text.replace(/([+-]\d{2})(\d{2})$/, "$1:$2"))
    .toISOString()
    .slice(0, 19)
