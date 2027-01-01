/** Made-up files to try Drop. The first one has several tables, as real work does. */
export type Sample = { id: string; title: string; about: string; files: string[] }

export const SAMPLES: Sample[] = [
  {
    id: "vaga-lume",
    title: "Loja de luminárias Vaga-lume",
    about: "6 tabelas",
    files: [
      "vaga-lume/clientes.csv",
      "vaga-lume/pedidos.csv",
      "vaga-lume/itens.csv",
      "vaga-lume/pagamentos.csv",
      "vaga-lume/produtos.xlsx",
    ],
  },
  { id: "work-stress", title: "Estresse no trabalho", about: "1 tabela", files: ["work-stress.csv"] },
  {
    id: "customer-segmentation",
    title: "Segmentação de clientes",
    about: "1 tabela",
    files: ["customer-segmentation.csv"],
  },
  {
    id: "real-estate",
    title: "Preço de imóveis",
    about: "1 tabela",
    files: ["real-estate-pricing.csv"],
  },
  { id: "grade-prediction", title: "Notas de alunos", about: "1 tabela", files: ["grade-prediction.csv"] },
  { id: "health-risk", title: "Risco cardiovascular", about: "1 tabela", files: ["health-risk.csv"] },
]

export async function loadSample(sample: Sample): Promise<File[]> {
  return Promise.all(
    sample.files.map(async (path) => {
      const response = await fetch(`/samples/${path}`)
      if (!response.ok) throw new Error(`Sample not found: ${path}`)
      return new File([await response.blob()], path.split("/").pop()!)
    })
  )
}
