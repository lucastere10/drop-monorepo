"use client"

import Link from "next/link"

import { ReportList } from "@/components/report/report-list"
import { useReports } from "@/hooks/use-reports"

export default function ReportsPage() {
  const reports = useReports()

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
    </div>
  )
}
