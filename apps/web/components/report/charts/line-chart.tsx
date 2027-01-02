import type { FindingChart } from "@/lib/contracts"

import { AxisText, KeyValue, MarkLine, type Drawing } from "./chart-frame"
import {
  dayNumber,
  formatDate,
  formatShort,
  formatTickDate,
  formatValue,
  inline,
  isMonthly,
} from "./format"
import { linear, textWidth, ticks } from "./scale"

export function drawLine(
  chart: FindingChart,
  width: number,
  short = false
): Drawing {
  const points = chart.data
    .map((point) => ({
      date: String(point.x),
      day: dayNumber(String(point.x)),
      value: Number(point.y),
      highlight: Boolean(point.highlight),
    }))
    .sort((a, b) => a.day - b.day)
  const monthly = isMonthly(points.map((point) => point.date))
  const values = points.map((point) => point.value)
  const height = short
    ? 180
    : Math.round(Math.min(300, Math.max(230, width * 0.44)))
  const bottom = height - 28
  const marks = chart.marks.filter((mark) => mark.axis === "x")
  const top = marks.length ? 34 : 20
  // From zero: a fall from 59 to 10 must look like one, and 59 to 57 must not.
  const yTicks = ticks(
    Math.min(0, ...values),
    Math.max(...values),
    short ? 2 : 4,
    values.every(Number.isInteger)
  )
  const left =
    Math.max(
      ...yTicks.map((tick) => textWidth(formatShort(tick, chart.y.format)))
    ) + 12
  const x = linear([points[0].day, points.at(-1)!.day], [left + 6, width - 10])
  const y = linear([yTicks[0], yTicks.at(-1)!], [bottom, top])
  const every = Math.ceil(points.length / Math.floor((width - left) / 64))

  // The numbers worth reading without a pointer: both sides of the change, and the ends.
  const change = short ? -1 : points.findIndex((point) => point.highlight)
  const last = points.length - 1
  const named: { index: number; anchor: "start" | "middle" | "end" }[] = [
    change > 0
      ? { index: change - 1, anchor: "end" }
      : { index: 0, anchor: "start" },
    { index: last, anchor: "end" },
  ]
  if (change > 0 && x(points[last].day) - x(points[change].day) > 90) {
    named.push({ index: change, anchor: "start" })
  }
  // For context, nothing changed at a date: a highlight is a value worth naming, as the highest.
  if (short) {
    points.slice(1, last).forEach((point, i) => {
      const clear = [points[0], points[last]].every(
        (end) => Math.abs(x(end.day) - x(point.day)) > 140
      )
      if (point.highlight && clear) named.push({ index: i + 1, anchor: "middle" })
    })
  }
  /**
   * Where a number goes. In a low chart the line would cross one above a valley, so that one goes
   * below, and a rule is never behind it: on paper the number has no halo.
   */
  const labelY = (index: number) => {
    const at = y(values[index])
    if (!short) return at - 10
    const beside = [values[index - 1], values[index + 1]].filter((value) => value !== undefined)
    const usual = beside.reduce((sum, value) => sum + value, 0) / beside.length
    const below = usual > values[index] && bottom - at > 44
    const text = at + (below ? 20 : -10)
    const rule = yTicks.map(y).find((line) => line > text - 14 && line < text + 4)
    return rule === undefined ? text : below ? rule + 16 : rule - 6
  }
  const path = (from: number, to: number) =>
    points
      .slice(from, to)
      .map((point, i) => `${i ? "L" : "M"}${x(point.day)},${y(point.value)}`)
      .join("")

  return {
    height,
    snap: "x",
    caption: `${chart.y.label}, por ${inline(chart.x.label)}`,
    targets: points.map((point) => ({
      x: x(point.day),
      y: y(point.value),
      highlight: point.highlight,
      title: formatDate(point.date, monthly),
      rows: [
        {
          label: inline(chart.y.label),
          value: formatValue(point.value, chart.y.format),
        },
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
        {points.map(
          (point, index) =>
            index % every === 0 && (
              <AxisText
                key={point.date}
                x={x(point.day)}
                y={bottom + 20}
                anchor={
                  index === 0
                    ? "start"
                    : x(point.day) > width - 24
                      ? "end"
                      : "middle"
                }
              >
                {formatTickDate(point.date, monthly)}
              </AxisText>
            )
        )}
        {marks.map((mark) => (
          <MarkLine
            key={mark.label}
            x={x(dayNumber(String(mark.at)))}
            top={top}
            bottom={bottom}
            label={mark.label}
            width={width}
          />
        ))}
        <g fill="none" strokeWidth={2} strokeLinejoin="round">
          {change > 0 && <path d={path(0, change + 1)} stroke="var(--quiet)" />}
          <path
            d={path(Math.max(change, 0), points.length)}
            stroke={short ? "var(--ink)" : "var(--accent-mark)"}
          />
        </g>
        {active !== null && points[active] && (
          <line
            x1={x(points[active].day)}
            x2={x(points[active].day)}
            y1={top}
            y2={bottom}
            stroke="var(--soft)"
          />
        )}
        {points.map(
          (point, index) =>
            (index === active ||
              named.some((name) => name.index === index)) && (
              <circle
                key={point.date}
                cx={x(point.day)}
                cy={y(point.value)}
                r={index === active ? 5 : 4}
                fill={
                  point.highlight || change <= 0
                    ? "var(--accent-mark)"
                    : "var(--quiet)"
                }
                stroke="var(--surface)"
                strokeWidth={2}
              />
            )
        )}
        {named.map(({ index, anchor }) => (
          <KeyValue
            key={index}
            x={
              x(points[index].day) +
              (index === last
                ? 4
                : index === 0 || anchor === "middle"
                  ? 0
                  : anchor === "end"
                    ? -8
                    : 8)
            }
            y={labelY(index)}
            anchor={anchor}
          >
            {formatShort(points[index].value, chart.y.format)}
          </KeyValue>
        ))}
      </>
    ),
  }
}
