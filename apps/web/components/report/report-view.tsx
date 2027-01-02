import type { ReactNode } from "react"

import { fillFacts, formatCount } from "@/components/report/facts"
import { Health } from "@/components/report/health"
import { Overview } from "@/components/report/overview"
import { Section } from "@/components/report/section"
import { Summary } from "@/components/report/summary"
import type { ChartType, Finding, Report } from "@/lib/contracts"
import { cn } from "@/lib/utils"

const CAVEATS: Record<Finding["caveats"][number], string> = {
  small_sample: "São poucas linhas: trate como indício.",
  many_empty_values: "Há muitos valores vazios nesta conta.",
  not_a_cause: "Os dois andam juntos, mas isso não prova a causa.",
  depends_on_quality_issue: "Depende de uma das ressalvas no fim do relatório.",
  incomplete_period: "Um dos períodos tem menos dados do que os outros: não compare o total dele.",
}

const CHART_NAMES: Record<ChartType, string> = {
  strip: "pontos com linha de corte",
  scatter: "dispersão",
  heatmap: "mapa de calor",
  line: "linha no tempo",
  pareto: "barras com acumulado",
  dumbbell: "antes e depois",
  interval: "média de cada grupo",
  bar: "barras",
}

type ReportViewProps = {
  readonly report: Report
  /** Draws the chart of a finding. Without it, the report keeps the place of each chart. */
  readonly renderChart?: (finding: Finding) => ReactNode
  /** Controls of one block. They do not print. */
  readonly blockActions?: (blockId: string, index: number) => ReactNode
  /** Blocks that have just changed: they light up for a moment. */
  readonly freshBlocks?: ReadonlySet<string>
  /** One line under the summary: where the data comes from. */
  readonly source?: string
  readonly className?: string
}

/**
 * The report, for the screen and for paper. The column is 672px wide, the same as an A4 page with
 * 16mm margins, so charts and line breaks are the same in the PDF.
 */
export function ReportView({
  report,
  renderChart,
  blockActions,
  freshBlocks,
  source,
  className,
}: ReportViewProps) {
  const { blocks, findings, quality, overview, health, next_steps: nextSteps } = report
  const text = (value: string) => <FilledText text={value} findings={findings} />
  const first = overview ? 2 : 1

  return (
    <article className={cn("mx-auto w-full max-w-[44.5rem] px-5 print:max-w-none print:px-0", className)}>
      <p className="font-bebas mb-8 hidden text-2xl leading-none tracking-[0.04em] print:block">
        DRO/P
      </p>

      <Summary report={report} text={text} source={source} />

      {overview ? (
        <Section order={1} title="Panorama">
          <Overview overview={overview} />
        </Section>
      ) : null}

      {blocks.length > 0 ? (
        <div id="achados" className="scroll-mt-11">
          {blocks.map((block, i) => {
            const finding = findings.find((f) => f.id === block.finding_id)
            return (
              <Section
                key={block.id}
                id={block.id}
                order={i + first}
                title={text(block.title)}
                actions={blockActions?.(block.id, i)}
                fresh={freshBlocks?.has(block.id)}
                moves
              >
                <p className="mt-2 max-w-[65ch] text-pretty leading-relaxed">{text(block.text)}</p>
                {finding ? (
                  <figure className="mt-6">
                    {renderChart ? renderChart(finding) : <ChartPlace finding={finding} />}
                    <figcaption className="mt-3 space-y-1 text-sm text-muted-foreground">
                      {finding.caveats.map((caveat) => (
                        <p key={caveat}>
                          {caveat === "depends_on_quality_issue" && health ? (
                            <DependsOnHealth />
                          ) : (
                            CAVEATS[caveat]
                          )}
                        </p>
                      ))}
                      <p className="font-mono text-[11px]">
                        {finding.kind === "requested"
                          ? "Gráfico pedido no chat, direto dos dados"
                          : `Base: ${formatCount(finding.n)} ${finding.n === 1 ? "linha" : "linhas"}`}
                        {finding.scope ? ` · só ${finding.scope.label}: ${finding.scope.value}` : null}
                      </p>
                    </figcaption>
                  </figure>
                ) : null}
              </Section>
            )
          })}
        </div>
      ) : null}

      {health ? (
        <Section id="saude" order={blocks.length + first} title="Saúde dos dados" canSplit>
          <Health health={health} quality={quality} />
        </Section>
      ) : quality.length > 0 ? (
        <Section id="ressalvas" order={blocks.length + first} title="Ressalvas sobre os dados" canSplit>
          <ul className="mt-3 divide-y divide-border">
            {quality.map((issue) => (
              <li
                key={`${issue.code}:${issue.columns.join()}`}
                className="flex break-inside-avoid items-baseline justify-between gap-6 py-3 print:py-1"
              >
                <p className="min-w-0 text-sm">{issue.message}</p>
                <p className="shrink-0 font-mono text-xs tabular-nums">
                  {formatCount(issue.count)}{" "}
                  <span className="text-muted-foreground">de {formatCount(issue.total)}</span>
                </p>
              </li>
            ))}
          </ul>
        </Section>
      ) : null}

      {nextSteps.length > 0 ? (
        <Section id="passos" order={blocks.length + first + 1} title="Próximos passos">
          <ul className="mt-3 divide-y divide-border">
            {nextSteps.map((step) => (
              <li key={step} className="py-3 print:py-1 print:text-sm">
                {text(step)}
              </li>
            ))}
          </ul>
        </Section>
      ) : null}
    </article>
  )
}

function DependsOnHealth() {
  return (
    <>
      Usa dados com problema. Veja em{" "}
      <a
        href="#saude"
        className="underline decoration-border underline-offset-4 outline-none hover:text-foreground focus-visible:ring-3 focus-visible:ring-ring/50 print:no-underline"
      >
        Saúde dos dados
      </a>
      .
    </>
  )
}

function FilledText({ text, findings }: { text: string; findings: Finding[] }) {
  return fillFacts(text, findings).map((part, i) =>
    part.isFact ? (
      <span key={i} className="whitespace-nowrap font-medium tabular-nums">
        {part.text}
      </span>
    ) : (
      part.text
    )
  )
}

function ChartPlace({ finding }: { finding: Finding }) {
  return (
    <div className="flex h-64 items-center justify-center border border-dashed border-border px-6 print:h-52">
      <p className="text-center text-sm text-muted-foreground">
        Gráfico: {CHART_NAMES[finding.chart.type]}
      </p>
    </div>
  )
}
