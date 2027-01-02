import type { Metadata } from "next"
import Link from "next/link"
import { cache } from "react"

import { FindingChart } from "@/components/report/charts/finding-chart"
import { PrintButton } from "@/components/report/print-button"
import { ReportBar } from "@/components/report/report-bar"
import { ReportView } from "@/components/report/report-view"
import { SiteHeader } from "@/components/site-header"
import { apiBaseUrl } from "@/lib/api"
import { reportParts } from "@/lib/report-health"
import type { SharedReport } from "@/lib/reports"

type Props = { params: Promise<{ token: string }> }

const load = cache(async (token: string): Promise<SharedReport | "missing" | "unavailable"> => {
  try {
    const url = `${apiBaseUrl()}/api/share/reports/${encodeURIComponent(token)}/`
    const response = await fetch(url, { cache: "no-store" })
    if (response.status === 404) return "missing"
    return response.ok ? await response.json() : "unavailable"
  } catch {
    return "unavailable"
  }
})

export async function generateMetadata({ params }: Props): Promise<Metadata> {
  const report = await load((await params).token)
  return {
    title: typeof report === "string" ? "Relatório · DRO/P" : `${report.title} · DRO/P`,
    // The link is for who received it.
    robots: { index: false },
  }
}

export default async function SharedReportPage({ params }: Props) {
  const report = await load((await params).token)
  const found = typeof report !== "string"
  return (
    <>
      <div className="print:hidden">
        <SiteHeader rightExtra={found ? <PrintButton /> : null} />
      </div>
      {found ? <ReportBar parts={reportParts(report.content)} /> : null}
      <main className="py-12 sm:py-16 print:py-0">
        {found ? (
          <ReportView
            report={report.content}
            source={`Feito com ${report.source}.`}
            renderChart={(finding) => <FindingChart chart={finding.chart} />}
          />
        ) : (
          <div className="mx-auto max-w-[44.5rem] space-y-4 px-5">
            <h1 className="font-bebas text-balance text-5xl leading-[0.95] tracking-wide">
              {report === "missing" ? "Este link não vale mais" : "Não consegui abrir agora"}
            </h1>
            <p>
              {report === "missing"
                ? "Quem fez o relatório desativou o link, ou ele passou do prazo."
                : "O servidor do Drop não está respondendo. Tente de novo em alguns minutos."}
            </p>
            <Link href="/" className="underline underline-offset-4">
              Conhecer o Drop
            </Link>
          </div>
        )}
      </main>
    </>
  )
}
