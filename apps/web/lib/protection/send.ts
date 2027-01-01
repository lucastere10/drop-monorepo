import type { ProtectedUpload, ProtectionResult } from "@/lib/contracts"

import { ProtectionError } from "./errors"

export type StoredUpload = {
  id: string
  /** Its report, which is already being written. */
  report_id: string
  expires_at: string
  tables: { id: string; n_rows: number; n_cols: number }[]
}

/** All that is sent: the manifest and one CSV per table. */
export function toForm({
  manifest,
  files,
}: Pick<ProtectionResult, "manifest" | "files">): FormData {
  const form = new FormData()
  form.append("manifest", JSON.stringify(manifest satisfies ProtectedUpload))
  for (const [id, csv] of files) form.append(id, csv, `${id}.csv`)
  return form
}

export async function sendProtected(
  result: Pick<ProtectionResult, "manifest" | "files">,
  url = "/api/uploads"
): Promise<StoredUpload> {
  let response: Response
  try {
    response = await fetch(url, { method: "POST", body: toForm(result) })
  } catch {
    throw new ProtectionError(
      "upload_failed",
      "Não consegui falar com o servidor. Tente de novo."
    )
  }
  const body = await response.json().catch(() => null)
  if (!response.ok) {
    throw new ProtectionError(
      "upload_failed",
      body?.message ?? "O envio falhou. Tente de novo."
    )
  }
  return body
}
