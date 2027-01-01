import { findPersonalData } from "@/lib/protection/patterns"
import { nameKey } from "@/lib/protection/words"

const TOKEN = /\b(?:Pessoa|CPF|CNPJ|E-mail|Telefone) \d{4,}\b/g

/** Puts the real values back in a text. Only for what stays on this screen or in its PDF. */
export function reveal(text: string, originals: Map<string, string>): string {
  return text.replace(TOKEN, (token) => originals.get(token) ?? token)
}

/** The same for everything inside a report, charts included. */
export function revealAll<T>(value: T, originals: Map<string, string>): T {
  if (typeof value === "string") return reveal(value, originals) as T
  if (Array.isArray(value)) return value.map((item) => revealAll(item, originals)) as T
  if (value && typeof value === "object") {
    return Object.fromEntries(
      Object.entries(value).map(([key, item]) => [key, revealAll(item, originals)])
    ) as T
  }
  return value
}

/** Whether there is a real value to show in it. */
export function hasTokens(value: unknown, originals: Map<string, string>): boolean {
  return (JSON.stringify(value).match(TOKEN) ?? []).some((token) => originals.has(token))
}

/**
 * The way back: a person types a real name in the chat, and the code leaves instead. Names need two
 * words, because "Lima" alone is also a city.
 */
export function conceal(text: string, originals: Map<string, string>): string {
  const byKey = new Map<string, string>()
  let longest = 1
  for (const [token, original] of originals) {
    const key = nameKey(original)
    byKey.set(key, token)
    const found = findPersonalData(original)
    if (found) byKey.set(`${found.kind}:${found.key}`, token)
    if (token.startsWith("Pessoa")) longest = Math.max(longest, key.split(" ").length)
  }

  // Documents, e-mails and phones, one word or group of digits at a time.
  let out = text.replace(/\S+@\S+|\+?\(?\d[\d\s().\-/]{7,}\d/g, (match) => {
    const found = findPersonalData(match.trim())
    return found ? (byKey.get(`${found.kind}:${found.key}`) ?? "[dado pessoal]") : match
  })

  // Names, the longest first, so "Ana Lima Souza" is not taken for "Ana Lima".
  const words = [...out.matchAll(/[\p{L}\p{M}'’.-]+/gu)].map((match) => ({
    start: match.index,
    end: match.index + match[0].length,
  }))
  const cuts: { start: number; end: number; token: string }[] = []
  for (let i = 0; i < words.length; i++) {
    for (let size = Math.min(longest, words.length - i); size > 1; size--) {
      const { start } = words[i]
      const { end } = words[i + size - 1]
      const token = byKey.get(nameKey(out.slice(start, end)))
      if (token?.startsWith("Pessoa")) {
        cuts.push({ start, end, token })
        i += size - 1
        break
      }
    }
  }
  for (const { start, end, token } of cuts.reverse()) {
    out = out.slice(0, start) + token + out.slice(end)
  }
  return out
}
