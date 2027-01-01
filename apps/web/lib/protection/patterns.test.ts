import { readFileSync } from "node:fs"

import { expect, test } from "vitest"

import { findDocumentOrEmail, findPersonalData, phoneKey } from "./patterns"

const cases = JSON.parse(
  readFileSync("../api/tests/personal_data_cases.json", "utf8")
) as { found: [string, string][]; clean: string[] }

test.each(cases.found)("finds a %s in %j", (kind, text) => {
  expect(findDocumentOrEmail(text)?.kind).toBe(kind)
})

test.each(cases.clean)("%j is not personal", (text) => {
  expect(findDocumentOrEmail(text)).toBeNull()
  expect(findPersonalData(text)).toBeNull()
})

test.each([
  "(11) 98765-4321",
  "(11)987654321",
  "11 98765-4321",
  "011 98765-4321",
  "+55 11 98765-4321",
  "+5511987654321",
  "55 (11) 98765 4321",
])("%j is always the same phone", (text) => {
  const found = findPersonalData(text)
  expect(found).toEqual({ kind: "phone", key: "11987654321" })
})

test.each(["(21) 3456-7890", "21 3456-7890", "+1 415 555 2671"])(
  "%j is a phone",
  (text) => expect(findPersonalData(text)?.kind).toBe("phone")
)

test.each([
  "11987654321",
  "(10) 98765-4321",
  "2024-2025",
  "1735689600",
  "1.234,56",
  "12 unidades de 3000",
  "05/04/2026 10:30",
  "+12",
])("%j alone is not a phone", (text) =>
  expect(findPersonalData(text)).toBeNull()
)

test("the key of a phone ignores the country and the long distance zero", () => {
  expect(phoneKey("+55 (011) 3456-7890")).toBe("1134567890")
})
