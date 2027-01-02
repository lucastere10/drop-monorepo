"use client"

import {
  useEffect,
  useId,
  useMemo,
  useRef,
  useState,
  type KeyboardEvent,
  type PointerEvent,
  type ReactNode,
} from "react"

import { cn } from "@/lib/utils"

/** One readable value of the chart, where it is, and what its tooltip says. */
export type Target = {
  x: number
  y: number
  title: string
  rows: { label: string; value: string }[]
  highlight?: boolean
}

export type Drawing = {
  height: number
  /** In reading order: the arrow keys follow it. */
  targets: Target[]
  /** What the pointer looks for: the closest point, or the closest one along an axis. */
  snap: "point" | "x" | "y"
  /** Targets in each row, when they form a grid. */
  columns?: number
  caption: string
  legend?: ReactNode
  marks: (active: number | null) => ReactNode
}

export type ChartTable = { head: string[]; rows: string[][] }

// Names for the colors, taken from the theme. Paper is always light, also in dark mode.
const COLORS = cn(
  "[--accent-mark:var(--chart-1)] [--ink:var(--foreground)] [--soft:var(--muted-foreground)]",
  "[--rule:var(--border)] [--surface:var(--background)]",
  "print:[--ink:oklch(0.22_0.01_85)] print:[--soft:oklch(0.42_0.01_85)]",
  "print:[--accent-mark:oklch(0.58_0.12_45)] print:[--surface:white]",
  "print:[--rule:oklch(0.82_0.008_85)]",
  "[--quiet:color-mix(in_oklab,var(--soft)_50%,var(--surface))]"
)

export function ChartFrame({
  draw,
  table,
  name,
  className,
}: {
  draw: (width: number) => Drawing
  table: ChartTable
  /** What a screen reader announces. */
  name: string
  className?: string
}) {
  const box = useRef<HTMLDivElement>(null)
  const [width, setWidth] = useState(640)
  const [active, setActive] = useState<number | null>(null)
  const [spoken, setSpoken] = useState("")
  const hint = useId()

  useEffect(() => {
    const element = box.current
    if (!element) return
    const observer = new ResizeObserver(([entry]) => {
      const next = Math.round(entry.contentRect.width)
      if (next > 0) setWidth(next)
    })
    observer.observe(element)
    return () => observer.disconnect()
  }, [])

  const drawing = useMemo(() => draw(width), [draw, width])
  const { targets, snap, columns = 1, height } = drawing
  const shown = active === null ? undefined : targets[active]

  function point(event: PointerEvent<HTMLDivElement>) {
    const area = event.currentTarget.getBoundingClientRect()
    const x = ((event.clientX - area.left) / area.width) * width
    const y = ((event.clientY - area.top) / area.height) * height
    let best = null
    let closest = Infinity
    targets.forEach((target, index) => {
      const dx = snap === "y" ? 0 : target.x - x
      const dy = snap === "x" ? 0 : target.y - y
      const distance = dx * dx + dy * dy
      if (distance < closest) {
        closest = distance
        best = index
      }
    })
    setActive(snap === "point" && closest > 48 * 48 ? null : best)
  }

  function choose(index: number) {
    const target = targets[index]
    setActive(index)
    setSpoken(
      [
        target.title,
        ...target.rows.map((row) => `${row.label}: ${row.value}`),
      ].join(", ")
    )
  }

  function move(event: KeyboardEvent<HTMLDivElement>) {
    const last = targets.length - 1
    const now = active ?? 0
    const next = {
      ArrowRight: now + 1,
      ArrowLeft: now - 1,
      ArrowDown: now + columns,
      ArrowUp: now - columns,
      Home: 0,
      End: last,
    }[event.key]
    if (event.key === "Escape") setActive(null)
    if (next === undefined) return
    event.preventDefault()
    if (next >= 0 && next <= last) choose(next)
  }

  return (
    <figure
      className={cn(
        "w-full max-w-180 break-inside-avoid text-(--ink) [print-color-adjust:exact]",
        COLORS,
        className
      )}
    >
      <div className="mb-3 flex flex-wrap items-center justify-between gap-x-4 gap-y-1 text-xs text-(--soft)">
        <p>{drawing.caption}</p>
        {drawing.legend}
      </div>
      <div
        ref={box}
        role="group"
        aria-roledescription="gráfico"
        aria-label={name}
        aria-describedby={hint}
        tabIndex={0}
        className="relative touch-pan-y rounded-sm outline-none focus-visible:ring-2 focus-visible:ring-ring focus-visible:ring-offset-4 focus-visible:ring-offset-background"
        onPointerMove={point}
        onPointerDown={point}
        onPointerLeave={() => setActive(null)}
        onFocus={(event) => {
          if (event.currentTarget.matches(":focus-visible")) {
            choose(
              Math.max(
                0,
                targets.findIndex((target) => target.highlight)
              )
            )
          }
        }}
        onBlur={() => {
          setActive(null)
          setSpoken("")
        }}
        onKeyDown={move}
      >
        <svg
          aria-hidden
          viewBox={`0 0 ${width} ${height}`}
          className="block h-auto w-full overflow-visible font-sans select-none"
        >
          {drawing.marks(active)}
        </svg>
        {shown && <Tooltip target={shown} width={width} height={height} />}
      </div>
      <p id={hint} className="sr-only">
        Use as setas para percorrer os valores. Há uma tabela com todos eles
        logo depois.
      </p>
      <p aria-live="polite" className="sr-only">
        {spoken}
      </p>
      <DataTable table={table} name={name} />
    </figure>
  )
}

