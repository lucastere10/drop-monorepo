"use client"

import { useRouter } from "next/navigation"
import { useCallback, useRef, useState } from "react"

import type { ProtectionStep } from "@/components/protection/protection-stage"
import type { ProtectionProgress } from "@/lib/contracts"
import { saveOriginals } from "@/lib/originals"
import { ProtectionError, protectFiles, sendProtected } from "@/lib/protection"

/**
 * From the files to the report. The real names are saved in this browser, only the masked tables are
 * sent, and the page changes when both the animation and the upload have ended. An upload that fails
 * also waits: the tables were masked, and the person should see that to the end.
 */
export function useProtectedUpload() {
  const router = useRouter()
  const [progress, setProgress] = useState<ProtectionProgress | null>(null)
  const [step, setStep] = useState<ProtectionStep>("reading")
  const [run, setRun] = useState(0)
  const [error, setError] = useState("")
  const ready = useRef<{ reportId?: string; failure?: string; shown?: boolean }>({})

  const finish = useCallback(() => {
    const { reportId, failure, shown } = ready.current
    if (!shown) return
    if (reportId) router.push(`/relatorios/${reportId}`)
    else if (failure) {
      setProgress(null)
      setError(failure)
    }
  }, [router])

  const start = useCallback(
    async (files: File[]) => {
      if (files.length === 0) return
      const mine: typeof ready.current = {}
      ready.current = mine
      setError("")
      setStep("reading")
      setRun((n) => n + 1)
      setProgress({ step: "reading", file_name: files[0].name })
      let masked = false
      try {
        const result = await protectFiles(files, setProgress)
        masked = true
        const stored = await sendProtected(result)
        await saveOriginals(stored.report_id, result.originals)
        mine.reportId = stored.report_id
      } catch (reason) {
        mine.failure =
          reason instanceof ProtectionError
            ? reason.message
            : "Não consegui preparar os arquivos. Tente de novo."
        // Files that could not be read have no animation to finish.
        if (!masked) mine.shown = true
      }
      finish()
    },
    [finish]
  )

  const onStep = useCallback(
    (next: ProtectionStep) => {
      setStep(next)
      if (next === "done") {
        ready.current.shown = true
        finish()
      }
    },
    [finish]
  )

  return { start, progress, step, onStep, run, error, setError, busy: progress !== null }
}

export type ProtectedUpload = ReturnType<typeof useProtectedUpload>
