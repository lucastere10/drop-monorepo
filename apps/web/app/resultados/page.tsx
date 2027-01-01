import { Check, CircleAlert } from "lucide-react"
import type { Metadata } from "next"
import Link from "next/link"
import type { CSSProperties, ReactNode } from "react"

import { formatCount, formatValue } from "@/components/report/facts"
import { SiteHeader } from "@/components/site-header"

// Written by examples/measure.py. Never by hand: the page only counts what is in it.
import results from "./results.json"

const CODE = "https://github.com/lucastere10/drop-monorepo"

export const metadata: Metadata = {
  title: "Resultados dos testes · DRO/P",
  description: "O que o Drop acha, inventa e erra em dados cujas respostas são conhecidas.",
}

type Answer = (typeof results.questions)[number] | (typeof results.changes)[number]

const { patterns, errors, chance, protection, reports, questions, changes } = results

const sum = (values: number[]) => values.reduce((total, value) => total + value, 0)
const rights = (answers: Answer[]) => answers.filter((answer) => answer.right).length
const median = (values: number[]) => values.toSorted((a, b) => a - b)[values.length >> 1]
const dollars = (value: number) => `US$\u00a0${value.toFixed(3).replace(".", ",")}`
/** "os 14" when it is all of them, "13 dos 14" when it is not. */
const share = (part: number, all: number) =>
  part === all ? `os ${formatCount(all)}` : `${formatCount(part)} dos ${formatCount(all)}`

