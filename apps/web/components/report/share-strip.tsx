"use client"

import { useState } from "react"

import { formatMoment, type ReportDetail } from "@/lib/reports"

/** The public link, in the page itself: what it shows, and how to turn it off. */
export function ShareStrip({
  report,
  hasNames,
  busy,
  onStop,
}: {
  report: ReportDetail
  hasNames: boolean
  busy: boolean
  onStop: () => void
}) {
  const [copied, setCopied] = useState(false)
  const link = `${window.location.origin}/share/relatorio/${report.share_token}`

  async function copy() {
    try {
      await navigator.clipboard.writeText(link)
      setCopied(true)
      window.setTimeout(() => setCopied(false), 2000)
    } catch {
      // Some browsers refuse it: the field is there to copy by hand.
    }
  }

  return (
    <section
      aria-label="Link do relatório"
      className="border-b border-border bg-muted/40 print:hidden"
    >
      <div className="mx-auto flex max-w-[44.5rem] flex-wrap items-center gap-x-4 gap-y-2 px-5 py-3">
        <input
          readOnly
          value={link}
          aria-label="Endereço do link"
          onFocus={(event) => event.target.select()}
          className="min-w-0 flex-1 basis-60 border border-border bg-background px-3 py-2 font-mono text-xs outline-none focus-visible:ring-3 focus-visible:ring-ring/50"
        />
        <button
          type="button"
          onClick={() => void copy()}
          className="min-w-28 bg-foreground px-4 py-2 text-sm text-background outline-none focus-visible:ring-3 focus-visible:ring-ring/50"
        >
          <span aria-live="polite">{copied ? "Copiado" : "Copiar link"}</span>
        </button>
        <button
          type="button"
          disabled={busy}
          onClick={onStop}
          className="py-2 text-sm text-muted-foreground underline decoration-border underline-offset-4 outline-none hover:text-foreground focus-visible:ring-3 focus-visible:ring-ring/50"
        >
          Desativar
        </button>
        <p className="basis-full text-xs text-muted-foreground">
          Quem tem o link vê só o relatório
          {hasNames ? ", com os códigos no lugar dos nomes" : ""}.
          {report.expires_at ? ` Ele vale até ${formatMoment(report.expires_at)}.` : ""}
        </p>
      </div>
    </section>
  )
}
