import { proxyApi } from "@/lib/api"

type Ctx = { params: Promise<{ id: string }> }

const path = async (ctx: Ctx) => `/api/reports/${encodeURIComponent((await ctx.params).id)}/`

export async function GET(_req: Request, ctx: Ctx) {
  return proxyApi(await path(ctx))
}

export async function PATCH(request: Request, ctx: Ctx) {
  return proxyApi(await path(ctx), { method: "PATCH", body: await request.text() })
}

export async function DELETE(_req: Request, ctx: Ctx) {
  return proxyApi(await path(ctx), { method: "DELETE" })
}
