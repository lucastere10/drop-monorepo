"use client"

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query"
import Link from "next/link"
import { useParams, useRouter } from "next/navigation"
import { useEffect, useMemo, useState, type ReactNode } from "react"
import { flushSync } from "react-dom"

import { useAuth } from "@/components/auth-provider"
import { BlockActions } from "@/components/report/block-actions"
import { FindingChart } from "@/components/report/charts/finding-chart"
import { ReportView } from "@/components/report/report-view"
import { ReportWriting } from "@/components/report/report-writing"
import { ShareStrip } from "@/components/report/share-strip"
import { SiteHeader } from "@/components/site-header"
import { prefersReducedMotion } from "@/lib/motion"
import { deleteOriginals, loadOriginals } from "@/lib/originals"
import { hasTokens, reveal, revealAll } from "@/lib/real-names"
import { formatDay, formatMoment, request, RequestError, type ReportDetail } from "@/lib/reports"

const NO_NAMES = new Map<string, string>()

export default function ReportPage() {
  const { id } = useParams<{ id: string }>()
  const router = useRouter()
  const client = useQueryClient()
  const { isAuthenticated } = useAuth()
  const [namesOn, setNamesOn] = useState(false)
  const [notice, setNotice] = useState("")
  const key = useMemo(() => ["report", id], [id])
  const url = `/api/reports/${id}`

  const query = useQuery({
    queryKey: key,
    queryFn: () => request<ReportDetail>(url),
    refetchInterval: ({ state }) => (state.data?.status === "writing" ? 1500 : false),
    retry: (count, error) => !(error instanceof RequestError && error.status === 404) && count < 2,
  })
  const report = query.data

  const { data: originals = NO_NAMES } = useQuery({
    queryKey: ["originals", id],
    queryFn: () => loadOriginals(id),
    staleTime: Infinity,
  })

  const change = useMutation({
    mutationFn: ({ path = "", method = "POST", body }: Change) =>
      request<ReportDetail>(`${url}${path}`, method, body),
    onMutate: () => setNotice(""),
    onSuccess: (next) => withTransition(() => client.setQueryData(key, next)),
    onError: (error) => setNotice(error.message),
  })
  const { mutate } = change

  // Who made it without an account and then signed in keeps it.
  useEffect(() => {
    if (isAuthenticated && report?.is_anonymous) mutate({ path: "/claim" })
  }, [isAuthenticated, report?.is_anonymous, mutate])

  // It is also the name of the PDF file.
  useEffect(() => {
    if (report?.title) document.title = `${report.title} · DRO/P`
  }, [report?.title])

  const content = report?.content
  const hasNames = useMemo(
    () => Boolean(content && hasTokens(content, originals)),
    [content, originals]
  )
  const shown = useMemo(
    () => (content && namesOn ? revealAll(content, originals) : content),
    [content, namesOn, originals]
  )

  if (!report) {
    return (
      <Page>
        {query.isError ? (
          <Message title="Não achei este relatório">
            <p>{query.error.message}</p>
            <p>
              Sem conta, um relatório dura 24 horas. <HomeLink />
            </p>
          </Message>
        ) : null}
      </Page>
    )
  }

  if (report.status === "writing") {
    return (
      <Page>
        <ReportWriting step={report.step} />
      </Page>
    )
  }

  if (!shown) {
    return (
      <Page>
        <Message title="O relatório não saiu">
          <p>{report.error}</p>
          {notice ? <p role="alert">{notice}</p> : null}
          {report.has_data ? (
            <MainButton disabled={change.isPending} onClick={() => mutate({ path: "/rewrite" })}>
              Tentar de novo
            </MainButton>
          ) : (
            <HomeLink />
          )}
        </Message>
      </Page>
    )
  }

  const ids = shown.blocks.map((block) => block.id)
  const arrange = (blocks: string[]) => mutate({ method: "PATCH", body: { blocks } })

  async function remove() {
    try {
      await request(url, "DELETE")
      await deleteOriginals(id)
      router.push(isAuthenticated ? "/dashboard" : "/")
    } catch (error) {
      setNotice(error instanceof Error ? error.message : "Não consegui excluir.")
    }
  }

  return (
    <Page
      actions={
        <>
          {report.can_undo ? (
            <HeaderButton
              disabled={change.isPending}
              onClick={() => mutate({ path: "/undo" })}
            >
              Desfazer
            </HeaderButton>
          ) : null}
          {hasNames ? (
            <HeaderButton pressed={namesOn} onClick={() => setNamesOn((on) => !on)}>
              {namesOn ? "Ocultar nomes" : "Mostrar nomes"}
            </HeaderButton>
          ) : null}
          {report.is_public ? null : (
            <HeaderButton
              disabled={change.isPending}
              onClick={() => mutate({ method: "PATCH", body: { is_public: true } })}
            >
              Compartilhar
            </HeaderButton>
          )}
          <HeaderButton onClick={() => window.print()}>Salvar em PDF</HeaderButton>
        </>
      }
      strip={
        report.is_public ? (
          <ShareStrip
            report={report}
            hasNames={hasNames}
            busy={change.isPending}
            onStop={() => mutate({ method: "PATCH", body: { is_public: false } })}
          />
        ) : null
      }
    >
      {notice ? (
        <p role="alert" className="mx-auto mb-8 max-w-[44.5rem] px-5 text-sm text-destructive print:hidden">
          {notice}
        </p>
      ) : null}
      {report.written_by_ai ? null : (
        <div className="mx-auto mb-10 max-w-[44.5rem] px-5 print:hidden">
          <div className="flex flex-wrap items-center justify-between gap-3 border border-dashed border-border px-4 py-3 text-sm">
            <p>A IA não respondeu desta vez. Os achados estão certos, mas o texto é automático.</p>
            {report.has_data ? (
              <button
                type="button"
                disabled={change.isPending}
                onClick={() => mutate({ path: "/rewrite" })}
                className="underline underline-offset-4"
              >
                Escrever com a IA
              </button>
            ) : null}
          </div>
        </div>
      )}
      <ReportView
        report={shown}
        source={`Feito com ${namesOn ? reveal(report.source, originals) : report.source}, em ${formatDay(report.created_at)}.`}
        renderChart={(finding) => <FindingChart chart={finding.chart} />}
        blockActions={(blockId, index) => (
          <BlockActions
            index={index}
            count={ids.length}
            disabled={change.isPending}
            onMove={(to) => {
              const next = ids.filter((other) => other !== blockId)
              next.splice(to, 0, blockId)
              arrange(next)
            }}
            onRemove={() => arrange(ids.filter((other) => other !== blockId))}
          />
        )}
      />
      <Footer report={report} onRemove={() => void remove()} />
    </Page>
  )
}

