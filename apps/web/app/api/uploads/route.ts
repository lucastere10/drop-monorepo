import { NextResponse } from "next/server"

import { apiFetchWithAuth } from "@/lib/api"
import { setAuthCookies } from "@/lib/auth-cookies"

/** Receives tables already masked by `lib/protection`. The API checks them again. */
export async function POST(request: Request) {
  const form = await request.formData().catch(() => null)
  if (!form) {
    return NextResponse.json(
      {
        code: "invalid_form",
        message: "O envio chegou incompleto. Tente de novo.",
      },
      { status: 400 }
    )
  }
  const { resp, newAccess, newRefresh } = await apiFetchWithAuth(
    "/api/uploads/",
    {
      method: "POST",
      body: form,
    }
  )
  const text = await resp.text()
  const out = new NextResponse(text, {
    status: resp.status,
    headers: {
      "Content-Type": resp.headers.get("Content-Type") || "application/json",
    },
  })
  if (newAccess && newRefresh) {
    setAuthCookies(out, newAccess, newRefresh)
  }
  return out
}
