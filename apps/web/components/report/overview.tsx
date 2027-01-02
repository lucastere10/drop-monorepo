import type { ReactNode } from "react"

import { FindingChart } from "@/components/report/charts/finding-chart"
import { formatValue } from "@/components/report/facts"
import type { Overview as OverviewData } from "@/lib/contracts"
import { periodText } from "@/lib/report-health"

/** The size of things. It always counts all the rows, also when the report is about a part. */
export function Overview({ overview }: { overview: OverviewData }) {
  const { figures, period, chart } = overview
  const dates = period ? periodText(period) : null
  return (
    <>
      <dl className="mt-5 flex flex-wrap gap-x-10 gap-y-5">
        {figures.map(({ label, value, format }) => (
          <Figure key={label} label={label}>
            {formatValue(value, format)}
          </Figure>
        ))}
        {dates ? <Figure label={dates.span}>{dates.size}</Figure> : null}
      </dl>
      {chart ? (
        <div className="mt-7 print:mt-5">
          <FindingChart chart={chart} short />
        </div>
      ) : null}
      <p className="mt-4 text-sm text-muted-foreground">
        Conta todos os dados enviados, mesmo quando o relatório fala só de uma parte.
      </p>
    </>
  )
}

function Figure({ label, children }: { label: string; children: ReactNode }) {
  return (
    <div className="flex flex-col-reverse justify-end gap-1">
      <dt className="text-sm text-muted-foreground">{label}</dt>
      <dd className="font-bebas text-4xl leading-none tracking-wide">{children}</dd>
    </div>
  )
}