type Change = { path?: string; method?: string; body?: unknown }

/** Blocks slide to their new place instead of jumping. */
function withTransition(update: () => void) {
  if (!document.startViewTransition || prefersReducedMotion()) return update()
  document.startViewTransition(() => flushSync(update))
}

function Page({
  actions,
  strip,
  children,
}: {
  actions?: ReactNode
  strip?: ReactNode
  children: ReactNode
}) {
  return (
    <>
      <div className="print:hidden">
        <SiteHeader rightExtra={actions} />
      </div>
      {strip}
      <main className="py-12 sm:py-16 print:py-0">{children}</main>
    </>
  )
}

function Message({ title, children }: { title: string; children: ReactNode }) {
  return (
    <div className="mx-auto max-w-[44.5rem] space-y-4 px-5">
      <h1 className="font-bebas text-balance text-5xl leading-[0.95] tracking-wide">{title}</h1>
      {children}
    </div>
  )
}

const HomeLink = () => (
  <Link href="/" className="underline underline-offset-4">
    Enviar arquivos
  </Link>
)

function MainButton(props: { disabled: boolean; onClick: () => void; children: ReactNode }) {
  return (
    <button
      type="button"
      className="bg-foreground px-5 py-2.5 text-sm text-background outline-none focus-visible:ring-3 focus-visible:ring-ring/50 disabled:opacity-50"
      {...props}
    />
  )
}

function HeaderButton({
  pressed,
  ...props
}: {
  pressed?: boolean
  disabled?: boolean
  onClick: () => void
  children: ReactNode
}) {
  return (
    <button
      type="button"
      aria-pressed={pressed}
      className="py-1 text-muted-foreground outline-none transition-colors hover:text-foreground focus-visible:ring-3 focus-visible:ring-ring/50 disabled:opacity-50"
      {...props}
    />
  )
}

function Footer({ report, onRemove }: { report: ReportDetail; onRemove: () => void }) {
  const [asking, setAsking] = useState(false)
  return (
    <footer className="mx-auto mt-16 flex max-w-[44.5rem] flex-wrap items-baseline justify-between gap-x-6 gap-y-2 px-5 text-xs text-muted-foreground print:hidden">
      <p>
        {report.data_expires_at
          ? `Os dados mascarados saem do servidor em ${formatMoment(report.data_expires_at)}.`
          : "Os dados mascarados já saíram do servidor."}
      </p>
      {asking ? (
        <p role="group" aria-label="Confirmar exclusão" className="flex gap-4">
          <span>Excluir o relatório e os dados?</span>
          <button
            type="button"
            onClick={onRemove}
            className="text-destructive underline underline-offset-4"
          >
            Excluir
          </button>
          <button type="button" autoFocus onClick={() => setAsking(false)} className="underline underline-offset-4">
            Cancelar
          </button>
        </p>
      ) : (
        <button
          type="button"
          onClick={() => setAsking(true)}
          className="underline decoration-border underline-offset-4 hover:text-foreground"
        >
          Excluir
        </button>
      )}
    </footer>
  )
}
