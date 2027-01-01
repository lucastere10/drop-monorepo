import { NextResponse } from "next/server"

import { proxyApi } from "@/lib/api"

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
  return proxyApi("/api/uploads/", { method: "POST", body: form })
}