export default function ResultsPage() {
  const found = patterns.filter((pattern) => pattern.found).length
  const planted = sum(errors.map((error) => error.planted))
  const caught = sum(errors.map((error) => Math.min(error.found, error.planted)))
  const refused = sum(reports.map((report) => report.refused))
  const written = sum(reports.map((report) => report.numbers))
  const unexplained = sum(reports.map((report) => report.unexplained))
  const highest = Math.max(...[...reports, ...questions, ...changes].map((run) => run.cost))

  return (
    <>
      <SiteHeader />
      <main className="mx-auto w-full max-w-[44.5rem] px-5 py-12 sm:py-16">
        <header className="report-enter">
          <h1 className="font-bebas text-balance text-5xl leading-[0.95] tracking-wide sm:text-6xl">
            O que o Drop acha, inventa e erra
          </h1>
          <p className="mt-5 max-w-[60ch] text-pretty text-lg leading-relaxed">
            Criamos duas empresas fictícias e escondemos padrões e erros nas planilhas delas. Como as
            respostas são conhecidas, dá para contar os acertos.
          </p>
          <p className="mt-4 text-sm text-muted-foreground">
            Medido em {formatValue(results.measured_on, "date")}, com o modelo {results.model}.
          </p>
        </header>

        <Section order={1} title={`Acha ${share(found, patterns.length)} padrões escondidos`}>
          <p>
            Um padrão só conta quando vem com os números certos. Nas tabelas havia também{" "}
            {formatCount(planted)} linhas com problema, como pedidos sem pagamento e clientes repetidos, e o
            Drop apontou {share(caught, planted).replace("os", "as")}.
          </p>
          <Fold label="Ver os padrões e os erros">
            <Rows>
              {patterns.map((pattern) => (
                <Row key={pattern.text} company={pattern.company} text={pattern.text}>
                  <Mark right={pattern.found} labels={["Achou", "Não achou"]} />
                </Row>
              ))}
              {errors.map((error) => (
                <Row key={error.text} company={error.company} text={error.text}>
                  <span className="font-mono text-xs tabular-nums">
                    {formatCount(error.found)}{" "}
                    <span className="text-muted-foreground">de {formatCount(error.planted)}</span>
                  </span>
                </Row>
              ))}
            </Rows>
          </Fold>
        </Section>

        <Section
          order={2}
          title={
            chance.false === 0
              ? "Não inventa achado onde não há"
              : `Inventou ${formatCount(chance.false)} achados em dados embaralhados`
          }
        >
          <p>
            Em {chance.rounds} rodadas, embaralhamos cada coluna, e nada mais tinha relação com nada.
            Dos {formatCount(chance.tests)} cruzamentos testados, estes passaram por achado:
          </p>
          <dl className="mt-5 space-y-4">
            <FalseFindings label="No Drop, que desconta a quantidade de testes" count={chance.false} />
            <FalseFindings
              label="Com a regra comum de 5%, sem esse desconto"
              count={chance.false_without_correction}
            />
          </dl>
        </Section>

        <Section
          order={3}
          title={
            protection.leaked === 0
              ? `Nenhum dos ${formatCount(protection.values)} dados pessoais foi enviado`
              : `${formatCount(protection.leaked)} dados pessoais foram enviados`
          }
        >
          <p>
            A proteção mascarou o arquivo de clientes. Depois, outro programa procurou cada nome, CPF,
            e-mail e telefone no que iria para o servidor. No arquivo original, a mesma busca encontra
            todos.
          </p>
        </Section>

        <Section
          order={4}
          title={
            unexplained === 0
              ? "Todo número do relatório vem de um cálculo"
              : `Números dos relatórios sem origem: ${formatCount(unexplained)}`
          }
        >
          <p>
            A IA não digita números: ela aponta o cálculo, e o código põe o valor. Em {reports.length}{" "}
            relatórios, conferimos de novo os {formatCount(written)} números dos textos.{" "}
            {refused === 0
              ? "Nenhum trecho precisou ser corrigido."
              : `No caminho, o código recusou ${formatCount(refused)} ${refused === 1 ? "trecho, que a IA teve" : "trechos, que a IA teve"} de corrigir.`}
          </p>
          <Fold label="Ver as manchetes que a IA escreveu">
            <Rows>
              {reports.map((report, i) => (
                <Row key={i} company={report.company} text={report.headline}>
                  <span className="font-mono text-xs tabular-nums text-muted-foreground">
                    {formatCount(report.numbers)} números
                  </span>
                </Row>
              ))}
            </Rows>
          </Fold>
        </Section>

        <Section
          order={5}
          title={`Responde certo ${formatCount(rights(questions))} de ${formatCount(questions.length)} perguntas`}
        >
          <p>
            Cada resposta foi comparada com um cálculo feito à parte. As perguntas novas não ajudaram a
            ajustar a IA: este é o resultado da primeira vez que ela as viu.
          </p>
          <Score answers={questions} tuned="Perguntas que usamos para ajustar a IA" fresh="Perguntas novas" />
          <Mistakes answers={questions} />
          <Fold label={`Ver as ${questions.length} perguntas e respostas`}>
            <Answers answers={questions} />
          </Fold>
        </Section>

        <Section
          order={6}
          title={`Faz certo ${formatCount(rights(changes))} de ${formatCount(changes.length)} mudanças no relatório`}
        >
          <p>Aqui o pedido é para mudar o relatório, como “Foque o relatório na região Sul”.</p>
          <Score answers={changes} tuned="Pedidos que usamos para ajustar a IA" fresh="Pedidos novos" />
          <Mistakes answers={changes} />
          <Fold label={`Ver os ${changes.length} pedidos`}>
            <Answers answers={changes} />
          </Fold>
        </Section>

        <Section
          order={7}
          title={`Uma pergunta leva ${Math.round(median(questions.map((q) => q.seconds)))}\u00a0segundos e custa ${dollars(median(questions.map((q) => q.cost)))}`}
        >
          <p>
            A tabela tem os valores do meio: metade das vezes foi mais rápido, ou mais barato. A vez mais
            cara custou {dollars(highest)}.
          </p>
          <div className="mt-3 overflow-x-auto">
            <table className="w-full text-left text-sm tabular-nums">
              <thead className="text-muted-foreground">
                <tr>
                  <th scope="col" className="py-2 pr-4 font-normal">
                    <span className="sr-only">O que foi feito</span>
                  </th>
                  <th scope="col" className="py-2 pr-4 text-right font-normal">
                    Tempo
                  </th>
                  <th scope="col" className="py-2 text-right font-normal">
                    Custo da IA
                  </th>
                </tr>
              </thead>
              <tbody>
                <Cost label="Um relatório" runs={reports} />
                <Cost label="Uma pergunta" runs={questions} />
                <Cost label="Uma mudança" runs={changes} />
              </tbody>
            </table>
          </div>
        </Section>

        <Section order={8} title="O que estes números não mostram">
          <ul className="divide-y divide-border">
            <li className="py-3">
              As duas empresas e as perguntas são nossas. Planilhas reais são mais bagunçadas, e ali o
              Drop deve errar mais.
            </li>
            {/* Seen by reading the answers of 01/01/2027. Read them again after a new measure. */}
            <li className="py-3">
              Um número certo ainda pode enganar. Ao comparar a receita de 2026 com a de 2025, a IA
              acertou a conta, mas não avisou que os dados de 2025 só começam em julho.
            </li>
            <li className="py-3">
              A máscara pode deixar passar um nome raro em uma coluna de título desconhecido.
            </li>
          </ul>
        </Section>

        <Section order={9} title="Confira você">
          <p>
            Um programa faz todas as medidas e grava os números desta página. Ele, as planilhas e as
            respostas certas estão no{" "}
            <a href={CODE} className="underline underline-offset-4">
              código do Drop
            </a>
            .
          </p>
          <p className="mt-6">
            <Link
              href="/"
              className="inline-block bg-foreground px-5 py-2.5 text-sm text-background outline-none focus-visible:ring-3 focus-visible:ring-ring/50"
            >
              Testar o Drop
            </Link>
          </p>
        </Section>
      </main>
    </>
  )
}

