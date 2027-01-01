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

  for(kind: PersonalDataKind, key: string, original: string): string {
    const id = `${kind}:${key}`
    const known = this.byKey.get(id)
    if (known) return known
    const count = (this.counts.get(kind) ?? 0) + 1
    const token = `${LABELS[kind]} ${String(count).padStart(4, "0")}`
    this.counts.set(kind, count)
    this.byKey.set(id, token)
    this.originals.set(token, original)
    return token
  }
}
