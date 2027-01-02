import { expect, test } from "vitest"

import { queryCell } from "./query-cell"

test.each([
  [2025, "ano", "2025"],
  [2025, "Ano do pedido", "2025"],
  [2025, '"year"("data")', "2025"],
  [2025, "pedidos", "2.025"],
  [1435, "pedidos_por_ano", "1.435"],
  [2025.5, "ano", "2.025,5"],
  [4821, "companyId", "4821"],
  [4821, "id_cliente", "4821"],
  [4821, "cidades", "4.821"],
  [1032294.192, "receita", "1.032.294,19"],
  ["2025-07-01", "inicio", "2025-07-01"],
  [null, "nota", ""],
  [true, "pago", "true"],
])("%s in %s reads %s", (value, column, text) => {
  expect(queryCell(value, column)).toBe(text)
})
