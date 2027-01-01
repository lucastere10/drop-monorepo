"use client"

import { ArrowUp, CircleAlert, MessageSquareText, X } from "lucide-react"
import Link from "next/link"
import { useEffect, useRef, useState, type KeyboardEvent, type ReactNode } from "react"
import ReactMarkdown from "react-markdown"

import { formatValue } from "@/components/report/facts"
import { useReportChat, type ChatMessage } from "@/hooks/use-report-chat"
import type { Report } from "@/lib/contracts"
import { reveal } from "@/lib/real-names"

const MAX_LENGTH = 1000

/** The conversation beside the report. Closed, it is only a button in the corner. */
export function ChatPanel({
  reportId,
  report,
  originals,
  open,
  onOpen,
  locked,
  questionsLeft,
  canUndo,
  onUndo,
  onChanged,
}: {
  reportId: string
  report: Report
  originals: Map<string, string>
  open: boolean
  onOpen: (open: boolean) => void
  /** Why nobody can ask now, in the place of the field. */
  locked: ReactNode
  /** Null for who has an account. */
  questionsLeft: number | null
  canUndo: boolean
  onUndo: () => void
  onChanged: () => Promise<void>
}) {
  const { messages, ask, pending } = useReportChat(reportId, originals, onChanged)
  const [text, setText] = useState("")
  const field = useRef<HTMLTextAreaElement>(null)
  const opener = useRef<HTMLButtonElement>(null)
  const end = useRef<HTMLDivElement>(null)
  const list = messages.data ?? []
  const show = (content: string) => reveal(content, originals)

  useEffect(() => {
    if (open) field.current?.focus({ preventScroll: true })
  }, [open])

  useEffect(() => {
    if (open) end.current?.scrollIntoView({ block: "end" })
  }, [open, list.length, pending?.steps.length, pending?.question])

  function close() {
    onOpen(false)
    // The button only exists after the panel leaves.
    requestAnimationFrame(() => opener.current?.focus())
  }

  function send(question: string) {
    if (!question.trim() || ask.isPending) return
    setText("")
    ask.mutate(question, { onError: () => setText(question) })
  }

  function onKeyDown(event: KeyboardEvent<HTMLTextAreaElement>) {
    if (event.key === "Enter" && !event.shiftKey && !event.nativeEvent.isComposing) {
      event.preventDefault()
      send(text)
    }
  }

  if (!open) {
    return (
      <button
        ref={opener}
        type="button"
        onClick={() => onOpen(true)}
        className="fixed bottom-5 right-5 z-30 flex items-center gap-2.5 bg-foreground px-4 py-3 text-sm text-background outline-none transition-transform hover:-translate-y-0.5 focus-visible:ring-3 focus-visible:ring-ring/50 print:hidden"
      >
        <MessageSquareText className="size-4" strokeWidth={1.5} aria-hidden />
        Perguntar aos dados
      </button>
    )
  }

  const last = list.at(-1)
  return (
    <aside
      aria-label="Conversa sobre o relatório"
      onKeyDown={(event) => event.key === "Escape" && close()}
      className="chat-enter fixed inset-x-0 bottom-0 z-30 flex h-[80svh] flex-col border-t border-border bg-background lg:inset-y-0 lg:left-auto lg:h-svh lg:w-100 lg:border-l lg:border-t-0 print:hidden"
    >
      <div className="flex h-12 shrink-0 items-center justify-between border-b border-border pl-5 pr-2">
        <h2 className="text-sm font-medium">Pergunte ou peça uma mudança</h2>
        <button
          type="button"
          aria-label="Fechar a conversa"
          onClick={close}
          className="p-3 text-muted-foreground outline-none hover:text-foreground focus-visible:ring-3 focus-visible:ring-ring/50"
        >
          <X className="size-4" strokeWidth={1.5} aria-hidden />
        </button>
      </div>

      <div className="min-h-0 flex-1 space-y-6 overflow-y-auto overscroll-contain px-5 py-5">
        {messages.isError ? (
          <p role="alert" className="text-sm text-destructive">
            {messages.error.message}
          </p>
        ) : null}
        {list.length === 0 && !pending && !messages.isLoading && !locked ? (
          <Suggestions report={report} show={show} onPick={send} />
        ) : null}
        {list.map((message) =>
          message.role === "user" ? (
            <Question key={message.id}>{show(message.content)}</Question>
          ) : (
            <Answer
              key={message.id}
              message={message}
              show={show}
              onUndo={canUndo && message === last && !message.undone && !pending ? onUndo : undefined}
            />
          )
        )}
        {pending ? (
          <>
            {/* The server saves the question when it starts on it. */}
            {last?.role === "user" && last.content === pending.question ? null : (
              <Question>{show(pending.question)}</Question>
            )}
            <Working steps={pending.steps} />
          </>
        ) : null}
        {ask.isError ? (
          <p role="alert" className="text-sm text-destructive">
            {ask.error.message}
          </p>
        ) : null}
        <div ref={end} />
      </div>

      {locked ? (
        <div className="shrink-0 border-t border-border px-5 py-4 text-sm">{locked}</div>
      ) : (
        <form
          onSubmit={(event) => {
            event.preventDefault()
            send(text)
          }}
          className="shrink-0 border-t border-border p-3"
        >
          <div className="flex items-end gap-2 border border-border px-3 py-2 focus-within:border-foreground">
            <textarea
              ref={field}
              value={text}
              rows={1}
              maxLength={MAX_LENGTH}
              aria-label="Sua pergunta ou pedido"
              aria-describedby="chat-hint"
              placeholder="Quanto o Sul vendeu em março?"
              onChange={(event) => setText(event.target.value)}
              onKeyDown={onKeyDown}
              className="field-sizing-content max-h-40 min-h-9 flex-1 resize-none bg-transparent py-1.5 text-base outline-none placeholder:text-muted-foreground sm:text-sm"
            />
            <button
              type="submit"
              aria-label="Enviar"
              disabled={!text.trim() || ask.isPending}
              className="mb-0.5 bg-foreground p-2 text-background outline-none transition-opacity focus-visible:ring-3 focus-visible:ring-ring/50 disabled:opacity-30"
            >
              <ArrowUp className="size-4" strokeWidth={1.75} aria-hidden />
            </button>
          </div>
          <p id="chat-hint" className="mt-2 px-1 text-xs text-muted-foreground">
            {originals.size > 0
              ? "Um nome completo vira código antes de sair daqui."
              : "A IA consulta os dados mascarados e nunca vê os arquivos."}
            {questionsLeft === null ? null : (
              <span className="mt-0.5 block">
                {questionsLeft === 1 ? "Resta 1 pergunta" : `Restam ${questionsLeft} perguntas`} sem
                conta.
              </span>
            )}
          </p>
        </form>
      )}
    </aside>
  )
}

