import { ArrowDown, Check } from "lucide-react"
import type { ReactNode } from "react"

import { formatCount } from "@/components/report/facts"
import type { Health, Report } from "@/lib/contracts"
import { firstLook } from "@/lib/report-health"
import { cn } from "@/lib/utils"

/** What a person reads in a minute: the conclusion, the grade of the data and what to look at. */
export function Summary({
  report,
  text,
  source,
}: {
  report: Report
  /** Puts the numbers in a text of the report. */
  text: (value: string) => ReactNode
  source?: string
}) {
  const { health } = report
  const { trust, look } = firstLook(report)
  const isLong = report.headline.length > 60
  return (
    <header id="resumo" className="report-enter scroll-mt-28">
      <div
        className={cn(
          health &&
            "grid gap-x-8 gap-y-7 sm:grid-cols-[minmax(0,1fr)_11rem] print:grid-cols-[minmax(0,1fr)_11rem]"
        )}
      >
        <div className="min-w-0">
          <h1
            className={cn(
              // The card takes part of the width, so a long headline needs smaller letters.
              !health
                ? "text-5xl sm:text-6xl"
                : isLong
                  ? "text-[2.5rem] sm:text-5xl"
                  : "text-5xl sm:text-[3.5rem]",
              "font-bebas text-balance break-words leading-[0.95] tracking-wide print:text-5xl"
            )}
          >
            {text(report.headline)}
          </h1>
          <p className="mt-5 max-w-[60ch] text-pretty text-lg leading-relaxed print:mt-4">
            {text(report.summary)}
          </p>
          {source ? <p className="mt-4 text-sm text-muted-foreground">{source}</p> : null}
        </div>
        {health ? <GradeCard health={health} /> : null}
      </div>

      {health && trust.length + look.length > 0 ? (
        <div className="mt-9 grid gap-x-8 gap-y-7 sm:grid-cols-2 print:mt-6 print:grid-cols-2">
          {trust.length > 0 ? (
            <ShortList title="Dá para confiar">
              {trust.map((message) => (
                <li key={message} className="flex gap-2.5 py-2.5 print:py-1.5">
                  <Check className="mt-0.5 size-4 shrink-0" strokeWidth={1.5} aria-hidden />
                  <span className="min-w-0">{message}</span>
                </li>
              ))}
            </ShortList>
          ) : null}
          {look.length > 0 ? (
            <ShortList title="Confira antes">
              {look.map(({ message, count }) => (
                <li
                  key={message}
                  className="flex items-baseline justify-between gap-4 py-2.5 print:py-1.5"
                >
                  <span className="min-w-0">{message}</span>
                  <span className="shrink-0 font-mono text-xs tabular-nums">
                    {formatCount(count)}
                  </span>
                </li>
              ))}
            </ShortList>
          ) : null}
        </div>
      ) : null}
    </header>
  )
}

/** Solid ink on the screen. On paper it is an outline: browsers may not print backgrounds. */
function GradeCard({ health }: { health: Health }) {
  return (
    <a
      href="#saude"
      className="group/card flex gap-5 self-start bg-foreground p-4 text-background outline-none transition-colors hover:bg-foreground/90 focus-visible:ring-3 focus-visible:ring-ring focus-visible:ring-offset-2 focus-visible:ring-offset-background sm:flex-col sm:gap-0 print:flex-col print:gap-0 print:border print:border-foreground print:bg-transparent print:text-foreground"
    >
      <span className="shrink-0">
        <span className="flex items-center justify-between gap-2 text-[13px]">
          Saúde dos dados
          <ArrowDown
            className="size-3.5 transition-transform group-hover/card:translate-y-0.5 motion-reduce:transition-none print:hidden"
            strokeWidth={1.5}
            aria-hidden
          />
        </span>
        <span className="mt-2 flex items-baseline gap-2">
          <span className="sr-only">nota </span>
          <span className="font-bebas text-7xl leading-[0.85]">{health.grade}</span>
          <span className="text-[13px] text-background/75 print:text-muted-foreground">
            de A a E
          </span>
        </span>
      </span>
      <span className="min-w-0 self-center text-pretty text-[13px] leading-snug sm:mt-4 sm:self-stretch sm:border-t sm:border-background/30 sm:pt-3 print:mt-4 print:self-stretch print:border-t print:border-border print:pt-3">
        {health.reason}
      </span>
    </a>
  )
}

function ShortList({ title, children }: { title: string; children: ReactNode }) {
  return (
    <div className="only:col-span-full">
      <h2 className="text-sm font-semibold">{title}</h2>
      <ul className="mt-2 divide-y divide-border border-t border-border text-sm">{children}</ul>
    </div>
  )
}
