import type { Metadata } from "next"

import { FindingChart } from "@/components/report/charts/finding-chart"
import type { Finding, FindingKind } from "@/lib/contracts"

// A copy of contracts/examples/findings.json: the Docker image only receives apps/web.
// apps/api/tests/test_findings.py fails if the two differ.
import examples from "./findings.json"

export const metadata: Metadata = {
  title: "Gráficos do relatório",
  robots: { index: false },
}

const TITLES: Record<FindingKind, { title: string; kind: string }> = {
  threshold: {
    kind: "Ponto de virada",
    title: "Depois de dez dias de espera, a nota cai",
  },
  relation: {
    kind: "Relação entre duas medidas",
    title: "Quanto maior o desconto, mais unidades por item",
  },
  category_cross: {
    kind: "Cruzamento de categorias",
    title: "O Nordeste compra para a área externa",
  },
  change_over_time: {
    kind: "Mudança no tempo",
    title: "A loja física perdeu quase todos os pedidos em abril",
  },
  concentration: {
    kind: "Concentração em poucos itens",
    title: "Oito produtos trazem mais da metade da receita",
  },
  before_after: {
    kind: "Antes e depois",
    title: "Só no Sul a entrega ficou mais rápida",
  },
  requested: {
    kind: "Gráfico pedido no chat",
    title: "O site traz a maior parte da receita",
  },
  group_difference: {
    kind: "Diferença entre grupos",
    title: "O Norte espera mais do que o dobro do Sudeste",
  },
}

export default function ChartSamplesPage() {
  return (
    <main className="mx-auto w-full max-w-3xl px-5 py-12 print:max-w-none print:bg-white print:p-0 print:text-black">
      <h1 className="text-2xl font-semibold text-balance">
        Os gráficos do relatório
      </h1>
      <p className="mt-2 max-w-prose text-muted-foreground print:text-black">
        Cada tipo de achado tem o seu desenho. Os números são da Vaga-lume, uma
        loja fictícia.
      </p>
      {(examples as Finding[]).map((finding) => (
        <section
          key={finding.id}
          className="mt-14 break-inside-avoid print:mt-8"
        >
          <p className="text-xs text-muted-foreground print:text-black">
            {TITLES[finding.kind].kind}
          </p>
          <h2 className="mt-1 mb-5 text-lg font-semibold text-balance">
            {TITLES[finding.kind].title}
          </h2>
          <FindingChart chart={finding.chart} />
        </section>
      ))}
    </main>
  )
}