function Section({ order, title, children }: { order: number; title: string; children: ReactNode }) {
  return (
    <section
      className="report-section relative mt-12 pt-8"
      style={{ "--order": order } as CSSProperties}
    >
      <div className="report-enter">
        <h2 className="text-balance text-xl font-semibold leading-snug">{title}</h2>
        <div className="mt-2 leading-relaxed [&>p]:max-w-[65ch] [&>p]:text-pretty">{children}</div>
      </div>
    </section>
  )
}

/** One square for each, so that 0 and 46 are seen and not only read. */
function FalseFindings({ label, count }: { label: string; count: number }) {
  return (
    <div>
      <dt className="text-sm">{label}</dt>
      <dd className="mt-1.5 flex items-start gap-3">
        <span className="w-8 shrink-0 font-mono text-sm leading-3 tabular-nums">{count}</span>
        {count === 0 ? (
          <span aria-hidden className="h-3 flex-1 border-b border-dashed border-border" />
        ) : (
          <span aria-hidden className="flex flex-1 flex-wrap gap-1">
            {Array.from({ length: count }, (_, i) => (
              <span key={i} className="size-3 bg-foreground" />
            ))}
          </span>
        )}
      </dd>
    </div>
  )
}

function Fold({ label, children }: { label: string; children: ReactNode }) {
  return (
    <details className="mt-5">
      <summary className="w-fit cursor-pointer rounded-sm py-1 text-sm text-muted-foreground underline-offset-4 outline-none hover:text-foreground hover:underline focus-visible:ring-2 focus-visible:ring-ring">
        {label}
      </summary>
      <div className="mt-2">{children}</div>
    </details>
  )
}

const Rows = ({ children }: { children: ReactNode }) => (
  <ul className="divide-y divide-border border-y border-border">{children}</ul>
)

function Row({ company, text, children }: { company: string; text: string; children: ReactNode }) {
  return (
    <li className="flex items-baseline justify-between gap-6 py-3 text-sm leading-normal">
      <p className="min-w-0">
        {text}
        <span className="block text-xs text-muted-foreground">{company}</span>
      </p>
      <div className="shrink-0">{children}</div>
    </li>
  )
}

function Mark({ right, labels }: { right: boolean; labels: [string, string] }) {
  const Icon = right ? Check : CircleAlert
  return (
    <span
      className={`flex items-center gap-1.5 text-xs ${right ? "text-muted-foreground" : "text-destructive"}`}
    >
      <Icon className="size-3.5" strokeWidth={1.75} aria-hidden />
      {right ? labels[0] : labels[1]}
    </span>
  )
}

function Score({ answers, fresh, tuned }: { answers: Answer[]; fresh: string; tuned: string }) {
  const sets = [
    { label: fresh, answers: answers.filter((answer) => answer.new) },
    { label: tuned, answers: answers.filter((answer) => !answer.new) },
  ]
  return (
    <dl className="mt-5 divide-y divide-border border-y border-border">
      {sets.map((set) => (
        <div key={set.label} className="flex items-baseline justify-between gap-6 py-3 text-sm">
          <dt>{set.label}</dt>
          <dd className="shrink-0 font-mono tabular-nums">
            {rights(set.answers)}{" "}
            <span className="text-muted-foreground">de {set.answers.length}</span>
          </dd>
        </div>
      ))}
    </dl>
  )
}

/** In the open: who only shows what went right proves little. */
function Mistakes({ answers }: { answers: Answer[] }) {
  const wrong = answers.filter((answer) => !answer.right)
  if (wrong.length === 0) return null
  return (
    <div className="mt-6">
      <h3 className="text-sm font-medium">Onde errou</h3>
      <div className="mt-2">
        <Answers answers={wrong} />
      </div>
    </div>
  )
}

/** The new ones first: they say more. */
function Answers({ answers }: { answers: Answer[] }) {
  return (
    <Rows>
      {answers.toSorted((a, b) => Number(b.new) - Number(a.new)).map((answer) => (
        <li key={answer.company + answer.question} className="py-4 text-sm leading-normal">
          <div className="flex items-baseline justify-between gap-6">
            <p className="font-medium">{answer.question}</p>
            <div className="shrink-0">
              <Mark right={answer.right} labels={["Certo", "Errado"]} />
            </div>
          </div>
          <p className="mt-1.5 max-w-[65ch] whitespace-pre-line wrap-anywhere">
            {answer.answer.replaceAll("**", "")}
          </p>
          <p className="mt-1.5 text-xs text-muted-foreground">
            {"expected" in answer ? `Esperado: ${answer.expected} · ` : null}
            {answer.company}
          </p>
        </li>
      ))}
    </Rows>
  )
}

function Cost({ label, runs }: { label: string; runs: { seconds: number; cost: number }[] }) {
  return (
    <tr className="border-t border-border">
      <th scope="row" className="py-3 pr-4 font-normal">
        {label}
      </th>
      <td className="py-3 pr-4 text-right">{Math.round(median(runs.map((run) => run.seconds)))} s</td>
      <td className="py-3 text-right">{dollars(median(runs.map((run) => run.cost)))}</td>
    </tr>
  )
}