function Tooltip({
  target,
  width,
  height,
}: {
  target: Target
  width: number
  height: number
}) {
  const below = target.y < 40 + 24 * target.rows.length
  const side = target.x < 110 ? "start" : target.x > width - 110 ? "end" : "mid"
  return (
    <div
      aria-hidden
      className={cn(
        "pointer-events-none absolute z-10 w-max max-w-56 border border-border bg-popover px-3 py-2 text-popover-foreground shadow-sm print:hidden",
        below ? "translate-y-3.5" : "-translate-y-[calc(100%+0.875rem)]",
        side === "mid" && "-translate-x-1/2"
      )}
      style={{
        top: `${(target.y / height) * 100}%`,
        left: side === "end" ? undefined : side === "start" ? 0 : target.x,
        right: side === "end" ? 0 : undefined,
      }}
    >
      <p className="mb-1 text-xs text-muted-foreground">{target.title}</p>
      {target.rows.map((row) => (
        <p key={row.label} className="text-xs text-muted-foreground">
          <strong className="text-sm font-semibold text-popover-foreground">
            {row.value}
          </strong>{" "}
          {row.label}
        </p>
      ))}
    </div>
  )
}

function DataTable({ table, name }: { table: ChartTable; name: string }) {
  return (
    <details className="mt-2 text-xs text-muted-foreground print:hidden">
      <summary className="w-fit cursor-pointer rounded-sm py-1 underline-offset-4 outline-none hover:underline focus-visible:ring-2 focus-visible:ring-ring">
        Ver os números
      </summary>
      <div
        className="mt-2 max-h-72 overflow-auto border border-border outline-none focus-visible:ring-2 focus-visible:ring-ring"
        role="region"
        aria-label="Tabela com os números do gráfico"
        tabIndex={0}
      >
        <table className="w-full text-left tabular-nums">
          <caption className="sr-only">{name}</caption>
          <thead className="sticky top-0 bg-muted text-foreground">
            <tr>
              {table.head.map((title) => (
                <th key={title} scope="col" className="px-3 py-2 font-medium">
                  {title}
                </th>
              ))}
            </tr>
          </thead>
          <tbody>
            {table.rows.map((row, index) => (
              <tr key={index} className="border-t border-border">
                {row.map((cell, column) =>
                  column === 0 ? (
                    <th
                      key={column}
                      scope="row"
                      className="px-3 py-1.5 font-normal"
                    >
                      {cell}
                    </th>
                  ) : (
                    <td key={column} className="px-3 py-1.5">
                      {cell}
                    </td>
                  )
                )}
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </details>
  )
}

/** A dashed vertical line with its name above the plot, moved inside when it would not fit. */
export function MarkLine({
  x,
  top,
  bottom,
  label,
  width,
}: {
  x: number
  top: number
  bottom: number
  label: string
  width: number
}) {
  const end = x + label.length * 6.8 > width
  return (
    <g>
      <line
        x1={x}
        x2={x}
        y1={top - 6}
        y2={bottom}
        stroke="var(--soft)"
        strokeWidth={1.5}
        strokeDasharray="6 4"
      />
      <text
        x={end ? width : x}
        y={top - 12}
        textAnchor={end ? "end" : "start"}
        className="fill-(--ink) text-xs font-medium"
      >
        {label}
      </text>
    </g>
  )
}

/**
 * A number worth reading at a glance. The halo keeps it clear of the lines it sits on,
 * except on paper: a PDF would hold the text twice.
 */
export function KeyValue({
  x,
  y,
  anchor,
  children,
}: {
  x: number
  y: number
  anchor: "start" | "middle" | "end"
  children: ReactNode
}) {
  return (
    <text
      x={x}
      y={y}
      textAnchor={anchor}
      stroke="var(--surface)"
      strokeWidth={4}
      strokeLinejoin="round"
      className="fill-(--ink) text-sm font-semibold [paint-order:stroke] print:[stroke:none]"
    >
      {children}
    </text>
  )
}

export function AxisText({
  x,
  y,
  children,
  anchor = "middle",
}: {
  x: number
  y: number
  children: ReactNode
  anchor?: "start" | "middle" | "end"
}) {
  return (
    <text
      x={x}
      y={y}
      textAnchor={anchor}
      className="fill-(--soft) text-xs tabular-nums"
    >
      {children}
    </text>
  )
}
