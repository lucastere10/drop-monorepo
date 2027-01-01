import { NextResponse } from "next/server"

import { hasSession, proxyApi } from "@/lib/api"

export async function GET() {
  if (!(await hasSession())) {
    return NextResponse.json({ code: "no_session", message: "Sem sessão." }, { status: 401 })
  }
  return proxyApi("/api/reports/")
}
