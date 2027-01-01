"use client"

import Link from "next/link"
import { useQuery } from "@tanstack/react-query"

import { ReportList } from "@/components/report/report-list"
import { useReports } from "@/hooks/use-reports"
import { request } from "@/lib/reports"

type OldAnalysis = { id: string; title: string; n_rows: number; n_cols: number }

export default function ReportsPage() {
  const reports = useReports()
  // Made before the reports. They open in their own page, and no new one is created.
  const old = useQuery({
    queryKey: ["analyses"],
    queryFn: () => request<OldAnalysis[]>("/api/analyses"),
  })

  return (
    <div className="mx-auto max-w-3xl px-5 py-10">
      <div className="flex items-end justify-between gap-4">
        <h1 className="font-bebas text-4xl tracking-wide sm:text-5xl">Relatórios</h1>
        <Link
          href="/dashboard"
          className="text-sm text-muted-foreground underline decoration-border underline-offset-4 hover:text-foreground"
        >
          Novo
        </Link>
      </div>
      <div className="mt-6">
        {reports.data?.length ? (
          <ReportList reports={reports.data} />
        ) : (
          <p
            role={reports.isError ? "alert" : undefined}
            className="border-y border-border py-4 text-sm text-muted-foreground"
          >
            {reports.isLoading
              ? "Carregando…"
              : reports.isError
                ? reports.error.message
                : "Nenhum relatório ainda."}
          </p>
        )}
      </div>

      {old.data?.length ? (
        <section className="mt-12">
          <h2 className="text-xl font-semibold">Análises antigas</h2>
          <ul className="mt-3 divide-y divide-border border-y border-border">
            {old.data.map((analysis) => (
              <li key={analysis.id}>
                <Link
                  href={`/analyses/${analysis.id}`}
                  className="flex items-baseline justify-between gap-6 py-3.5 transition-colors hover:bg-muted/30"
                >
                  <span className="min-w-0 truncate text-sm">{analysis.title}</span>
                  <span className="shrink-0 font-mono text-[11px] text-muted-foreground">
                    {analysis.n_rows} × {analysis.n_cols}
                  </span>
                </Link>
              </li>
            ))}
          </ul>
        </section>
      ) : null}
    </div>
  )
}
