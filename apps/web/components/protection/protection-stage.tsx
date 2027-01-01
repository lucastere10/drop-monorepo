"use client"

import { CircleAlert, CircleCheck } from "lucide-react"
import { useEffect, useEffectEvent, useRef, useState, type CSSProperties } from "react"

import type { ProtectedColumnPreview, ProtectionProgress } from "@/lib/contracts"
import { cn } from "@/lib/utils"

/** What is on screen. `done` comes after the masked columns had time to be read. */
export type ProtectionStep = ProtectionProgress["step"] | "done"

const STEPS: ProtectionStep[] = ["reading", "searching", "found", "protected", "done"]

/** How long each step stays on screen, in ms. The real work takes a blink; a person needs longer. */
const HOLD = { reading: 700, searching: 900, found: 1400, protected: 1700, done: 0 }

/** More columns than this do not fit the drop area: the rest goes into the count. */
const MAX_COLUMNS = 4
const MAX_ROWS = 3

type ProtectionStageProps = {
  /** The latest report from the protection. It can jump ahead: the stage still shows every step. */
  readonly progress: ProtectionProgress
  /** Called when the step on screen changes. Wait for `done` before you leave the stage. */
  readonly onStep?: (step: ProtectionStep) => void
  readonly className?: string
}

/** Shows the protection of personal data as it happens. Use a new `key` to start over. */
export function ProtectionStage({ progress, onStep, className }: ProtectionStageProps) {
  const columns = "columns" in progress ? progress.columns : []
  const step = usePacedStep(progress)
  const [fileName, setFileName] = useState("")
  const notify = useEffectEvent((next: ProtectionStep) => onStep?.(next))

  // Kept here because only the first step brings the name.
  if (progress.step === "reading" && progress.file_name !== fileName) {
    setFileName(progress.file_name)
  }

  useEffect(() => notify(step), [step])

  const showColumns = step !== "reading" && step !== "searching"

  return (
    <div className={cn("w-full", className)}>
      {showColumns ? (
        columns.length > 0 && <Columns columns={columns} step={step} />
      ) : (
        <EmptySheet searching={step === "searching"} />
      )}
      <p
        role="status"
        className="mt-4 flex min-h-5 items-center justify-center gap-2 text-center text-sm"
      >
        <StatusLine step={step} fileName={fileName} columns={columns} />
      </p>
    </div>
  )
}

/** Walks one step at a time toward the latest one, and holds each step for its minimum time. */
function usePacedStep(latest: ProtectionProgress): ProtectionStep {
  const [index, setIndex] = useState(0)
  const shownAt = useRef(0)
  const step = STEPS[index]
  const ready = STEPS.indexOf(latest.step) > index || step === "protected"
  const nothingFound = step === "found" && "columns" in latest && latest.columns.length === 0
  const hold = nothingFound ? 0 : HOLD[step]

  useEffect(() => {
    shownAt.current = performance.now()
  }, [index])

  useEffect(() => {
    if (!ready) return
    const left = hold - (performance.now() - shownAt.current)
    const id = window.setTimeout(() => setIndex((i) => i + 1), Math.max(0, left))
    return () => window.clearTimeout(id)
  }, [ready, hold, index])

  return step
}

function StatusLine({
  step,
  fileName,
  columns,
}: {
  step: ProtectionStep
  fileName: string
  columns: ProtectedColumnPreview[]
}) {
  if (step === "reading" || step === "searching") {
    const text =
      step === "searching"
        ? "Procurando dados pessoais"
        : fileName
          ? `Lendo ${fileName}`
          : "Lendo o arquivo"
    return (
      <span className="min-w-0 truncate font-mono text-xs text-muted-foreground">
        {text}
        <span aria-hidden className="animate-stream-blink">
          _
        </span>
      </span>
    )
  }

  const n = columns.length
  if (n === 0) {
    return (
      <>
        <CircleCheck className="size-4 shrink-0" strokeWidth={1.75} aria-hidden />
        Nenhum dado pessoal encontrado
      </>
    )
  }
  if (step === "found") {
    return (
      <span className="flex items-center gap-2 text-destructive">
        <CircleAlert className="size-4 shrink-0" strokeWidth={1.75} aria-hidden />
        {n === 1 ? "1 coluna com dados pessoais" : `${n} colunas com dados pessoais`}
      </span>
    )
  }
  return (
    <>
      <CircleCheck className="size-4 shrink-0" strokeWidth={1.75} aria-hidden />
      {n === 1 ? "1 coluna mascarada" : `${n} colunas mascaradas`}
    </>
  )
}

