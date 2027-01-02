import { describe, expect, it } from "vitest"

import type { Health, QualityIssue, Report } from "@/lib/contracts"

import {
  barWidth,
  firstLook,
  fullBar,
  issueGroups,
  periodText,
  reportParts,
  sharePercent,
} from "./report-health"

const issue = (count: number, total: number, more: Partial<QualityIssue> = {}): QualityIssue => ({
  code: "missing_match",
  columns: ["pedidos.id"],
  count,
  total,
  message: `${count} de ${total}`,
  ...more,
})
const health = (more: Partial<Health> = {}): Health => ({
  grade: "A",
  reason: "Nada de errado.",
  passed: [],
  not_checked: [],
  hidden: 0,
  ...more,
})
const report = (more: Partial<Report> = {}): Report => ({
  version: 1,
  headline: "Manchete",
  summary: "Resumo.",
  blocks: [],
  quality: [],
  next_steps: [],
  findings: [],
  ...more,
})

describe("problems", () => {
  it("come by what they can do to the report, and an empty group does not appear", () => {
    const quality = [
      issue(320, 4000, { effect: "gap" }),
      issue(37, 4000, { effect: "total" }),
      issue(9, 1209),
    ]
    expect(issueGroups(quality).map((g) => [g.title, g.issues.map((i) => i.count)])).toEqual([
      ["Pode mudar um total", [37, 9]],
      ["Falta informação", [320]],
    ])
    expect(issueGroups([])).toEqual([])
  })

  it("never round to none or to all", () => {
    expect(sharePercent(issue(1, 50_000))).toBe("< 0,1%")
    expect(sharePercent(issue(37, 4000))).toBe("0,9%")
    expect(sharePercent(issue(49_999, 50_000))).toBe("> 99,9%")
    expect(sharePercent(issue(10, 10))).toBe("100%")
  })

  it("share one scale, and the smallest one still shows", () => {
    const quality = [issue(320, 4000), issue(12, 3975)]
    expect(fullBar(quality)).toBe(10)
    expect(barWidth(quality[0], 10)).toBe("80%")
    expect(barWidth(issue(1, 50_000), 10)).toBe("1.5%")
    expect(fullBar([issue(6, 10)])).toBe(100)
  })
})

describe("the first look", () => {
  it("shows three of each, the ones that change a total first", () => {
    const quality = [1, 2, 3, 4].map((n) => issue(n, 100, { effect: n === 4 ? "total" : "gap" }))
    const passed = [1, 2, 3, 4].map((n) => ({ code: "duplicate" as const, message: `ok ${n}` }))
    const { trust, look } = firstLook(report({ quality, health: health({ passed }) }))
    expect(trust).toEqual(["ok 1", "ok 2", "ok 3"])
    expect(look.map((item) => item.count)).toEqual([4, 1, 2])
  })

  it("keeps a place for what could not be checked", () => {
    const quality = [1, 2, 3].map((n) => issue(n, 100))
    const not_checked = [{ code: "value_mismatch" as const, message: "Sem par." }]
    const { look } = firstLook(report({ quality, health: health({ not_checked }) }))
    expect(look).toHaveLength(3)
    expect(look[2]).toEqual({ message: "Não deu para conferir", count: 1 })
  })
})

describe("the period", () => {
  it.each([
    ["2025-07-01", "2026-12-31", "18 meses", "jul 2025 a dez 2026"],
    ["2026-03-01", "2026-03-31", "1 mês", "mar 2026"],
    ["2024-01-01", "2025-12-31", "2 anos", "jan 2024 a dez 2025"],
    ["2026-03-05", "2026-03-18", "14 dias", "5 mar 2026 a 18 mar 2026"],
    ["2026-03-05", "2026-03-05", "1 dia", "5 mar 2026"],
  ])("%s to %s", (from, to, size, span) => {
    expect(periodText({ from, to })).toEqual({ size, span })
  })
})

it("the index only has the parts that exist", () => {
  const ids = (value: Report) => reportParts(value).map((part) => part.id)
  const block = { id: "b1", finding_id: "f", title: "t", text: "t" }
  expect(ids(report())).toEqual(["resumo"])
  expect(ids(report({ blocks: [block], quality: [issue(1, 2)], next_steps: ["Ver."] }))).toEqual([
    "resumo",
    "achados",
    "ressalvas",
    "passos",
  ])
  expect(ids(report({ quality: [issue(1, 2)], health: health() }))).toEqual(["resumo", "saude"])
})
