import { expect, test } from "vitest"

import { disarm, writeCsv } from "./write-csv"

test.each(["=1+1", "+SOMA(A1)", "-2+3", "@x", "- item", "=", "'=1+1"])(
  "disarms %j",
  (text) => expect(disarm(text)).toBe(text === "=" ? text : `'${text}`)
)

test.each(["-5", "-1.234,56", "+12%", "-", "a=b", "'aspas", "", "2-3"])(
  "leaves %j alone",
  (text) => expect(disarm(text)).toBe(text)
)

test("quotes only what needs it and keeps empty rows", () => {
  expect(
    writeCsv(
      ["a", "=b"],
      [
        ["x,y", 'd"e', null],
        ["1\n2", " z", "w"],
      ]
    )
  ).toBe(`a,'=b\n"x,y","1\n2"\n"d""e"," z"\n,w\n`)
  expect(writeCsv(["a"], [["1", null]])).toBe('a\n1\n""\n')
})
