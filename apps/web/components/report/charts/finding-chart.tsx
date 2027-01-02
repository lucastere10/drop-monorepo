"use client"

import { useCallback, useMemo } from "react"

import type {
  ChartType,
  FindingChart as FindingChartData,
} from "@/lib/contracts"

import { drawBars } from "./bar-chart"
import { ChartFrame, type ChartTable, type Drawing } from "./chart-frame"
import { drawDumbbell } from "./dumbbell-chart"
import { formatDate, formatValue, inline, isMonthly } from "./format"
import { drawHeatmap } from "./heatmap-chart"
import { between, drawInterval } from "./interval-chart"
import { drawLine } from "./line-chart"
import { drawPareto } from "./pareto-chart"
import { drawPoints } from "./point-chart"

const DRAW: Record<
  ChartType,
  (chart: FindingChartData, width: number, short?: boolean) => Drawing
> = {
  strip: drawPoints,
  scatter: drawPoints,
  heatmap: drawHeatmap,
  line: drawLine,
  pareto: drawPareto,
  dumbbell: drawDumbbell,
  interval: drawInterval,
  bar: drawBars,
}

const NAMES: Record<ChartType, string> = {
  strip: "Pontos com linha de corte",
  scatter: "Dispersão",
  heatmap: "Mapa de calor",
  line: "Linha no tempo",
  pareto: "Barras em ordem, com o acumulado",
  dumbbell: "Antes e depois",
  interval: "Média e faixa de cada grupo",
  bar: "Barras",
}

/** The drawing of one finding. The title and the text belong to whoever shows it. */
export function FindingChart({
  chart,
  short = false,
  className,
}: {
  chart: FindingChartData
  /** A lower line, for context and not for the finding itself. */
  short?: boolean
  className?: string
}) {
  const draw = useCallback(
    (width: number) => DRAW[chart.type](chart, width, short),
    [chart, short]
  )
  const table = useMemo(() => tableOf(chart), [chart])
  const marks = chart.marks.map((mark) => mark.label).join(", ")
  const name = `${NAMES[chart.type]}: ${chart.y.label}, por ${inline(chart.x.label)}${marks && `. Marca: ${marks}`}`
  return (
    <ChartFrame draw={draw} table={table} name={name} className={className} />
  )
}

function tableOf(chart: FindingChartData): ChartTable {
  const { type, x, y, data } = chart
  const monthly = type === "line" && isMonthly(data.map((d) => String(d.x)))
  const first = (value: number | string) =>
    x.format === "date"
      ? formatDate(String(value), monthly)
      : formatValue(value, x.format)
  const extra: Partial<Record<ChartType, [string, typeof y.format]>> = {
    strip: ["Registros", "integer"],
    scatter: ["Registros", "integer"],
    heatmap: chart.cell
      ? [chart.cell.label, chart.cell.format]
      : ["Percentual", "percent"],
    pareto: ["Acumulado", "percent"],
    dumbbell: ["Depois", y.format],
    interval: ["Registros", "integer"],
  }
  const third = extra[type]
  const second: Partial<Record<ChartType, string>> = {
    dumbbell: "Antes",
    interval: `${y.label}, em média`,
  }
  return {
    head: [
      x.label,
      second[type] ?? y.label,
      ...(third ? [third[0]] : []),
      ...(type === "interval" ? ["Metade dos registros"] : []),
    ],
    rows: data.map((d) => [
      first(d.x),
      formatValue(d.y, y.format),
      ...(third
        ? [d.value === undefined ? "" : formatValue(d.value, third[1])]
        : []),
      ...(type === "interval"
        ? [between(d.low ?? Number(d.y), d.high ?? Number(d.y), chart)]
        : []),
    ]),
  }
}
