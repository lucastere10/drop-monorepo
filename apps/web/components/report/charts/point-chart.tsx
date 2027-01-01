import type { FindingChart } from "@/lib/contracts"

import { AxisText, MarkLine, type Drawing } from "./chart-frame"
import { formatShort, formatValue, inline } from "./format"
import { linear, textWidth, ticks } from "./scale"

/** Points with a cut (strip) and two measures together (scatter). */
export function drawPoints(chart: FindingChart, width: number): Drawing {
  const points = chart.data
    .map((point) => ({
      ...point,
      x: Number(point.x),
      y: Number(point.y),
      count: point.value ?? 1,
    }))
    .sort((a, b) => a.x - b.x || a.y - b.y)
  const cut = chart.marks.filter((mark) => mark.axis === "x")
  const xs = points.map((point) => point.x)
  const ys = points.map((point) => point.y)

  const height = Math.round(Math.min(340, Math.max(240, width * 0.52)))
  const bottom = height - 42
  const top = cut.length ? 30 : 12
  // The ends of the axis are round numbers, and a whole number gets no halves.
  const yWhole = ys.every(Number.isInteger)
  const xWhole = xs.every(Number.isInteger)
  const yTicks = ticks(Math.min(...ys), Math.max(...ys), 5, yWhole)
  const left =
    Math.max(
      ...yTicks.map((tick) => textWidth(formatShort(tick, chart.y.format)))
    ) + 14

  const most = Math.max(...points.map((point) => point.count))
  const room = Math.min(
    (width - left) / new Set(xs).size,
    (bottom - top) / new Set(ys).size
  )
  const largest = most === 1 ? 4.5 : Math.min(18, Math.max(5, room * 0.52))
  const radius = (count: number) =>
    most === 1 ? largest : Math.max(2, largest * Math.sqrt(count / most))

  const pad = largest + 2
  const x = linear(
    [Math.min(...xs), Math.max(...xs)],
    [left + pad, width - pad]
  )
  const y = linear(
    [Math.min(yTicks[0], ...ys), Math.max(yTicks.at(-1)!, ...ys)],
    [bottom - pad, top + pad]
  )
  const values = [...new Set(xs)]
  const xTicks = (
    values.length <= 6
      ? values
      : ticks(values[0], values.at(-1)!, width < 480 ? 4 : 8, xWhole)
  ).filter((tick) => x(tick) >= left && x(tick) <= width - 4)

  // When nothing stands out, the whole cloud is the finding.
  const contrast = points.some((point) => point.highlight)
  const varies = most > 1

  return {
    height,
    snap: "point",
    caption: `${chart.y.label}, por ${inline(chart.x.label)}`,
    legend: varies ? <span>Ponto maior, mais registros</span> : undefined,
    targets: points.map((point) => ({
      x: x(point.x),
      y: y(point.y),
      highlight: point.highlight,
      title: `${chart.x.label}: ${formatValue(point.x, chart.x.format)}`,
      rows: [
        {
          label: inline(chart.y.label),
          value: formatValue(point.y, chart.y.format),
        },
        ...(varies
          ? [{ label: "registros", value: formatValue(point.count, "integer") }]
          : []),
      ],
    })),
    marks: (active) => (
      <>
        {yTicks.map((tick) => (
          <g key={tick}>
            <line
              x1={left}
              x2={width}
              y1={y(tick)}
              y2={y(tick)}
              stroke="var(--rule)"
            />
            <AxisText x={left - 8} y={y(tick) + 4} anchor="end">
              {formatShort(tick, chart.y.format)}
            </AxisText>
          </g>
        ))}
        {xTicks.map((tick) => (
          <AxisText key={tick} x={x(tick)} y={bottom + 18}>
            {formatShort(tick, chart.x.format)}
          </AxisText>
        ))}
        <AxisText x={width} y={height - 4} anchor="end">
          {chart.x.label}
        </AxisText>
        {points.map((point, index) => (
          <circle
            key={index}
            cx={x(point.x)}
            cy={y(point.y)}
            r={radius(point.count)}
            fill={
              point.highlight || !contrast
                ? "var(--accent-mark)"
                : "var(--quiet)"
            }
            stroke={index === active ? "var(--ink)" : "var(--surface)"}
            strokeWidth={index === active ? 2 : 1}
          />
        ))}
        {cut.map((mark) => (
          <MarkLine
            key={mark.label}
            x={x(Number(mark.at))}
            top={top}
            bottom={bottom}
            label={mark.label}
            width={width}
          />
        ))}
      </>
    ),
  }
}
