import type { FindingChart } from "@/lib/contracts"

import { AxisText, type Drawing } from "./chart-frame"
import { formatShort, formatValue, inline } from "./format"
import { shorten, textWidth } from "./scale"

const GAP = 2

export function drawHeatmap(chart: FindingChart, width: number): Drawing {
  const cols = [...new Set(chart.data.map((cell) => String(cell.x)))]
  const rows = [...new Set(chart.data.map((cell) => String(cell.y)))]
  const cells = chart.data
    .map((cell) => ({
      ...cell,
      value: cell.value ?? 0,
      col: cols.indexOf(String(cell.x)),
      row: rows.indexOf(String(cell.y)),
    }))
    .sort((a, b) => a.row - b.row || a.col - b.col)
  const format = chart.cell?.format ?? "percent"
  const most = Math.max(...cells.map((cell) => Math.abs(cell.value))) || 1

  const left =
    Math.min(Math.max(...rows.map((row) => textWidth(row))), width * 0.34) + 10
  const cellWidth = (width - left) / cols.length
  const longest = Math.max(...cols.map((col) => textWidth(col)))
  const slanted = longest > cellWidth - 6
  const top = slanted ? Math.min(longest, 120) * 0.72 + 16 : 24
  const cellHeight = rows.length > 8 ? 30 : 38
  const roomy = cellWidth >= 40

  return {
    height: Math.round(top + rows.length * cellHeight),
    snap: "point",
    columns: cols.length,
    caption: chart.cell
      ? `${chart.cell.label}, por ${inline(chart.y.label)} e ${inline(chart.x.label)}`
      : `Percentual em cada ${inline(chart.y.label)}, por ${inline(chart.x.label)}`,
    legend: roomy ? undefined : (
      <span className="flex items-center gap-2">
        menos
        <span className="h-2 w-16 bg-linear-to-r from-[color-mix(in_oklab,var(--ink)_3%,var(--surface))] to-[color-mix(in_oklab,var(--ink)_40%,var(--surface))]" />
        mais
      </span>
    ),
    targets: cells.map((cell) => ({
      x: left + (cell.col + 0.5) * cellWidth,
      y: top + (cell.row + 0.5) * cellHeight,
      highlight: cell.highlight,
      title: `${cell.y}, ${cell.x}`,
      rows: [
        {
          label: chart.cell ? inline(chart.cell.label) : `em ${cell.y}`,
          value: formatValue(cell.value, format),
        },
      ],
    })),
    marks: (active) => (
      <>
        {cols.map((col, index) => {
          const x = left + (index + 0.5) * cellWidth
          return slanted ? (
            <text
              key={col}
              // Leaning left, over the empty corner: to the right it would leave the page.
              transform={`translate(${x + 3} ${top - 6}) rotate(45)`}
              textAnchor="end"
              className="fill-(--soft) text-xs"
            >
              {shorten(col, 120)}
            </text>
          ) : (
            <AxisText key={col} x={x} y={top - 9}>
              {col}
            </AxisText>
          )
        })}
        {rows.map((row, index) => (
          <AxisText
            key={row}
            x={left - 10}
            y={top + (index + 0.5) * cellHeight + 4}
            anchor="end"
          >
            {shorten(row, left - 8)}
          </AxisText>
        ))}
        {cells.map((cell, index) => (
          <g key={index}>
            <rect
              x={left + cell.col * cellWidth + GAP / 2}
              y={top + cell.row * cellHeight + GAP / 2}
              width={cellWidth - GAP}
              height={cellHeight - GAP}
              fill={
                // Dark enough for the number on it to reach a contrast of 4.5.
                cell.highlight
                  ? "color-mix(in oklab, var(--accent-mark) 80%, var(--ink))"
                  : `color-mix(in oklab, var(--ink) ${(3 + (37 * Math.abs(cell.value)) / most).toFixed(1)}%, var(--surface))`
              }
              stroke={index === active ? "var(--ink)" : "none"}
              strokeWidth={2}
            />
            {roomy && (
              <text
                x={left + (cell.col + 0.5) * cellWidth}
                y={top + (cell.row + 0.5) * cellHeight + 4}
                textAnchor="middle"
                className={
                  cell.highlight
                    ? "fill-(--surface) text-sm font-semibold"
                    : "fill-(--ink) text-xs tabular-nums"
                }
              >
                {formatShort(
                  cellWidth < 52 ? Math.round(cell.value) : cell.value,
                  format
                )}
              </text>
            )}
          </g>
        ))}
      </>
    ),
  }
}
