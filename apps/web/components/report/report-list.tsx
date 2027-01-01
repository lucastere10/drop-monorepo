import Link from "next/link"

import { formatDay, type ReportListItem } from "@/lib/reports"

const STATUS: Record<ReportListItem["status"], string> = {
  ready: "",
  writing: "Escrevendo…",
  failed: "Não saiu. Abra para tentar de novo.",
}

export function ReportList({ reports }: { reports: ReportListItem[] }) {
  return (
    <ul className="divide-y divide-border border-y border-border">
      {reports.map((report) => (
        <li key={report.id}>
          <Link
            href={`/relatorios/${report.id}`}
            className="flex items-baseline justify-between gap-6 py-3.5 outline-none transition-colors hover:bg-muted/30 focus-visible:ring-3 focus-visible:ring-ring/50"
          >
            <span className="min-w-0">
              <span className="block text-balance text-sm font-medium">
                {report.title || STATUS[report.status]}
              </span>
              <span className="mt-0.5 block truncate text-xs text-muted-foreground">
                {report.source}
              </span>
            </span>
            <span className="shrink-0 font-mono text-[11px] text-muted-foreground">
              {report.is_public ? "link ativo · " : ""}
              {formatDay(report.created_at)}
            </span>
          </Link>
        </li>
      ))}
    </ul>
  )
}
