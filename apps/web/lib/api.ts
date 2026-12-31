import { cookies, headers as requestHeaders } from "next/headers"

export const ACCESS_COOKIE = "drop_access"
export const REFRESH_COOKIE = "drop_refresh"

export function apiBaseUrl() {
  return process.env.API_URL || process.env.NEXT_PUBLIC_API_URL || "http://localhost:8000"
}

export async function getAccessToken(): Promise<string | undefined> {
  const jar = await cookies()
  return jar.get(ACCESS_COOKIE)?.value
}

/**
 * Server-side fetch to Django API with Bearer token.
 * On 401, tries refresh once via internal cookie update is NOT possible here —
 * Route Handlers should prefer `apiFetchWithRefresh` from session helpers.
 */
export async function apiFetch(path: string, init: RequestInit = {}) {
  const token = await getAccessToken()
  const headers = new Headers(init.headers)
  if (token) headers.set("Authorization", `Bearer ${token}`)
  if (!headers.has("Content-Type") && !(init.body instanceof FormData)) {
    headers.set("Content-Type", "application/json")
  }
  return fetch(`${apiBaseUrl()}${path}`, { ...init, headers, cache: "no-store" })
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

export async function apiFetchWithAuth(path: string, init: RequestInit = {}) {
  const jar = await cookies()
  const token = jar.get(ACCESS_COOKIE)?.value
  const refresh = jar.get(REFRESH_COOKIE)?.value
  // Shows the site and API logs of one request together in Cloud Logging.
  const trace = (await requestHeaders()).get("x-cloud-trace-context")

  const doFetch = (access?: string) => {
    const headers = new Headers(init.headers)
    if (trace) headers.set("X-Cloud-Trace-Context", trace)
    if (access) headers.set("Authorization", `Bearer ${access}`)
    if (!headers.has("Content-Type") && !(init.body instanceof FormData)) {
      headers.set("Content-Type", "application/json")
    }
    return fetch(`${apiBaseUrl()}${path}`, { ...init, headers, cache: "no-store" })
  }

  // The access cookie expires together with its token: go straight to the refresh.
  const resp = token || !refresh ? await doFetch(token) : null
  if (resp && (resp.status !== 401 || !refresh)) {
    return { resp, newAccess: null as string | null, newRefresh: null as string | null }
  }

  const tokens = await refreshTokens(refresh as string)
  if (tokens === "unavailable") {
    // Not a 401: the session may still be good, so it must not be cleared.
    const body = { code: "unavailable", message: "Serviço indisponível. Tente de novo." }
    return { resp: Response.json(body, { status: 503 }), newAccess: null, newRefresh: null }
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
