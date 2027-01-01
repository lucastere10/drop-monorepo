import type { FindingChart } from "@/lib/contracts"

import { AxisText, type Drawing } from "./chart-frame"
import { formatShort, formatValue, inline } from "./format"
import { linear, shorten, textWidth } from "./scale"

/** One amount for each name, in the order of the data. For charts asked for in the chat. */
export function drawBars(chart: FindingChart, width: number): Drawing {
  const items = chart.data.map((item) => ({
    name:
      typeof item.x === "number" || chart.x.format === "date"
        ? formatValue(item.x, chart.x.format)
        : item.x,
    amount: Number(item.y),
    highlight: Boolean(item.highlight),
  }))
  const values = items.map((item) => formatShort(item.amount, chart.y.format))
  // On a phone the name goes above its bar: cut short, several names would read the same.
  const stacked = width < 480
  const left = stacked
    ? 0
    : Math.min(
        Math.max(...items.map((item) => textWidth(item.name))) + 12,
        width * 0.36
      )
  const right = width - Math.max(...values.map((value) => textWidth(value))) - 10
  const row = stacked ? 40 : 26
  const low = Math.min(0, ...items.map((item) => item.amount))
  const high = Math.max(0, ...items.map((item) => item.amount))
  const x = linear([low, high], [left, right])
  const y = (index: number) => 4 + index * row + (stacked ? row * 0.72 : row / 2)

  return {
    height: 4 + items.length * row + 4,
    snap: "y",
    caption: `${chart.y.label} por ${inline(chart.x.label)}`,
    targets: items.map((item, index) => ({
      x: (x(0) + x(item.amount)) / 2,
      y: y(index),
      highlight: item.highlight,
      title: item.name,
      rows: [
        {
          label: inline(chart.y.label),
          value: formatValue(item.amount, chart.y.format),
        },
      ],
    })),
    marks: (active) => (
      <>
        {items.map((item, index) => {
          const thick = index === active ? 16 : 14
          const end = Math.max(x(0), x(item.amount))
          return (
            <g key={index}>
              <text
                x={stacked ? 0 : left - 12}
                y={stacked ? y(index) - 14 : y(index) + 4}
                textAnchor={stacked ? "start" : "end"}
                className="fill-(--ink) text-xs"
              >
                {shorten(item.name, stacked ? width : left - 10)}
              </text>
              <rect
                x={Math.min(x(0), x(item.amount))}
                y={y(index) - thick / 2}
                width={Math.max(1, Math.abs(x(item.amount) - x(0)))}
                height={thick}
                fill="var(--accent-mark)"
              />
              <AxisText x={end + 8} y={y(index) + 4} anchor="start">
                {values[index]}
              </AxisText>
            </g>
          )
        })}
        {low < 0 ? (
          <line
            x1={x(0)}
            x2={x(0)}
            y1={0}
            y2={8 + items.length * row}
            stroke="var(--soft)"
          />
        ) : null}
      </>
    ),
  }
}
