import type { FindingChart } from "@/lib/contracts"

import { AxisText, KeyValue, type Drawing } from "./chart-frame"
import { formatShort, formatValue, inline } from "./format"
import { linear, shorten, textWidth } from "./scale"

const NAMED = 10

/**
 * Ranked bars, and beside them the running share on its own 0 to 100% scale. Drawing both on the
 * same plot would need two axes, and where the line crosses the bars would mean nothing.
 */
export function drawPareto(chart: FindingChart, width: number): Drawing {
  const items = chart.data.map((item) => ({
    name: String(item.x),
    amount: Number(item.y),
    share: item.value ?? 0,
    highlight: Boolean(item.highlight),
  }))
  const few = items.filter((item) => item.highlight).length
  const named = Math.min(few || items.length, NAMED)
  const tail = items.length - named

  // On a phone the name goes above its bar: cut short, several names would read the same.
  const stacked = width < 480
  const nameWidth = stacked
    ? 0
    : Math.min(
        Math.max(...items.slice(0, named).map((item) => textWidth(item.name))) +
          10,
        width * 0.36
      )
  const shareWidth = Math.min(160, width * 0.24)
  const shareLeft = width - shareWidth
  const valueWidth =
    Math.max(
      ...items
        .slice(0, named)
        .map((item) => textWidth(formatShort(item.amount, chart.y.format)))
    ) + 8
  const top = 26
  const tall = stacked ? 38 : 24
  const thin = tail > 0 ? Math.max(3, Math.min(8, 130 / tail)) : 0
  const place = (index: number) =>
    index < named
      ? top + (index + (stacked ? 0.74 : 0.5)) * tall
      : top + named * tall + (stacked ? 24 : 8) + (index - named + 0.5) * thin
  const bottom = place(items.length - 1) + (tail ? thin : tall) / 2
  const bar = linear(
    [0, Math.max(...items.map((item) => item.amount))],
    [0, shareLeft - 24 - nameWidth - (stacked ? 0 : valueWidth)]
  )
  const barsEnd = shareLeft - 24
  const share = linear([0, 100], [shareLeft, width - 4])
  const last = few ? few - 1 : items.length - 1
  const path = (from: number, to: number) =>
    items
      .slice(from, to)
      .map(
        (item, i) => `${i ? "L" : "M"}${share(item.share)},${place(from + i)}`
      )
      .join("")
  const shareLabel = formatValue(items[last].share, "percent")
  const inside =
    share(items[last].share) + 10 + textWidth(shareLabel, 14) > width

  return {
    height: Math.round(bottom + 24),
    snap: "y",
    caption: `${chart.y.label} por ${inline(chart.x.label)}, do maior para o menor`,
    targets: items.map((item, index) => ({
      x: nameWidth + bar(item.amount) / 2,
      y: place(index),
      highlight: item.highlight,
      title: item.name,
      rows: [
        {
          label: inline(chart.y.label),
          value: formatValue(item.amount, chart.y.format),
        },
        {
          label: "acumulado até aqui",
          value: formatValue(item.share, "percent"),
        },
      ],
    })),
    marks: (active) => (
      <>
        <AxisText x={nameWidth} y={12} anchor="start">
          {chart.y.label}
        </AxisText>
        <AxisText x={width - 4} y={12} anchor="end">
          Acumulado
        </AxisText>
        {(stacked ? [0, 100] : [0, 50, 100]).map((tick) => (
          <g key={tick}>
            <line
              x1={share(tick)}
              x2={share(tick)}
              y1={top - 4}
              y2={bottom}
              stroke="var(--rule)"
            />
            <AxisText
              x={share(tick)}
              y={bottom + 16}
              anchor={tick === 100 ? "end" : tick === 0 ? "start" : "middle"}
            >
              {`${tick}%`}
            </AxisText>
          </g>
        ))}
        {items.map((item, index) => {
          const thick =
            index < named
              ? stacked
                ? 10
                : 14
              : Math.max(2, thin - (thin > 4 ? 2 : 1))
          return (
            <g key={index}>
              {index < named && (
                <>
                  <text
                    x={stacked ? 0 : nameWidth - 10}
                    y={place(index) + (stacked ? -12 : 4)}
                    textAnchor={stacked ? "start" : "end"}
                    className="fill-(--ink) text-xs"
                  >
                    {shorten(
                      item.name,
                      stacked ? barsEnd - valueWidth : nameWidth - 8
                    )}
                  </text>
                  <text
                    x={stacked ? barsEnd : nameWidth + bar(item.amount) + 6}
                    y={place(index) + (stacked ? -12 : 4)}
                    textAnchor={stacked ? "end" : "start"}
                    className="fill-(--soft) text-xs tabular-nums"
                  >
                    {formatShort(item.amount, chart.y.format)}
                  </text>
                </>
              )}
              <rect
                x={nameWidth}
                y={place(index) - thick / 2}
                width={Math.max(1, bar(item.amount))}
                height={thick}
                fill={
                  item.highlight || !few ? "var(--accent-mark)" : "var(--quiet)"
                }
                stroke={index === active ? "var(--ink)" : "none"}
                strokeWidth={1.5}
              />
            </g>
          )
        })}
        {tail > 0 && (
          <AxisText
            x={stacked ? 0 : nameWidth - 10}
            y={
              stacked
                ? place(named) - 8
                : (place(named) + place(items.length - 1)) / 2 + 4
            }
            anchor={stacked ? "start" : "end"}
          >
            demais
          </AxisText>
        )}
        <g fill="none" strokeWidth={2} strokeLinejoin="round">
          <path d={path(last, items.length)} stroke="var(--quiet)" />
          <path d={path(0, last + 1)} stroke="var(--accent-mark)" />
        </g>
        {active !== null && items[active] && active !== last && (
          <circle
            cx={share(items[active].share)}
            cy={place(active)}
            r={4}
            fill="var(--ink)"
            stroke="var(--surface)"
            strokeWidth={2}
          />
        )}
        <circle
          cx={share(items[last].share)}
          cy={place(last)}
          r={4.5}
          fill="var(--accent-mark)"
          stroke="var(--surface)"
          strokeWidth={2}
        />
        <KeyValue
          x={share(items[last].share) + (inside ? -10 : 10)}
          y={place(last) + (!inside ? 0 : last === items.length - 1 ? -12 : 18)}
          anchor={inside ? "end" : "start"}
        >
          {shareLabel}
        </KeyValue>
      </>
    ),
  }
}