function Question({ children }: { children: string }) {
  return (
    <p className="ml-auto w-fit max-w-[85%] whitespace-pre-wrap bg-muted px-3.5 py-2.5 text-sm wrap-anywhere">
      {children}
    </p>
  )
}

function Answer({
  message,
  show,
  onUndo,
}: {
  message: ChatMessage
  show: (text: string) => string
  onUndo?: () => void
}) {
  return (
    <div className="space-y-3 text-sm leading-relaxed">
      <div className="space-y-2 wrap-anywhere [&_li]:ml-4 [&_ol]:list-decimal [&_strong]:font-semibold [&_ul]:list-disc">
        <ReactMarkdown
          allowedElements={["p", "strong", "em", "ul", "ol", "li", "br"]}
          unwrapDisallowed
        >
          {show(message.content)}
        </ReactMarkdown>
      </div>
      {message.unchecked.length > 0 ? (
        <p className="flex gap-2 text-destructive">
          <CircleAlert className="mt-0.5 size-4 shrink-0" strokeWidth={1.75} aria-hidden />
          Não achei de onde vem: {message.unchecked.join(", ")}. Confira antes de usar.
        </p>
      ) : null}
      {message.changed ? (
        <p className="flex items-baseline gap-3 text-muted-foreground">
          {message.undone ? "Mudança desfeita" : "Relatório atualizado"}
          {onUndo ? (
            <button
              type="button"
              onClick={onUndo}
              className="text-foreground underline decoration-border underline-offset-4 outline-none hover:decoration-foreground focus-visible:ring-3 focus-visible:ring-ring/50"
            >
              Desfazer
            </button>
          ) : null}
        </p>
      ) : null}
      {message.queries.length > 0 ? <Workings queries={message.queries} show={show} /> : null}
    </div>
  )
}

