import { cookies, headers as requestHeaders } from "next/headers"
import { NextResponse } from "next/server"

import { setAuthCookies } from "@/lib/auth-cookies"

export const ACCESS_COOKIE = "drop_access"
export const REFRESH_COOKIE = "drop_refresh"

export function apiBaseUrl() {
  return process.env.API_URL || process.env.NEXT_PUBLIC_API_URL || "http://localhost:8000"
}

/** Without either cookie the answer is always 401, so there is no need to wake the API. */
export async function hasSession() {
  const jar = await cookies()
  return jar.has(ACCESS_COOKIE) || jar.has(REFRESH_COOKIE)
}

type Refreshed = { access: string; refresh: string } | "rejected" | "unavailable"

async function requestTokens(refresh: string): Promise<Refreshed> {
  try {
    const resp = await fetch(`${apiBaseUrl()}/api/auth/token/refresh/`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ refresh }),
    })
    if (resp.status >= 500) return "unavailable"
    const data = resp.ok ? await resp.json() : null
    if (!data?.access) return "rejected"
    return { access: data.access, refresh: data.refresh || refresh }
  } catch {
    return "unavailable"
  }
}

// On globalThis because each route handler gets its own copy of this module.
const shared = globalThis as typeof globalThis & {
  dropRefreshes?: Map<string, Promise<Refreshed>>
}
const refreshes = (shared.dropRefreshes ??= new Map())

/**
 * A refresh token works only once, and a page opens with several requests in parallel.
 * They must share one refresh: otherwise the first wins, the others get 401 and the
 * person is signed out. The result is kept for a while for requests that arrive late.
 */
function refreshTokens(refresh: string): Promise<Refreshed> {
  const running = refreshes.get(refresh)
  if (running) return running
  const started = requestTokens(refresh).then((result) => {
    if (result === "unavailable") refreshes.delete(refresh)
    else setTimeout(() => refreshes.delete(refresh), 30_000).unref?.()
    return result
  })
  refreshes.set(refresh, started)
  return started
}

const unavailable = () =>
  Response.json(
    { code: "unavailable", message: "O servidor do Drop não está respondendo. Tente de novo." },
    { status: 503 }
  )

export async function apiFetchWithAuth(path: string, init: RequestInit = {}) {
  const jar = await cookies()
  const token = jar.get(ACCESS_COOKIE)?.value
  const refresh = jar.get(REFRESH_COOKIE)?.value
  const visitor = await requestHeaders()
  // Shows the site and API logs of one request together in Cloud Logging.
  const trace = visitor.get("x-cloud-trace-context")
  // The API limits the use of each visitor. Without this, all of them would look like one: the
  // site. Cloud Run writes the last address; the others come from the visitor, who can invent them.
  const ip = visitor.get("x-forwarded-for")?.split(",").at(-1)?.trim()

  const doFetch = async (access?: string) => {
    const headers = new Headers(init.headers)
    if (trace) headers.set("X-Cloud-Trace-Context", trace)
    if (ip) headers.set("X-Forwarded-For", ip)
    if (access) headers.set("Authorization", `Bearer ${access}`)
    if (!headers.has("Content-Type") && !(init.body instanceof FormData)) {
      headers.set("Content-Type", "application/json")
    }
    try {
      return await fetch(`${apiBaseUrl()}${path}`, { ...init, headers, cache: "no-store" })
    } catch (error) {
      console.error(`API unreachable: ${path}`, error)
      return unavailable()
    }
  }

  // The access cookie expires together with its token: go straight to the refresh.
  const resp = token || !refresh ? await doFetch(token) : null
  if (resp && (resp.status !== 401 || !refresh)) {
    return { resp, newAccess: null as string | null, newRefresh: null as string | null }
  }

  const tokens = await refreshTokens(refresh as string)
  if (tokens === "unavailable") {
    // Not a 401: the session may still be good, so it must not be cleared.
    return { resp: unavailable(), newAccess: null, newRefresh: null }
  }
  if (tokens === "rejected") {
    return { resp: resp ?? (await doFetch()), newAccess: null, newRefresh: null }
  }
  return {
    resp: await doFetch(tokens.access),
    newAccess: tokens.access,
    newRefresh: tokens.refresh,
  }
}

/** Answers a browser request with what the API says, and keeps a renewed session. */
export async function proxyApi(path: string, init?: RequestInit) {
  const { resp, newAccess, newRefresh } = await apiFetchWithAuth(path, init)
  // These cannot carry a body.
  const empty = [204, 205, 304].includes(resp.status)
  const out = new NextResponse(empty ? null : await resp.text(), {
    status: resp.status,
    headers: empty
      ? undefined
      : { "Content-Type": resp.headers.get("Content-Type") || "application/json" },
  })
  if (newAccess && newRefresh) setAuthCookies(out, newAccess, newRefresh)
  return out
}
