"use client"

import { useCallback, useMemo } from "react"

import type {
  ChartType,
  FindingChart as FindingChartData,
} from "@/lib/contracts"

import { ChartFrame, type ChartTable, type Drawing } from "./chart-frame"
import { drawDumbbell } from "./dumbbell-chart"
import { formatDate, formatValue, inline, isMonthly } from "./format"
import { drawHeatmap } from "./heatmap-chart"
import { drawLine } from "./line-chart"
import { drawPareto } from "./pareto-chart"
import { drawPoints } from "./point-chart"

const DRAW: Record<
  ChartType,
  (chart: FindingChartData, width: number) => Drawing
> = {
  strip: drawPoints,
  scatter: drawPoints,
  heatmap: drawHeatmap,
  line: drawLine,
  pareto: drawPareto,
  dumbbell: drawDumbbell,
}

const NAMES: Record<ChartType, string> = {
  strip: "Pontos com linha de corte",
  scatter: "Dispersão",
  heatmap: "Mapa de calor",
  line: "Linha no tempo",
  pareto: "Barras em ordem, com o acumulado",
  dumbbell: "Antes e depois",
}

/** The drawing of one finding. The title and the text belong to whoever shows it. */
export function FindingChart({
  chart,
  className,
}: {
  chart: FindingChartData
  className?: string
}) {
  const draw = useCallback(
    (width: number) => DRAW[chart.type](chart, width),
    [chart]
  )
  const table = useMemo(() => tableOf(chart), [chart])
  const marks = chart.marks.map((mark) => mark.label).join(", ")
  const name = `${NAMES[chart.type]}: ${chart.y.label}, por ${inline(chart.x.label)}${marks && `. Marca: ${marks}`}`
  return (
    <ChartFrame draw={draw} table={table} name={name} className={className} />
  )
}

function tableOf({ type, x, y, data }: FindingChartData): ChartTable {
  const monthly = type === "line" && isMonthly(data.map((d) => String(d.x)))
  const first = (value: number | string) =>
    x.format === "date"
      ? formatDate(String(value), monthly)
      : formatValue(value, x.format)
  const extra: Partial<Record<ChartType, [string, typeof y.format]>> = {
    strip: ["Registros", "integer"],
    scatter: ["Registros", "integer"],
    heatmap: ["Percentual", "percent"],
    pareto: ["Acumulado", "percent"],
    dumbbell: ["Depois", y.format],
  }
  const third = extra[type]
  return {
    head: [x.label, type === "dumbbell" ? "Antes" : y.label].concat(
      third ? third[0] : []
    ),
    rows: data.map((d) => [
      first(d.x),
      formatValue(d.y, y.format),
      ...(third
        ? [d.value === undefined ? "" : formatValue(d.value, third[1])]
        : []),
    ]),
  }
}
