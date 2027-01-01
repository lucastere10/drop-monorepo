"use client"

import { useRef, useState, type DragEvent, type ReactNode, type Ref } from "react"

import { CreditsAlert } from "@/components/credits-alert"
import { ProtectionStage } from "@/components/protection/protection-stage"
import type { ProtectedUpload } from "@/hooks/use-protected-upload"
import { isCreditsNotice } from "@/lib/credits"
import { cn } from "@/lib/utils"

/** Drop anywhere in the element that gets `props`: next to the box, the browser would open the file. */
export function useFileDrop(upload: ProtectedUpload, onDragStart?: () => void) {
  const [dragging, setDragging] = useState(false)
  return {
    dragging,
    props: {
      onDragOver(event: DragEvent) {
        event.preventDefault()
        if (upload.busy || !event.dataTransfer.types.includes("Files")) return
        setDragging(true)
        onDragStart?.()
      },
      onDragLeave(event: DragEvent) {
        if (!event.currentTarget.contains(event.relatedTarget as Node | null)) setDragging(false)
      },
      onDrop(event: DragEvent) {
        event.preventDefault()
        setDragging(false)
        if (!upload.busy) void upload.start([...event.dataTransfer.files])
      },
    },
  }
}

/** The box that takes the files and then shows their protection. */
export function DropArea({
  upload,
  dragging,
  children,
  ref,
}: {
  upload: ProtectedUpload
  dragging: boolean
  /** In the place of the invitation, such as the demo. */
  children?: ReactNode
  ref?: Ref<HTMLDivElement>
}) {
  const { busy, progress, step, error } = upload
  const input = useRef<HTMLInputElement>(null)

  return (
    <div>
      <div
        ref={ref}
        className={cn(
          // Room for the animation, so nothing on the page moves when it starts.
          "relative flex min-h-76 flex-col items-center justify-center border border-dashed px-4 py-5 transition-all duration-300 has-[:focus-visible]:border-foreground has-[:focus-visible]:ring-3 has-[:focus-visible]:ring-ring/50 sm:min-h-60 sm:px-6",
          dragging
            ? "scale-[1.01] border-foreground bg-muted/30"
            : "border-border hover:border-foreground/50"
        )}
      >
        {/* On top of everything, so the whole box opens the file picker. */}
        <label className={cn("absolute inset-0 z-10", busy ? "cursor-wait" : "cursor-pointer")}>
          <span className="sr-only">Selecionar arquivos CSV, XLSX ou JSON</span>
          <input
            ref={input}
            type="file"
            multiple
            accept=".csv,.tsv,.txt,.xlsx,.json"
            className="sr-only"
            disabled={busy}
            onChange={(event) => {
              const files = [...(event.target.files ?? [])]
              // Empty again, so the same file can be picked after an error.
              event.target.value = ""
              void upload.start(files)
            }}
          />
        </label>
        {progress ? (
          <>
            <ProtectionStage key={upload.run} progress={progress} onStep={upload.onStep} />
            <p className="mt-2 min-h-4 text-center font-mono text-[10px] uppercase leading-4 tracking-widest text-muted-foreground">
              {step === "done" ? "Enviando só os dados mascarados" : null}
            </p>
          </>
        ) : dragging ? (
          <p className="text-sm">Solte para começar</p>
        ) : (
          (children ?? (
            <div className="text-center">
              <p className="text-sm">Arraste CSV, XLSX ou JSON</p>
              <p className="mt-1 font-mono text-[10px] uppercase tracking-widest text-muted-foreground">
                um ou vários · ou clique para selecionar
              </p>
            </div>
          ))
        )}
      </div>
      {error ? (
        isCreditsNotice(error) ? (
          <CreditsAlert className="mt-3">{error}</CreditsAlert>
        ) : (
          <p role="alert" className="mt-3 text-center text-sm text-destructive">
            {error}
          </p>
        )
      ) : null}
    </div>
  )
}
