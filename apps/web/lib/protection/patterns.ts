/**
 * Personal data that can be told by its format. The API repeats the CPF, CNPJ and e-mail
 * rules in core/services/personal_data.py and refuses an upload that still has one:
 * change both together. Both are tested with apps/api/tests/personal_data_cases.json.
 */
import type { PersonalDataKind } from "@/lib/contracts"

export type PersonalData = {
  kind: PersonalDataKind
  /** The same person or company always has the same key, however it was typed. */
  key: string
}

// "(?<!\d\.)" and "(?!\.\d)" leave the digits of a decimal number alone.
const START = String.raw`(?<!\d)(?<!\d\.)`
const END = String.raw`(?!\d)(?!\.\d)`
const CPF = new RegExp(
  String.raw`${START}\d{3}[. ]?\d{3}[. ]?\d{3}[-/. ]?\d{2}${END}`,
  "g"
)
// Since July 2026 the first 12 characters of a CNPJ may be letters. Without punctuation, only
// capital letters count, or the end of any sentence could match.
const CNPJ = new RegExp(
  String.raw`${START}\d{2}[. ]?\d{3}[. ]?\d{3}[/ ]?\d{4}[- ]?\d{2}${END}` +
    String.raw`|(?<![\dA-Za-z])[\dA-Za-z]{2}\.[\dA-Za-z]{3}\.[\dA-Za-z]{3}/[\dA-Za-z]{4}-\d{2}(?!\d)` +
    String.raw`|(?<![\dA-Za-z])[\dA-Z]{12}\d{2}(?![\dA-Za-z])(?!\.\d)`,
  "g"
)
// The sizes keep a long text without "@" from taking quadratic time.
const EMAIL = /[\p{L}\d._%+'-]{1,64}@(?:[\p{L}\d-]{1,63}\.){1,8}[\p{L}]{2,24}/u

const AREA_CODES = new Set(
  (
    "11 12 13 14 15 16 17 18 19 21 22 24 27 28 31 32 33 34 35 37 38 41 42 43 44 45 46 47 48 " +
    "49 51 53 54 55 61 62 63 64 65 66 67 68 69 71 73 74 75 77 79 81 82 83 84 85 86 87 88 89 " +
    "91 92 93 94 95 96 97 98 99"
  ).split(" ")
)
const LOCAL = String.raw`(?:9[\s.]?\d{4}[\s.-]?|[2-5]\d{3}[\s.-])\d{4}`
/** Punctuation is what makes it a phone: "11987654321" alone may be an order number. */
const PHONE = new RegExp(
  String.raw`(?<![\d.,])(?:` +
    String.raw`\+55[\s.-]*\(?0?(\d{2})\)?[\s.-]*[2-59]\d{3,4}[\s.-]?\d{4}` +
    String.raw`|(?:55[\s.-]*)?\(0?(\d{2})\)[\s.-]*[2-59]\d{3}[\s.-]?\d?[\s.-]?\d{4}` +
    String.raw`|(?:55[\s.-]+)?0?(\d{2})[\s.-]+${LOCAL}` +
    String.raw`)(?!\d|[.,]\d)`
)
const FOREIGN_PHONE =
  /(?<![\d\p{L}])\+(?!55)\d{1,3}[\s().-]*\d(?:[\s().-]*\d){6,11}(?!\d)/u

export const digitsOf = (text: string) => text.replace(/\D/g, "")
const allEqual = (text: string) => /^(.)\1*$/.test(text)

function checkDigit(values: number[], weights: number[]): number {
  const sum = values.reduce((total, v, i) => total + v * weights[i], 0)
  return sum % 11 < 2 ? 0 : 11 - (sum % 11)
}

export function isCpf(digits: string): boolean {
  if (!/^\d{11}$/.test(digits) || allEqual(digits)) return false
  const d = [...digits].map(Number)
  return (
    checkDigit(d.slice(0, 9), [10, 9, 8, 7, 6, 5, 4, 3, 2]) === d[9] &&
    checkDigit(d.slice(0, 10), [11, 10, 9, 8, 7, 6, 5, 4, 3, 2]) === d[10]
  )
}

export function isCnpj(text: string): boolean {
  if (!/^[\dA-Z]{12}\d{2}$/.test(text) || allEqual(text)) return false
  const d = [...text].map((c) => c.charCodeAt(0) - 48)
  const weights = [6, 5, 4, 3, 2, 9, 8, 7, 6, 5, 4, 3, 2]
  return (
    checkDigit(d.slice(0, 12), weights.slice(1)) === d[12] &&
    checkDigit(d.slice(0, 13), weights) === d[13]
  )
}

/** Systems that share one field for both pad a CPF with zeros up to 14 digits. */
const cpfInCnpj = (text: string) =>
  text.startsWith("000") && isCpf(text.slice(3)) ? text.slice(3) : null

/** First CPF, CNPJ or e-mail inside a text. */
export function findDocumentOrEmail(text: string): PersonalData | null {
  if (text.includes("@")) {
    const email = EMAIL.exec(text)
    if (email) return { kind: "email", key: email[0].toLowerCase() }
  }
  if (text.length < 11) return null
  for (const [match] of text.matchAll(CPF)) {
    const key = digitsOf(match)
    if (isCpf(key)) return { kind: "cpf", key }
  }
  if (text.length < 14) return null
  for (const [match] of text.matchAll(CNPJ)) {
    const key = match.replace(/[^\dA-Za-z]/g, "").toUpperCase()
    const cpf = cpfInCnpj(key)
    if (cpf) return { kind: "cpf", key: cpf }
    if (isCnpj(key)) return { kind: "cnpj", key }
  }
  return null
}

/** First personal data inside a text, by format alone. Names have no format. */
export function findPersonalData(text: string): PersonalData | null {
  const found = findDocumentOrEmail(text)
  if (found || text.length < 9) return found
  const phone = PHONE.exec(text)
  if (phone && AREA_CODES.has(phone[1] ?? phone[2] ?? phone[3])) {
    return { kind: "phone", key: phoneKey(phone[0]) }
  }
  const foreign = FOREIGN_PHONE.exec(text)
  return foreign ? { kind: "phone", key: digitsOf(foreign[0]) } : null
}

/** A mobile number typed with digits only. Alone it proves nothing: see `columns.ts`. */
export function isBareMobile(text: string): boolean {
  const digits = /^(?:55)?(\d{2})9\d{8}$/.exec(text)
  return digits !== null && AREA_CODES.has(digits[1])
}

/** Without the country code and the zero of long distance, which people type or not. */
export function phoneKey(text: string): string {
  return digitsOf(text)
    .replace(/^0+/, "")
    .replace(/^55(?=0?\d{10,11}$)/, "")
    .replace(/^0/, "")
}
