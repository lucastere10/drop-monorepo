"use client"

import Link from "next/link"
import { useState } from "react"

import { DropArea, useFileDrop } from "@/components/protection/drop-area"
import { ReportList } from "@/components/report/report-list"
import { SampleDialog } from "@/components/sample-dialog"
import { useProtectedUpload } from "@/hooks/use-protected-upload"
import { useReports } from "@/hooks/use-reports"
import { loadSample, SAMPLES, type Sample } from "@/lib/samples"

export default function DashboardPage() {
  const upload = useProtectedUpload()
  const drop = useFileDrop(upload)
  const reports = useReports()
  const [samplesOpen, setSamplesOpen] = useState(false)

  async function trySample(sample: Sample) {
    setSamplesOpen(false)
    try {
      await upload.start(await loadSample(sample))
    } catch {
      upload.setError("Não foi possível carregar o exemplo.")
    }
  }

  return (
    <div className="min-h-full" {...drop.props}>
      <div className="mx-auto max-w-3xl px-5 py-10">
        <h1 className="font-bebas text-4xl tracking-wide sm:text-5xl">Novo relatório</h1>
        <p className="mt-1 text-sm text-muted-foreground">
          Os nomes que o Drop reconhece ficam no seu computador.
        </p>
        <div className="mt-6">
          <DropArea upload={upload} dragging={drop.dragging} />
        </div>
        <button
          type="button"
          disabled={upload.busy}
          onClick={() => setSamplesOpen(true)}
          className="mt-4 text-sm text-muted-foreground underline decoration-border underline-offset-4 hover:text-foreground disabled:opacity-50"
        >
          Testar com um exemplo
        </button>

        <section className="mt-12">
          <div className="mb-3 flex items-baseline justify-between gap-3">
            <h2 className="text-xl font-semibold">Recentes</h2>
            <Link
              href="/analyses"
              className="text-sm text-muted-foreground underline decoration-border underline-offset-4 hover:text-foreground"
            >
              Ver todos
            </Link>
          </div>
          {reports.data?.length ? (
            <ReportList reports={reports.data.slice(0, 6)} />
          ) : (
            <p
              role={reports.isError ? "alert" : undefined}
              className="border-y border-border py-4 text-sm text-muted-foreground"
            >
              {reports.isLoading
                ? "Carregando…"
                : reports.isError
                  ? reports.error.message
                  : "Seus relatórios aparecem aqui."}
            </p>
          )}
        </section>
      </div>

      <SampleDialog
        open={samplesOpen}
        onClose={() => setSamplesOpen(false)}
        samples={SAMPLES}
        onSelect={(sample) => void trySample(sample)}
        disabled={upload.busy}
      />
    </div>
  )
}
