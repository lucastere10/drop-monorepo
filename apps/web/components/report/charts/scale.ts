export type Scale = (value: number) => number

export function linear(
  [from, to]: [number, number],
  [start, end]: [number, number]
): Scale {
  const size = to - from || 1
  return (value) => start + ((value - from) / size) * (end - start)
}

/** Round steps (1, 2, 2.5 or 5 times a power of ten) that cover the values. */
export function ticks(
  low: number,
  high: number,
  count: number,
  whole = false
): number[] {
  const rough = (high - low || 1) / Math.max(count, 1)
  const power = 10 ** Math.floor(Math.log10(rough))
  let step = 10 * power
  for (const option of whole && power < 100 ? [1, 2, 5] : [1, 2, 2.5, 5]) {
    if (option * power >= rough) {
      step = option * power
      break
    }
  }
  if (whole) step = Math.max(1, step)
  const out = []
  for (let i = Math.floor(low / step); i <= Math.ceil(high / step); i++) {
    out.push(Number((i * step).toPrecision(12)))
  }
  return out
}

/** Plex Sans at 12px is close to 6.4px per character. Good enough to reserve space. */
export const textWidth = (text: string, size = 12) => text.length * size * 0.54

export function shorten(text: string, width: number, size = 12) {
  const fits = Math.floor(width / (size * 0.54))
  return text.length <= fits
    ? text
    : `${text.slice(0, Math.max(1, fits - 1)).trimEnd()}…`
}
