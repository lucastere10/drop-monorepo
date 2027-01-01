import type { PersonalDataKind } from "@/lib/contracts"

const LABELS: Record<PersonalDataKind, string> = {
  name: "Pessoa",
  cpf: "CPF",
  cnpj: "CNPJ",
  email: "E-mail",
  phone: "Telefone",
}

/** Gives the same token to the same value in every table. `originals` stays in the browser. */
export class Tokens {
  readonly originals = new Map<string, string>()
  private readonly byKey = new Map<string, string>()
  private readonly counts = new Map<PersonalDataKind, number>()

  /** Tokens whose original is a whole title, such as "vendas da Ana Lima". */
  private readonly fromLabel = new Set<string>()

  /** For a file name or a column title. The name as typed in a cell takes its place, if it comes. */
  forLabel(kind: PersonalDataKind, key: string, label: string): string {
    const isNew = !this.byKey.has(`${kind}:${key}`)
    const token = this.for(kind, key, label)
    if (isNew) this.fromLabel.add(token)
    return token
  }

  for(kind: PersonalDataKind, key: string, original: string): string {
    const id = `${kind}:${key}`
    const known = this.byKey.get(id)
    if (known) {
      if (this.fromLabel.delete(known)) this.originals.set(known, original)
      return known
    }
    const count = (this.counts.get(kind) ?? 0) + 1
    const token = `${LABELS[kind]} ${String(count).padStart(4, "0")}`
    this.counts.set(kind, count)
    this.byKey.set(id, token)
    this.originals.set(token, original)
    return token
  }
}
