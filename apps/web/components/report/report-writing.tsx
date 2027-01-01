import { Check } from "lucide-react"

import type { ReportDetail } from "@/lib/reports"
import { cn } from "@/lib/utils"

const STEPS = [
  { id: "waiting", text: "Receber os dados, já mascarados" },
  { id: "crossing", text: "Cruzar as colunas e descartar coincidências" },
  { id: "writing", text: "Escolher os achados, escrever e conferir os números" },
]

/** While the report does not exist: what Drop is doing now, as the server tells it. */
export function ReportWriting({ step }: { step: ReportDetail["step"] }) {
  const now = Math.max(
    0,
    STEPS.findIndex((s) => s.id === step)
  )
  return (
    <div className="mx-auto w-full max-w-[44.5rem] px-5">
      <h1 className="font-bebas text-balance text-5xl leading-[0.95] tracking-wide sm:text-6xl">
        Escrevendo o relatório
      </h1>
      <p role="status" className="sr-only">
        {STEPS[now].text}
      </p>
      <ol className="mt-8 divide-y divide-border border-y border-border">
        {STEPS.map(({ id, text }, i) => (
          <li
            key={id}
            aria-current={i === now ? "step" : undefined}
            className={cn(
              "flex items-center gap-3 py-3.5 text-sm transition-colors duration-300",
              i > now && "text-muted-foreground"
            )}
          >
            <span className="flex size-4 items-center justify-center">
              {i < now ? (
                <Check className="size-4" strokeWidth={1.75} aria-label="feito" />
              ) : (
                <span
                  aria-hidden
                  className={cn(
                    "size-2 rounded-full",
                    i === now ? "animate-drop-pulse bg-foreground" : "bg-border"
                  )}
                />
              )}
            </span>
            {text}
          </li>
        ))}
      </ol>
      <p className="mt-4 text-sm text-muted-foreground">
        Costuma levar menos de um minuto. Você pode fechar esta página e voltar depois.
      </p>
    </div>
  )
}
