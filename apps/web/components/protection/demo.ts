import type { ProtectedColumnPreview, ProtectionProgress } from "@/lib/contracts"

/** Made-up people from the Vaga-lume example: these CPFs and phones belong to nobody. */
const COLUMNS: ProtectedColumnPreview[] = [
  {
    table: "clientes",
    name: "nome",
    kind: "name",
    samples: [
      { original: "Davi Hora Lima", masked: "Pessoa 0001" },
      { original: "Marina Gomes Silveira", masked: "Pessoa 0002" },
      { original: "Elisa Gomes Teixeira", masked: "Pessoa 0003" },
    ],
  },
  {
    table: "clientes",
    name: "cpf",
    kind: "cpf",
    samples: [
      { original: "000.000.001-91", masked: "CPF 0001" },
      { original: "000.000.002-72", masked: "CPF 0002" },
      { original: "000.000.003-53", masked: "CPF 0003" },
    ],
  },
  {
    table: "clientes",
    name: "email",
    kind: "email",
    samples: [
      { original: "davi.hora@example.com", masked: "E-mail 0001" },
      { original: "marina.gomes@example.com", masked: "E-mail 0002" },
      { original: "elisa.teixeira@example.com", masked: "E-mail 0003" },
    ],
  },
  {
    table: "clientes",
    name: "telefone",
    kind: "phone",
    samples: [
      { original: "(11) 90000-0001", masked: "Telefone 0001" },
      { original: "(81) 90000-0002", masked: "Telefone 0002" },
      { original: "(41) 90000-0003", masked: "Telefone 0003" },
    ],
  },
]

/** What the real protection would report for this file. The stage sets the pace. */
export const DEMO_START: ProtectionProgress = { step: "reading", file_name: "clientes.csv" }
export const DEMO_END: ProtectionProgress = { step: "protected", columns: COLUMNS }
