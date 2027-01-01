import type { Report } from "@/lib/contracts"

/** What the API says about one report. */
export type ReportDetail = {
  id: string
  status: "ready" | "writing" | "failed"
  /** The part of the work going on, while `writing`. */
  step: "waiting" | "crossing" | "writing" | ""
  error: string
  title: string
  source: string
  content: Report | null
  written_by_ai: boolean
  can_undo: boolean
  /** The masked tables are still on the server, so questions can be answered. */
  has_data: boolean
  data_expires_at: string | null
  /** How many questions a visitor can still ask. Null with an account. */
  questions_left: number | null
  is_anonymous: boolean
  is_public: boolean
  share_token: string
  expires_at: string | null
  created_at: string
}

export type ReportListItem = Pick<
  ReportDetail,
  "id" | "status" | "title" | "source" | "is_public" | "created_at"
>

export type SharedReport = { title: string; source: string; content: Report; created_at: string }

export class RequestError extends Error {
  constructor(
    readonly status: number,
    readonly code: string,
    message: string
  ) {
    super(message)
  }
}

export async function request<T>(path: string, method = "GET", body?: unknown): Promise<T> {
  let response: Response
  try {
    response = await fetch(path, {
      method,
      headers: body === undefined ? undefined : { "Content-Type": "application/json" },
      body: body === undefined ? undefined : JSON.stringify(body),
    })
  } catch {
    throw new RequestError(0, "offline", "Sem conexão. Confira a internet e tente de novo.")
  }
  const data = response.status === 204 ? null : await response.json().catch(() => null)
  if (!response.ok) {
    throw new RequestError(
      response.status,
      data?.code ?? "error",
      data?.message ?? "Algo deu errado. Tente de novo."
    )
  }
  return data as T
}

const DAY = new Intl.DateTimeFormat("pt-BR", { day: "2-digit", month: "2-digit", year: "numeric" })
const MOMENT = new Intl.DateTimeFormat("pt-BR", {
  day: "2-digit",
  month: "2-digit",
  hour: "2-digit",
  minute: "2-digit",
})

export const formatDay = (value: string) => DAY.format(new Date(value))
export const formatMoment = (value: string) => MOMENT.format(new Date(value))
