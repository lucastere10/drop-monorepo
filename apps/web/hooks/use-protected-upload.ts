"use client"

import { useRouter } from "next/navigation"
import { useCallback, useRef, useState } from "react"

import type { ProtectionStep } from "@/components/protection/protection-stage"
import type { ProtectionProgress } from "@/lib/contracts"
import { saveOriginals } from "@/lib/originals"
import { ProtectionError, protectFiles, sendProtected } from "@/lib/protection"

/**
 * From the files to the report. The real names are saved in this browser, only the masked tables are
 * sent, and the page changes when both the animation and the upload have ended.
 */
export function useProtectedUpload() {
  const router = useRouter()
  const [progress, setProgress] = useState<ProtectionProgress | null>(null)
  const [step, setStep] = useState<ProtectionStep>("reading")
  const [run, setRun] = useState(0)
  const [error, setError] = useState("")
  const ready = useRef<{ reportId?: string; shown?: boolean }>({})

  const leave = useCallback(() => {
    const { reportId, shown } = ready.current
    if (reportId && shown) router.push(`/relatorios/${reportId}`)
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
      try {
        const result = await protectFiles(files, setProgress)
        const stored = await sendProtected(result)
        await saveOriginals(stored.report_id, result.originals)
        mine.reportId = stored.report_id
        leave()
      } catch (reason) {
        setProgress(null)
        setError(
          reason instanceof ProtectionError
            ? reason.message
            : "Não consegui preparar os arquivos. Tente de novo."
        )
      }
    },
    [leave]
  )

  const onStep = useCallback(
    (next: ProtectionStep) => {
      setStep(next)
      if (next === "done") {
        ready.current.shown = true
        leave()
      }
    },
    [leave]
  )

  return { start, progress, step, onStep, run, error, setError, busy: progress !== null }
}

export type ProtectedUpload = ReturnType<typeof useProtectedUpload>
