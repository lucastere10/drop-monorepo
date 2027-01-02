import type { CSSProperties, ReactNode } from "react"

import { cn } from "@/lib/utils"

/** One part of the report, under a thin line. */
export function Section({
  id,
  order,
  title,
  actions,
  fresh = false,
  canSplit = false,
  moves = false,
  children,
}: {
  id?: string
  order: number
  title: ReactNode
  actions?: ReactNode
  fresh?: boolean
  /** A long list may go on in the next page. Everything else stays in one piece. */
  canSplit?: boolean
  /** The reader can change its place, and it slides there. */
  moves?: boolean
  children: ReactNode
}) {
  return (
    <section
      id={id}
      data-fresh={fresh || undefined}
      className={cn(
        // The line stops at the bottom of the index, which stays on top.
        "report-section group/section relative mt-12 scroll-mt-11 pt-8 print:mt-4 print:pt-4",
        !canSplit && "break-inside-avoid"
      )}
      style={
        {
          "--order": order,
          viewTransitionName: moves ? `block-${id}` : undefined,
        } as CSSProperties
      }
    >
      <div className="report-enter">
        <div className="flex items-start justify-between gap-4">
          <h2 className="break-after-avoid text-balance text-xl font-semibold leading-snug">
            {title}
          </h2>
          {actions ? <div className="-mt-1 shrink-0 print:hidden">{actions}</div> : null}
        </div>
        {children}
      </div>
    </section>
  )
}
