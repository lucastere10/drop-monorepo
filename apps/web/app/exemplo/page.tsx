import type { Metadata } from "next"

import { FindingChart } from "@/components/report/charts/finding-chart"
import { PrintButton } from "@/components/report/print-button"
import { ReportBar } from "@/components/report/report-bar"
import { ReportView } from "@/components/report/report-view"
import { SiteHeader } from "@/components/site-header"
import type { Report } from "@/lib/contracts"
import { reportParts } from "@/lib/report-health"

// A copy of contracts/examples/report.json: see scripts/sync-example.mjs.
import example from "./report.json"

// No page links here yet, and search engines should not either.
export const metadata: Metadata = {
  title: "Relatório de exemplo · DRO/P",
  robots: { index: false },
}

export default function ExampleReportPage() {
  return (
    <>
      <div className="print:hidden">
        <SiteHeader rightExtra={<PrintButton />} />
      </div>
      <ReportBar parts={reportParts(example as Report)} />
      <main className="py-12 sm:py-16 print:py-0">
        <ReportView
          report={example as Report}
          renderChart={(finding) => <FindingChart chart={finding.chart} />}
          source="Exemplo com a Vaga-lume, uma loja fictícia. Todos os dados são inventados."
        />
      </main>
    </>
  )
}