/** The queries behind an answer, for who wants to check it. */
function Workings({
  queries,
  show,
}: {
  queries: ChatMessage["queries"]
  show: (text: string) => string
}) {
  const cell = (value: unknown) =>
    typeof value === "number" ? formatValue(value, "decimal") : value == null ? "" : show(`${value}`)
  return (
    <details className="text-xs text-muted-foreground">
      <summary className="w-fit cursor-pointer rounded-sm py-1 underline-offset-4 outline-none hover:underline focus-visible:ring-2 focus-visible:ring-ring">
        Ver a conta
      </summary>
      <div className="mt-2 space-y-5">
        {queries.map((query, i) => (
          <div key={i}>
            <p className="text-foreground">{query.reason}</p>
            <pre className="mt-1.5 max-h-52 overflow-auto whitespace-pre-wrap border border-border px-3 py-2 font-mono text-[11px] leading-relaxed wrap-anywhere">
              {show(query.sql)}
            </pre>
            <div className="mt-1.5 max-h-52 overflow-auto border border-border">
              <table className="w-full text-left tabular-nums">
                <thead className="sticky top-0 bg-muted text-foreground">
                  <tr>
                    {query.columns.map((column, c) => (
                      <th key={c} scope="col" className="px-3 py-1.5 font-medium">
                        {column}
                      </th>
                    ))}
                  </tr>
                </thead>
                <tbody>
                  {query.rows.map((row, r) => (
                    <tr key={r} className="border-t border-border">
                      {row.map((value, c) => (
                        <td key={c} className="px-3 py-1.5">
                          {cell(value)}
                        </td>
                      ))}
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
            {query.total > query.rows.length ? (
              <p className="mt-1">
                As primeiras {query.rows.length} de {query.total} linhas
              </p>
            ) : null}
          </div>
        ))}
      </div>
    </details>
  )
}

function Working({ steps }: { steps: string[] }) {
  return (
    <p role="status" className="text-sm text-muted-foreground">
      {steps.at(-1) ?? "Pensando"}
      <span aria-hidden className="animate-stream-blink">
        _
      </span>
    </p>
  )
}

function Suggestions({
  report,
  show,
  onPick,
}: {
  report: Report
  show: (text: string) => string
  onPick: (question: string) => void
}) {
  const group = report.findings
    .filter((finding) => finding.columns.some((column) => column.role === "place"))
    .flatMap((finding) => finding.facts)
    .find((fact) => fact.id === "group")
  const ideas = [
    report.blocks.length > 0 ? "Qual destes achados eu olho primeiro, e por quê?" : null,
    group ? `Foque o relatório em ${group.value}` : null,
    report.quality.length > 0 ? "Algum problema nos dados muda as conclusões?" : null,
    "Que outras perguntas estes dados respondem?",
  ].filter((idea) => idea !== null)
  return (
    <ul className="divide-y divide-border border-y border-border">
      {ideas.map((idea) => (
        <li key={idea}>
          <button
            type="button"
            onClick={() => onPick(idea)}
            className="w-full py-3 text-left text-sm outline-none transition-colors hover:bg-muted/40 focus-visible:ring-3 focus-visible:ring-ring/50"
          >
            {show(idea)}
          </button>
        </li>
      ))}
    </ul>
  )
}

/** In the place of the field, for a visitor who asked all that is free. */
export function SignInToAsk({ reportId }: { reportId: string }) {
  return (
    <p>
      Acabaram as perguntas sem conta.{" "}
      <Link
        href={`/login?next=${encodeURIComponent(`/relatorios/${reportId}`)}`}
        className="underline underline-offset-4"
      >
        Entre
      </Link>{" "}
      para continuar: este relatório fica salvo na sua conta.
    </p>
  )
}