const SHEET = "grid grid-cols-2 border-l border-t border-border sm:grid-cols-(--sheet)"
const COLUMN = "min-w-0 overflow-hidden border-b border-r border-border"

/** A sheet with nothing in it yet: the columns are only known after the search. */
function EmptySheet({ searching }: { searching: boolean }) {
  return (
    <div aria-hidden className="relative overflow-hidden">
      <div className={SHEET} style={{ "--sheet": "repeat(4, 1fr)" } as CSSProperties}>
        {[40, 30, 36, 52].map((width) => (
          <div key={width} className={cn(COLUMN, "px-3 py-2")}>
            <Bar width={width} className="*:bg-border" />
            <Bar width={88} />
            <Bar width={64} />
            <Bar width={76} className="max-sm:hidden" />
          </div>
        ))}
      </div>
      {searching ? <div className="protect-scan absolute inset-0 border-l border-foreground" /> : null}
    </div>
  )
}

function Bar({ width, className }: { width: number; className?: string }) {
  return (
    <div className={cn("flex h-6 items-center *:bg-muted", className)}>
      <div className="h-1.5" style={{ width: `${width}%` }} />
    </div>
  )
}

function Columns({ columns, step }: { columns: ProtectedColumnPreview[]; step: ProtectionStep }) {
  const shown = columns.slice(0, MAX_COLUMNS)
  const hidden = columns.length - shown.length
  const showTable = new Set(columns.map((c) => c.table)).size > 1
  const masked = step !== "found"

  return (
    <>
      <ul
        data-step={step}
        className={cn("protect-sheet", SHEET, shown.length === 1 && "max-sm:grid-cols-1")}
        style={{ "--sheet": `repeat(${shown.length}, 1fr)` } as CSSProperties}
      >
        {shown.map((column, i) => (
          <li
            key={`${column.table}.${column.name}`}
            className={cn(COLUMN, "text-left")}
            style={{ "--col": i } as CSSProperties}
          >
            <div className="protect-column px-3 py-2">
              <p className="flex h-6 items-center justify-between gap-2 font-mono text-[11px]">
                <span className="truncate" title={column.name}>
                  {showTable ? (
                    <span className="text-muted-foreground">{column.table}.</span>
                  ) : null}
                  {column.name}
                </span>
                <span className="grid shrink-0 *:col-start-1 *:row-start-1">
                  <CircleAlert className="protect-before size-3.5" strokeWidth={1.75} aria-hidden />
                  <CircleCheck className="protect-after size-3.5" strokeWidth={1.75} aria-hidden />
                </span>
                <span className="sr-only">{masked ? "mascarada" : "com dados pessoais"}</span>
              </p>
              <div aria-hidden>
                {column.samples.slice(0, MAX_ROWS).map((sample, row) => (
                  <p
                    key={row}
                    className={cn(
                      "flex h-6 items-center font-mono text-[11px]",
                      row === 2 && "max-sm:hidden",
                    )}
                    style={{ "--row": row } as CSSProperties}
                  >
                    <span className="protect-value grid min-w-0 *:col-start-1 *:row-start-1 *:truncate">
                      {/* The real value leaves the page as soon as the tape has covered it. */}
                      {step === "done" ? null : (
                        <span className="protect-before">{sample.original}</span>
                      )}
                      <span className="protect-after">{sample.masked}</span>
                    </span>
                  </p>
                ))}
              </div>
            </div>
          </li>
        ))}
      </ul>
      {hidden > 0 ? (
        <p className="mt-2 text-center font-mono text-[11px] text-muted-foreground">
          {hidden === 1 ? "e mais 1 coluna" : `e mais ${hidden} colunas`}
        </p>
      ) : null}
    </>
  )
}
