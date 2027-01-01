import type { FindingChart } from "@/lib/contracts"

import { AxisText, KeyValue, type Drawing } from "./chart-frame"
import { formatShort, formatValue, inline } from "./format"
import { linear, shorten, textWidth, ticks } from "./scale"

/** Before and after for each group, joined. Hollow is before, filled is after. */
export function drawDumbbell(chart: FindingChart, width: number): Drawing {
  const groups = chart.data.map((group) => ({
    name: String(group.x),
    before: Number(group.y),
    after: group.value ?? Number(group.y),
    highlight: Boolean(group.highlight),
  }))
  const values = groups.flatMap((group) => [group.before, group.after])
  const left =
    Math.min(
      Math.max(...groups.map((group) => textWidth(group.name))),
      width * 0.34
    ) + 12
  const row = 40
  const top = 8
  const bottom = top + groups.length * row
  const marks = ticks(
    Math.min(...values),
    Math.max(...values),
    width < 480 ? 4 : 6
  )
  const x = linear([marks[0], marks.at(-1)!], [left + 8, width - 16])
  const y = (index: number) => top + (index + 0.5) * row

  return {
    height: bottom + 42,
    snap: "y",
    caption: `${chart.y.label}, por ${inline(chart.x.label)}`,
    legend: (
      <span className="flex items-center gap-3">
        <span className="flex items-center gap-1.5">
          <svg aria-hidden className="size-2.5" viewBox="0 0 10 10">
            <circle
              cx={5}
              cy={5}
              r={3.8}
              fill="var(--surface)"
              stroke="var(--soft)"
              strokeWidth={2}
            />
          </svg>
          antes
        </span>
        <span className="flex items-center gap-1.5">
          <svg aria-hidden className="size-2.5" viewBox="0 0 10 10">
            <circle cx={5} cy={5} r={5} fill="var(--soft)" />
          </svg>
          depois
        </span>
      </span>
    ),
    targets: groups.map((group, index) => ({
      x: (x(group.before) + x(group.after)) / 2,
      y: y(index),
      highlight: group.highlight,
      title: group.name,
      rows: [
        { label: "antes", value: formatValue(group.before, chart.y.format) },
        { label: "depois", value: formatValue(group.after, chart.y.format) },
      ],
    })),
    marks: (active) => (
      <>
        {marks.map((tick) => (
          <g key={tick}>
            <line
              x1={x(tick)}
              x2={x(tick)}
              y1={top}
              y2={bottom}
              stroke="var(--rule)"
            />
            <AxisText x={x(tick)} y={bottom + 18}>
              {formatShort(tick, chart.y.format)}
            </AxisText>
          </g>
        ))}
        <AxisText x={width} y={bottom + 38} anchor="end">
          {chart.y.label}
        </AxisText>
        {groups.map((group, index) => {
          const color = group.highlight ? "var(--accent-mark)" : "var(--quiet)"
          const falls = group.after < group.before
          const size = index === active ? 7 : 6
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
              <line
                x1={x(group.before)}
                x2={x(group.after)}
                y1={y(index)}
                y2={y(index)}
                stroke={color}
                strokeWidth={2}
              />
              <circle
                cx={x(group.before)}
                cy={y(index)}
                r={size - 1}
                fill="var(--surface)"
                stroke={color}
                strokeWidth={2}
              />
              <circle
                cx={x(group.after)}
                cy={y(index)}
                r={size}
                fill={color}
                stroke="var(--surface)"
                strokeWidth={1}
              />
              {group.highlight &&
                [
                  { value: group.before, onRight: falls },
                  { value: group.after, onRight: !falls },
                ].map(({ value, onRight }) => (
                  <KeyValue
                    key={String(onRight)}
                    x={x(value) + (onRight ? 12 : -12)}
                    y={y(index) + 5}
                    anchor={onRight ? "start" : "end"}
                  >
                    {formatShort(value, chart.y.format)}
                  </KeyValue>
                ))}
            </g>
          )
        })}
      </>
    ),
  }
}
