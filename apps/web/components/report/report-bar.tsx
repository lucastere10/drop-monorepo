"use client"

import { useEffect, useState, type ReactNode } from "react"

import { cn } from "@/lib/utils"

type Part = { id: string; label: string }

/**
 * The index of the report, always in view, and what can be done with it. In a narrow window the
 * actions have their own row, which leaves with the page; the index stays.
 */
export function ReportBar({
  parts,
  actions,
  aside = false,
}: {
  parts: Part[]
  actions?: ReactNode
  /** The chat is open beside the report: a row needs a wider window. */
  aside?: boolean
}) {
  const here = useHere(parts)
  return (
    <div
      className={cn(
        "sticky top-0 z-20 border-b border-border bg-background [view-transition-name:report-bar] print:hidden",
        actions && "-top-11",
        actions && (aside ? "min-[90rem]:top-0" : "lg:top-0")
      )}
    >
      <div
        className={cn(
          "relative mx-auto flex max-w-[44.5rem] flex-col-reverse px-5",
          actions &&
            (aside
              ? "min-[90rem]:max-w-6xl min-[90rem]:flex-row"
              : "lg:max-w-6xl lg:flex-row")
        )}
      >
        <nav
          aria-label="Partes do relatório"
          className={cn(
            "flex h-11 gap-5 text-sm",
            // On the same line as the text below, while the actions follow the header.
            actions &&
              (aside
                ? "min-[90rem]:ml-[calc(50%-21rem)]"
                : "lg:ml-[calc(50%-21rem)]")
          )}
        >
          {parts.map(({ id, label }) => (
            <a
              key={id}
              href={`#${id}`}
              aria-current={here === id ? "location" : undefined}
              className="relative flex items-center whitespace-nowrap text-muted-foreground outline-none transition-colors after:absolute after:inset-x-0 after:-bottom-px after:h-0.5 after:bg-foreground after:opacity-0 after:transition-opacity hover:text-foreground focus-visible:ring-3 focus-visible:ring-ring/50 aria-[current]:text-foreground aria-[current]:after:opacity-100"
            >
              <Label text={label} />
            </a>
          ))}
        </nav>
        {actions ? (
          <div
            role="toolbar"
            aria-label="Relatório"
            className={cn(
              "flex h-11 items-center justify-between gap-5 overflow-x-auto whitespace-nowrap text-sm [scrollbar-width:none] sm:justify-end",
              aside ? "min-[90rem]:ml-auto" : "lg:ml-auto"
            )}
          >
            {actions}
          </div>
        ) : null}
      </div>
    </div>
  )
}

/** On a phone only the main word shows, and the whole name is still read aloud. */
function Label({ text }: { text: string }) {
  const short = SHORT[text]
  if (!short) return text
  return (
    <>
      <span className="max-sm:sr-only">{text}</span>
      <span aria-hidden className="sm:hidden">
        {short}
      </span>
    </>
  )
}

const SHORT: Record<string, string> = {
  "Saúde dos dados": "Saúde",
  "Próximos passos": "Passos",
}

/** The part being read: the last one that started above a line in the upper third of the window. */
function useHere(parts: Part[]) {
  const ids = parts.map((part) => part.id).join()
  const [here, setHere] = useState(parts[0]?.id)
  useEffect(() => {
    const all = ids.split(",")
    let frame = 0
    function look() {
      frame = 0
      const view = window.innerHeight
      const left = document.documentElement.scrollHeight - view - window.scrollY
      const top = (id: string) => document.getElementById(id)?.getBoundingClientRect().top ?? Infinity
      const asked = window.location.hash.slice(1)
      if (left < 2 && all.includes(asked) && top(asked) >= 0 && top(asked) < view) {
        // The page ended before the part that was asked for could reach the top.
        setHere(asked)
        return
      }
      // The last parts can never reach the top, so the line goes down to them at the end.
      const line = Math.max(view * 0.3, view - left)
      setHere(all.filter((id) => top(id) <= line).at(-1) ?? all[0])
    }
    const later = () => {
      frame ||= requestAnimationFrame(look)
    }
    later()
    const events = ["scroll", "resize", "hashchange"]
    events.forEach((name) => window.addEventListener(name, later, { passive: true }))
    return () => {
      cancelAnimationFrame(frame)
      events.forEach((name) => window.removeEventListener(name, later))
    }
  }, [ids])
  return here
}
