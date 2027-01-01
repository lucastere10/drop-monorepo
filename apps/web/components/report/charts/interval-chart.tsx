import type { FindingChart } from "@/lib/contracts"

import { AxisText, MarkLine, type Drawing } from "./chart-frame"
import { formatShort, formatValue, inline } from "./format"
import { linear, shorten, textWidth, ticks } from "./scale"

/**
 * The mean of each group over the middle half of its rows. Bars would show the same means and
 * hide the overlap, which is what says whether the groups are really apart.
 */
export function drawInterval(chart: FindingChart, width: number): Drawing {
  const groups = chart.data.map((group) => ({
    name: String(group.x),
    mean: Number(group.y),
    low: group.low ?? Number(group.y),
    high: group.high ?? Number(group.y),
    rows: group.value,
    highlight: Boolean(group.highlight),
  }))
  const lines = chart.marks.filter((mark) => mark.axis === "y")
  const values = [
    ...groups.flatMap((group) => [group.mean, group.low, group.high]),
    ...lines.map((line) => Number(line.at)),
  ]
  const means = groups.map((group) => formatShort(group.mean, chart.y.format))

  const left =
    Math.min(
      Math.max(...groups.map((group) => textWidth(group.name))),
      width * 0.34
    ) + 12
  // The means also stand in a column: on paper there is no pointer to ask for them.
  const right =
    width - Math.max(textWidth("Média"), ...means.map((m) => textWidth(m, 14)))
  const row = 36
  const top = 30
  const bottom = top + groups.length * row
  const steps = ticks(
    Math.min(...values),
    Math.max(...values),
    width < 480 ? 4 : 6
  )
  const x = linear([steps[0], steps.at(-1)!], [left + 8, right - 20])
  const y = (index: number) => top + (index + 0.5) * row

  return {
    height: bottom + 42,
    snap: "y",
    caption: `${chart.y.label}, por ${inline(chart.x.label)}`,
    legend: (
      <span className="flex items-center gap-3">
        <span className="flex items-center gap-1.5">
          <svg aria-hidden className="size-2.5" viewBox="0 0 10 10">
            <circle cx={5} cy={5} r={5} fill="var(--soft)" />
          </svg>
          média
        </span>
        <span className="flex items-center gap-1.5">
          <svg aria-hidden className="h-2 w-5" viewBox="0 0 20 8">
            <rect
              width={20}
              height={8}
              rx={4}
              fill="var(--soft)"
              opacity={0.3}
            />
          </svg>
          metade dos registros
        </span>
      </span>
    ),
    targets: groups.map((group, index) => ({
      x: x(group.mean),
      y: y(index),
      highlight: group.highlight,
      title: group.name,
      rows: [
        { label: "em média", value: formatValue(group.mean, chart.y.format) },
        {
          label: "para metade dos registros",
          value: between(group.low, group.high, chart),
        },
        ...(group.rows === undefined
          ? []
          : [
              { label: "registros", value: formatValue(group.rows, "integer") },
            ]),
      ],
    })),
    marks: (active) => (
      <>
        {steps.map((step) => (
          <g key={step}>
            <line
              x1={x(step)}
              x2={x(step)}
              y1={top}
              y2={bottom}
              stroke="var(--rule)"
            />
            <AxisText x={x(step)} y={bottom + 18}>
              {formatShort(step, chart.y.format)}
            </AxisText>
          </g>
        ))}
        <AxisText x={right - 20} y={bottom + 38} anchor="end">
          {chart.y.label}
        </AxisText>
        <AxisText x={width} y={top - 12} anchor="end">
          Média
        </AxisText>
        {groups.map((group, index) => {
          const color = group.highlight ? "var(--accent-mark)" : "var(--quiet)"
          const thick = index === active ? 12 : 10
          return (
            <g key={index}>
              <text
                x={left - 12}
                y={y(index) + 4}
                textAnchor="end"
                className={
                  group.highlight
                    ? "fill-(--ink) text-xs font-semibold"
                    : "fill-(--soft) text-xs"
                }
              >
                {shorten(group.name, left - 10)}
              </text>
              <rect
                x={x(group.low)}
                y={y(index) - thick / 2}
                width={Math.max(thick, x(group.high) - x(group.low))}
                height={thick}
                rx={thick / 2}
                fill={`color-mix(in oklab, ${color} 40%, var(--surface))`}
              />
            </g>
          )
        })}
        {lines.map((line) => (
          <MarkLine
            key={line.label}
            x={x(Number(line.at))}
            top={top}
            bottom={bottom}
            label={line.label}
            width={right - 12}
          />
        ))}
        {groups.map((group, index) => (
          <g key={index}>
            <circle
              cx={x(group.mean)}
              cy={y(index)}
              r={index === active ? 7 : 6}
              fill={group.highlight ? "var(--accent-mark)" : "var(--quiet)"}
              stroke="var(--surface)"
              strokeWidth={2}
            />
            <text
              x={width}
              y={y(index) + 5}
              textAnchor="end"
              className={
                group.highlight
                  ? "fill-(--ink) text-sm font-semibold tabular-nums"
                  : "fill-(--soft) text-xs tabular-nums"
              }
            >
              {means[index]}
            </text>
          </g>
        ))}
      </>
    ),
  }
}

export const between = (low: number, high: number, { y }: FindingChart) =>
  `de ${formatValue(low, y.format)} a ${formatValue(high, y.format)}`
