import type { PersonalDataKind } from "@/lib/contracts"

import {
  digitsOf,
  findPersonalData,
  phoneKey,
  type PersonalData,
} from "./patterns"
import type { Tokens } from "./tokens"
import { isFirstName, nameKey, words } from "./words"

/** Typed when there is nothing to inform. It is not a person. */
const NOT_INFORMED = new Set([
  ...["na", "n a", "nd", "n d", "null", "none", "nan", "nao informado"],
  ...["nao informada", "nao tem", "nao possui", "nao consta", "sem email"],
  ...["sem e mail", "sem telefone", "sem cpf", "sem nome", "nenhum"],
  ...["desconhecido", "desconhecida", "anonimo", "consumidor final", ""],
])

/** In a column of personal data every filled cell is masked, even one typed wrong. */
export function identify(
  kind: PersonalDataKind,
  text: string
): PersonalData | null {
  if (NOT_INFORMED.has(nameKey(text))) return null
  const found = findPersonalData(text)
  if (found) return found
  const digits = digitsOf(text)
  if (kind === "cpf" && digits) return { kind, key: digits.padStart(11, "0") }
  if (kind === "cnpj") {
    const key = text.replace(/[^\dA-Za-z]/g, "").toUpperCase()
    return { kind, key: key.padStart(14, "0") }
  }
  if (kind === "phone" && digits) return { kind, key: phoneKey(text) }
  return { kind, key: nameKey(text) || text.toLowerCase() }
}

const LONGEST_NAME = 7

/** Full names seen in the columns of names, to find them where nobody expects. */
export class KnownNames {
  private readonly names = new Set<string>()

  add(text: string) {
    const key = nameKey(text)
    // One word alone, such as "Lima", is also a street or a color.
    const size = key.split(" ").length
    if (size > 1 && size <= LONGEST_NAME) this.names.add(key)
  }

  find(text: string): PersonalData | null {
    if (this.names.size === 0) return null
    const parts = nameKey(text).split(" ")
    for (let start = 0; start < parts.length - 1; start++) {
      for (let size = LONGEST_NAME; size > 1; size--) {
        if (start + size > parts.length) continue
        const key = parts.slice(start, start + size).join(" ")
        if (this.names.has(key)) return { kind: "name", key }
      }
    }
    return null
  }
}

/** File names, sheet names and column titles are sent too, and may name a person. */
export function maskLabels(
  labels: string[],
  known: KnownNames,
  tokens: Tokens
): string[] {
  const starts = (label: string) => words(label).findIndex(isFirstName)
  // One sheet or column for each person: "Ana", "Bruno", "Carla".
  const onePerPerson =
    labels.filter((label) => words(label).length === 1 && starts(label) === 0)
      .length > 1
  return labels.map((label) => {
    const found = findPersonalData(label) ?? known.find(label)
    if (found) return tokens.forLabel(found.kind, found.key, label)
    const start = starts(label)
    const count = words(label).length
    const isPerson = start >= 0 && (count > start + 1 || onePerPerson)
    if (!isPerson) return label
    const person = words(label).slice(start).join(" ")
    const token = tokens.forLabel("name", person, label)
    return [...words(label).slice(0, start), token].join(" ")
  })
}
