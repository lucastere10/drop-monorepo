"use client"

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query"
import { useState } from "react"

import { conceal } from "@/lib/real-names"
import { request, type ReportDetail } from "@/lib/reports"

export type ChatMessage = {
  id: number
  role: "user" | "assistant"
  content: string
  /** Where the numbers of the answer came from. */
  queries: { reason: string; sql: string; columns: string[]; rows: unknown[][]; total: number }[]
  /** Numbers of the answer that nothing explains. */
  unchecked: string[]
  /** The answer also changed the report. */
  changed: boolean
  /** And the person undid that change. */
  undone: boolean
}

type Job = {
  status: "queued" | "running" | "succeeded" | "failed"
  result: { steps?: string[]; changed?: boolean }
  error: string
}

const wait = (ms: number) => new Promise((resolve) => setTimeout(resolve, ms))

/** Real names become codes before the question leaves, and the page puts them back in the answer. */
export function useReportChat(
  reportId: string,
  originals: Map<string, string>,
  onChanged: () => Promise<void>
) {
  const client = useQueryClient()
  const url = `/api/reports/${reportId}`
  const key = ["report-messages", reportId]
  const reportKey = ["report", reportId]
  const [pending, setPending] = useState<{ question: string; steps: string[] } | null>(null)

  const messages = useQuery({
    queryKey: key,
    queryFn: () => request<ChatMessage[]>(`${url}/messages`),
  })

  const ask = useMutation({
    mutationFn: async (typed: string) => {
      const question = conceal(typed.trim(), originals)
      setPending({ question, steps: [] })
      const { job_id, questions_left } = await request<{
        job_id: string
        questions_left: number | null
      }>(`${url}/chat`, "POST", { message: question })
      client.setQueryData<ReportDetail>(reportKey, (old) => old && { ...old, questions_left })
      for (let tries = 0; tries < 300; tries++) {
        const job = await request<Job>(`/api/jobs/${job_id}`)
        if (job.status === "failed") {
          const back = questions_left === null ? "Seus créditos voltaram" : "Esta pergunta não contou"
          throw new Error(`Não consegui responder agora. ${back}. Tente de novo.`)
        }
        if (job.status === "succeeded") return job.result
        setPending({ question, steps: job.result.steps ?? [] })
        await wait(tries < 20 ? 700 : 2000)
      }
      throw new Error("Está demorando demais. Recarregue a página em alguns minutos.")
    },
    onSuccess: async (result) => {
      await client.invalidateQueries({ queryKey: key })
      if (result.changed) await onChanged()
      void client.invalidateQueries({ queryKey: ["credits"] })
    },
    // A refusal may mean that there are no questions left, and a failure gives one back.
    onError: () => void client.invalidateQueries({ queryKey: reportKey }),
    onSettled: () => setPending(null),
  })

  return { messages, ask, pending }
}
