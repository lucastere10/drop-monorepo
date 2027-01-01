import { NextResponse } from "next/server"

import { proxyApi } from "@/lib/api"

type Ctx = { params: Promise<{ id: string; action: string }> }

const READ = new Set(["messages"])
const WRITE = new Set(["undo", "rewrite", "claim", "chat"])

async function forward(ctx: Ctx, allowed: Set<string>, init?: RequestInit) {
  const { id, action } = await ctx.params
  if (!allowed.has(action)) {
    return NextResponse.json({ code: "not_found", message: "Ação inválida." }, { status: 404 })
  }
  return proxyApi(`/api/reports/${encodeURIComponent(id)}/${action}/`, init)
}

export async function GET(_req: Request, ctx: Ctx) {
  return forward(ctx, READ)
}

export async function POST(request: Request, ctx: Ctx) {
  return forward(ctx, WRITE, { method: "POST", body: (await request.text()) || "{}" })
}
