"use client"

import Link from "next/link"
import { useRouter } from "next/navigation"
import { useEffect, useRef, useState } from "react"
import { FileDown, FileText, Send, ShieldCheck } from "lucide-react"

import { useAuth } from "@/components/auth-provider"
import { DropIntroOverlay } from "@/components/drop-intro-overlay"
import { DropLogoMark } from "@/components/drop-logo-mark"
import { DEMO_END, DEMO_START } from "@/components/protection/demo"
import { DropArea, useFileDrop } from "@/components/protection/drop-area"
import { ProtectionStage, type ProtectionStep } from "@/components/protection/protection-stage"
import { SampleDialog } from "@/components/sample-dialog"
import { SiteHeader } from "@/components/site-header"
import { useProtectedUpload } from "@/hooks/use-protected-upload"
import type { ProtectionProgress } from "@/lib/contracts"
import { prefersReducedMotion } from "@/lib/motion"
import { loadSample, SAMPLES, type Sample } from "@/lib/samples"
import { cn } from "@/lib/utils"

const FLOW = [
  { label: "Soltar", Icon: FileDown },
  { label: "Proteger", Icon: ShieldCheck },
  { label: "Ler", Icon: FileText },
  { label: "Entregar", Icon: Send },
]

/** Which part of the flow a step of the protection belongs to. The report is next when it ends. */
const PART: Record<ProtectionStep, number> = {
  reading: 0,
  searching: 1,
  found: 1,
  protected: 1,
  done: 2,
}

export default function HomePage() {
  const router = useRouter()
  const { isAuthenticated, loading: authLoading } = useAuth()
  const upload = useProtectedUpload()
  const [samplesOpen, setSamplesOpen] = useState(false)
  const [demoRun, setDemoRun] = useState(0)
  const [demoStep, setDemoStep] = useState<ProtectionStep>("reading")
  const dropRef = useRef<HTMLDivElement>(null)
  const drop = useFileDrop(upload, () => setDemoRun(0))

  const demoOn = demoRun > 0 && !upload.busy
  const active = upload.busy
    ? PART[upload.step]
    : demoOn && demoStep !== "done"
      ? PART[demoStep]
      : null

  useEffect(() => {
    if (!authLoading && isAuthenticated) {
      router.replace("/dashboard")
    }
  }, [authLoading, isAuthenticated, router])

  function showDropArea() {
    dropRef.current?.scrollIntoView({
      block: "nearest",
      behavior: prefersReducedMotion() ? "auto" : "smooth",
    })
  }

  function startDemo() {
    upload.setError("")
    setDemoStep("reading")
    setDemoRun((n) => n + 1)
    showDropArea()
  }

  async function trySample(sample: Sample) {
    setSamplesOpen(false)
    showDropArea()
    try {
      await upload.start(await loadSample(sample))
    } catch {
      upload.setError("Não foi possível carregar o exemplo.")
    }
  }

  return (
    <div className="min-h-svh" {...drop.props}>
      <DropIntroOverlay />
      <SiteHeader />

      <main className="mx-auto flex max-w-2xl flex-col px-5 pb-16 pt-10">
        <div className="text-center">
          <h1 className="font-bebas text-7xl md:text-8xl">
            <DropLogoMark intro />
          </h1>
          <p className="mt-2 text-sm text-muted-foreground">Dados limpos, Insights claros.</p>
          <p className="mt-1 text-balance text-sm">
            Os nomes que o Drop reconhece ficam no seu computador.{" "}
            <button
              type="button"
              disabled={upload.busy}
              onClick={startDemo}
              className="inline-block py-1 text-muted-foreground underline decoration-border underline-offset-4 outline-none transition-colors hover:text-foreground hover:decoration-foreground focus-visible:ring-3 focus-visible:ring-ring/50 disabled:opacity-50"
            >
              Ver como funciona
            </button>
          </p>
        </div>

        <ol className="mt-8 grid grid-cols-4 gap-2 border-y border-border py-5">
          {FLOW.map(({ label, Icon }, i) => (
            <li
              key={label}
              className={cn(
                "flex flex-col items-center gap-2 transition-opacity duration-300",
                active !== null && i !== active && "opacity-35"
              )}
            >
              <Icon className="size-4 text-foreground" strokeWidth={1.5} aria-hidden />
              <span className="font-mono text-[10px] uppercase tracking-widest text-muted-foreground">
                {label}
              </span>
            </li>
          ))}
        </ol>

        <div className="mt-8">
          <DropArea ref={dropRef} upload={upload} dragging={drop.dragging}>
            {demoOn ? (
              <ProtectionDemo key={demoRun} step={demoStep} onStep={setDemoStep} />
            ) : undefined}
          </DropArea>
        </div>

        <button
          type="button"
          disabled={upload.busy}
          onClick={() => setSamplesOpen(true)}
          className="mt-5 w-full border border-dashed border-border py-3 text-sm text-muted-foreground transition-colors hover:border-foreground hover:text-foreground disabled:opacity-50"
        >
          Testar com um exemplo →
        </button>

        <p className="mt-8 text-center font-mono text-[10px] uppercase tracking-widest text-muted-foreground">
          Anônimo · 24h ·{" "}
          <Link href="/login" className="underline hover:text-foreground">
            entrar para salvar
          </Link>
        </p>
        <p className="mt-3 text-center text-sm text-muted-foreground">
          <Link
            href="/resultados"
            className="inline-block py-1 underline decoration-border underline-offset-4 outline-none transition-colors hover:text-foreground hover:decoration-foreground focus-visible:ring-3 focus-visible:ring-ring/50"
          >
            O que o Drop acha, inventa e erra
          </Link>
        </p>
      </main>

      <SampleDialog
        open={samplesOpen}
        onClose={() => setSamplesOpen(false)}
        samples={SAMPLES}
        onSelect={(sample) => void trySample(sample)}
        disabled={upload.busy}
      />
    </div>
  )
}

/** The same stage a real file will use, fed with made-up people. */
function ProtectionDemo({
  step,
  onStep,
}: {
  step: ProtectionStep
  onStep: (step: ProtectionStep) => void
}) {
  const [progress, setProgress] = useState<ProtectionProgress>(DEMO_START)

  useEffect(() => {
    const id = window.setTimeout(() => setProgress(DEMO_END), 0)
    return () => window.clearTimeout(id)
  }, [])

  return (
    <>
      <ProtectionStage progress={progress} onStep={onStep} />
      <p className="mt-2 min-h-8 text-center font-mono text-[10px] uppercase leading-4 tracking-widest text-muted-foreground">
        Exemplo com dados inventados
        {step === "done" ? <span className="block">Agora arraste os seus</span> : null}
      </p>
    </>
  )
}
