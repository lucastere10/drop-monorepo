import { Check, ChevronDown, CircleDashed, type LucideIcon } from "lucide-react"
import type { ReactNode } from "react"

import { formatCount } from "@/components/report/facts"
import type { Health as HealthData, QualityIssue } from "@/lib/contracts"
import { barWidth, fullBar, issueGroups, sharePercent } from "@/lib/report-health"
import { cn } from "@/lib/utils"

/** What was checked in the data: what failed and where, what nobody could check, what passed. */
export function Health({ health, quality }: { health: HealthData; quality: QualityIssue[] }) {
  const { grade, passed, not_checked: unchecked, hidden } = health
  const full = quality.length > 0 ? fullBar(quality) : 0
  if (quality.length + passed.length + unchecked.length === 0) {
    return <p className="mt-2 leading-relaxed">Não havia o que conferir nestes dados.</p>
  }
  return (
    <>
      <p className="mt-2 max-w-[65ch] text-pretty leading-relaxed">
        Nota <strong className="font-medium">{grade}</strong>, de A a E. Ela segue o pior problema, e
        não a média.
      </p>

      {issueGroups(quality).map(({ effect, title, issues }, i) => (
        <Group
          key={effect}
          title={title}
          note={i === 0 ? `Linhas com o problema. Barra cheia: ${full}%` : undefined}
        >
          <ul className="divide-y divide-border border-t border-border">
            {issues.map((issue) => (
              <li key={`${issue.code}:${issue.columns.join()}`} className="break-inside-avoid">
                <Issue issue={issue} full={full} />
              </li>
            ))}
          </ul>
        </Group>
      ))}
      {hidden > 0 ? (
        <p className="border-t border-border pt-3 text-sm text-muted-foreground">
          {hidden === 1
            ? "Mais 1 problema menor ficou fora desta lista."
            : `Mais ${formatCount(hidden)} problemas menores ficaram fora desta lista.`}
        </p>
      ) : null}

      {unchecked.length > 0 ? (
        <Group title="Não deu para conferir">
          <ul className="divide-y divide-border border-t border-border text-sm">
            {unchecked.map(({ code, message }) => (
              <Line key={code + message} Icon={CircleDashed}>
                {message}
              </Line>
            ))}
          </ul>
        </Group>
      ) : null}

      {passed.length > 0 ? (
        <Group title="Conferido e sem problema">
          <ul className="grid gap-x-8 text-sm sm:grid-cols-2 print:grid-cols-2">
            {passed.map(({ code, message }) => (
              <Line key={code + message} Icon={Check} className="border-t border-border">
                {message}
              </Line>
            ))}
          </ul>
        </Group>
      ) : null}
    </>
  )
}

function Group({ title, note, children }: { title: string; note?: string; children: ReactNode }) {
  return (
    <div className="mt-7 print:mt-5">
      <div className="mb-2 flex flex-wrap items-baseline justify-between gap-x-4 break-after-avoid">
        <h3 className="text-sm font-semibold">{title}</h3>
        {note ? <p className="text-xs text-muted-foreground">{note}</p> : null}
      </div>
      {children}
    </div>
  )
}

/** The whole row opens the list of where the problem is. */
function Issue({ issue, full }: { issue: QualityIssue; full: number }) {
  const { message, count, total, rows } = issue
  const row = cn(
    "grid grid-cols-[minmax(0,1fr)_11rem] items-center gap-x-5 gap-y-2 py-3 text-sm print:py-1.5",
    "sm:grid-cols-[minmax(0,1fr)_6.5rem_11rem] print:grid-cols-[minmax(0,1fr)_6.5rem_11rem]"
  )
  const cells = (
    <>
      <span className="col-span-full min-w-0 sm:col-span-1 print:col-span-1">
        {message}{" "}
        {rows ? (
          <span className="inline-flex items-center gap-0.5 whitespace-nowrap text-xs text-muted-foreground underline decoration-border underline-offset-4 group-hover/issue:text-foreground print:hidden">
            Ver quais
            <ChevronDown
              className="size-3.5 transition-transform group-open/issue:rotate-180 motion-reduce:transition-none"
              strokeWidth={1.5}
              aria-hidden
            />
          </span>
        ) : null}
      </span>
      <Bar width={barWidth(issue, full)} />
      <span className="flex justify-between gap-3 whitespace-nowrap font-mono text-xs tabular-nums">
        <span className="w-12 text-right">{sharePercent(issue)}</span>
        <span className="text-muted-foreground">
          <span className="text-foreground">{formatCount(count)}</span> de {formatCount(total)}
        </span>
      </span>
    </>
  )
  if (!rows) return <div className={row}>{cells}</div>
  const more = count - rows.values.length
  return (
    <details className="group/issue">
      <summary
        className={cn(
          row,
          "cursor-pointer list-none outline-none transition-colors hover:bg-muted/40 focus-visible:ring-3 focus-visible:ring-ring/50 [&::-webkit-details-marker]:hidden"
        )}
      >
        {cells}
      </summary>
      <p className="break-words pb-4 font-mono text-xs leading-relaxed text-muted-foreground print:hidden">
        <span className="font-sans">{rows.label}: </span>
        <span className="text-foreground">{rows.values.join(", ")}</span>
        {more > 0 ? <span className="font-sans"> e mais {formatCount(more)}</span> : null}
      </p>
    </details>
  )
}

/** Made of borders, because every browser prints them. The numbers beside it say the same. */
function Bar({ width }: { width: string }) {
  return (
    <span aria-hidden className="block h-1.5 border-t-6 border-border">
      <span className="-mt-1.5 block border-t-6 border-foreground" style={{ width }} />
    </span>
  )
}

function Line({
  Icon,
  className,
  children,
}: {
  Icon: LucideIcon
  className?: string
  children: ReactNode
}) {
  return (
    <li className={cn("flex break-inside-avoid gap-2.5 py-2.5 print:py-1.5", className)}>
      <Icon className="mt-0.5 size-4 shrink-0" strokeWidth={1.5} aria-hidden />
      <span className="min-w-0">{children}</span>
    </li>
  )
}
