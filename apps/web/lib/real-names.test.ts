import { expect, test } from "vitest"

import { conceal, hasTokens, reveal, revealAll } from "./real-names"

const originals = new Map([
  ["Pessoa 0001", "Ana Lima"],
  ["Pessoa 0002", "Ana Lima Souza"],
  ["Pessoa 0003", "José da Conceição"],
  ["CPF 0001", "529.982.247-25"],
  ["E-mail 0001", "ana@example.com"],
])

test("shows the real values of a text and of a whole report", () => {
  expect(reveal("Pessoa 0002 comprou mais que Pessoa 0009.", originals)).toBe(
    "Ana Lima Souza comprou mais que Pessoa 0009."
  )
  const report = { blocks: [{ text: "x" }], data: [{ x: "Pessoa 0001", y: 3 }], none: null }
  expect(revealAll(report, originals).data).toEqual([{ x: "Ana Lima", y: 3 }])
  expect(hasTokens(report, originals)).toBe(true)
  expect(hasTokens({ x: "Pessoa 0099" }, originals)).toBe(false)
})

test.each([
  ["Quanto a Ana Lima Souza comprou?", "Quanto a Pessoa 0002 comprou?"],
  ["E a ana lima?", "E a Pessoa 0001?"],
  ["Pedidos de JOSE DA CONCEICAO em maio", "Pedidos de Pessoa 0003 em maio"],
  ["O CPF 52998224725 aparece?", "O CPF CPF 0001 aparece?"],
  ["Mande para Ana@example.com", "Mande para E-mail 0001"],
  ["E o 111.444.777-35?", "E o [dado pessoal]?"],
  ["Qual o total do Sul em março de 2026?", "Qual o total do Sul em março de 2026?"],
  ["Entregas em Lima", "Entregas em Lima"],
])("%s", (typed, sent) => {
  expect(conceal(typed, originals)).toBe(sent)
})
