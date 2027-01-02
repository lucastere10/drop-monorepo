import type { QualityIssue, Report } from "@/lib/contracts"

type Effect = NonNullable<QualityIssue["effect"]>

/** In the order of what matters most. Without an effect, the careful guess is the worst one. */
const EFFECTS: Effect[] = ["total", "gap", "look"]
const effectOf = (issue: QualityIssue) => issue.effect ?? "total"

const TITLES: Record<Effect, string> = {
  total: "Pode mudar um total",
  gap: "Falta informação",
  look: "Fora do comum",
}

/** The problems by what they can do to the report. A group with nothing does not appear. */
export function issueGroups(issues: QualityIssue[]) {
  return EFFECTS.map((effect) => ({
    effect,
    title: TITLES[effect],
    issues: issues.filter((issue) => effectOf(issue) === effect),
  })).filter((group) => group.issues.length > 0)
}

const share = (issue: QualityIssue) => (100 * issue.count) / issue.total

const PERCENT = new Intl.NumberFormat("pt-BR", { maximumFractionDigits: 1 })

/** Never 0%: there is at least one row with the problem. Never 100% while one row is right. */
export function sharePercent(issue: QualityIssue): string {
  const value = share(issue)
  if (value < 0.1) return "< 0,1%"
  if (value > 99.9 && value < 100) return "> 99,9%"
  return `${PERCENT.format(value)}%`
}

/** What a full bar is worth, the same for every bar. Small problems would vanish next to 100%. */
export function fullBar(issues: QualityIssue[]): number {
  const most = Math.max(...issues.map(share))
  return [1, 2, 5, 10, 20, 50].find((top) => most <= top) ?? 100
}

export const barWidth = (issue: QualityIssue, full: number) =>
  `${Math.max(1.5, Math.min(100, (100 * share(issue)) / full))}%`

const MAX = 3

/** The start of the report: what to trust, and what to look at first. */
export function firstLook({ health, quality }: Report) {
  const unchecked = health?.not_checked.length ?? 0
  const issues = issueGroups(quality)
    .flatMap((group) => group.issues)
    .slice(0, unchecked ? MAX - 1 : MAX)
    .map(({ message, count }) => ({ message, count }))
  return {
    trust: (health?.passed ?? []).slice(0, MAX).map((check) => check.message),
    look: unchecked
      ? [...issues, { message: "Não deu para conferir", count: unchecked }]
      : issues,
  }
}

const MONTH = new Intl.DateTimeFormat("pt-BR", { month: "short", timeZone: "UTC" })
const DAY_MS = 86_400_000

/** "18 meses" and "jul 2025 a dez 2026". Days only when the period does not fill its months. */
export function periodText({ from, to }: { from: string; to: string }) {
  const [start, end] = [new Date(`${from.slice(0, 10)}T00:00Z`), new Date(`${to.slice(0, 10)}T00:00Z`)]
  const days = Math.round((end.getTime() - start.getTime()) / DAY_MS) + 1
  const months = Math.round(days / 30.44)
  const after = new Date(end.getTime() + DAY_MS)
  const whole = start.getUTCDate() === 1 && after.getUTCDate() === 1

  const size =
    months < 2 && !(whole && months === 1)
      ? count(days, "dia", "dias")
      : months >= 24 && months % 12 === 0
        ? `${months / 12} anos`
        : count(months, "mês", "meses")
  const name = (date: Date) => {
    const month = `${MONTH.format(date).replace(".", "")} ${date.getUTCFullYear()}`
    return whole ? month : `${date.getUTCDate()} ${month}`
  }
  const [first, last] = [name(start), name(end)]
  return { size, span: first === last ? first : `${first} a ${last}` }
}

const count = (n: number, one: string, many: string) => `${n} ${n === 1 ? one : many}`

/** The parts of the page that exist in this report, for the index. */
export function reportParts(report: Report): { id: string; label: string }[] {
  const { blocks, health, quality, next_steps: steps } = report
  return [
    { id: "resumo", label: "Resumo", on: true },
    { id: "achados", label: "Achados", on: blocks.length > 0 },
    { id: "saude", label: "Saúde dos dados", on: Boolean(health) },
    { id: "ressalvas", label: "Ressalvas", on: !health && quality.length > 0 },
    { id: "passos", label: "Próximos passos", on: steps.length > 0 },
  ]
    .filter((part) => part.on)
    .map(({ id, label }) => ({ id, label }))
}
