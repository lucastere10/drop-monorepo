"use client"

import Link from "next/link"
import { useRouter } from "next/navigation"
import { useEffect, useRef, useState, type DragEvent } from "react"
import {
  FileDown,
  FileSearch,
  FileText,
  Scale,
  ScanSearch,
  Send,
  ShieldCheck,
  Upload,
} from "lucide-react"

import { useAuth } from "@/components/auth-provider"
import { CreditsAlert } from "@/components/credits-alert"
import { DropIntroOverlay } from "@/components/drop-intro-overlay"
import { DropLogoMark } from "@/components/drop-logo-mark"
import { DEMO_END, DEMO_START } from "@/components/protection/demo"
import { ProtectionStage, type ProtectionStep } from "@/components/protection/protection-stage"
import { SampleDialog } from "@/components/sample-dialog"
import { SiteHeader } from "@/components/site-header"
import type { ProtectionProgress } from "@/lib/contracts"
import { isCreditsNotice } from "@/lib/credits"
import { PROTECTION_READY } from "@/lib/features"
import { prefersReducedMotion } from "@/lib/motion"
import { cn } from "@/lib/utils"

const SAMPLES = [
  {
    id: "grade-prediction",
    title: "Predição de Notas",
    file: "/samples/grade-prediction.csv",
    filename: "grade-prediction.csv",
  },
  {
    id: "work-stress",
    title: "Estresse no Trabalho",
    file: "/samples/work-stress.csv",
    filename: "work-stress.csv",
  },
  {
    id: "customer-segmentation",
    title: "Segmentação de Clientes",
    file: "/samples/customer-segmentation.csv",
    filename: "customer-segmentation.csv",
  },
  {
    id: "real-estate",
    title: "Preço de Imóveis",
    file: "/samples/real-estate-pricing.csv",
    filename: "real-estate-pricing.csv",
  },
  {
    id: "health-risk",
    title: "Risco Cardiovascular",
    file: "/samples/health-risk.csv",
    filename: "health-risk.csv",
  },
]

const FLOW = PROTECTION_READY
  ? [
      { label: "Soltar", Icon: FileDown },
      { label: "Proteger", Icon: ShieldCheck },
      { label: "Ler", Icon: FileText },
      { label: "Entregar", Icon: Send },
    ]
  : [
      { label: "Enviar", Icon: Upload },
      { label: "Analisar", Icon: FileSearch },
      { label: "Entender", Icon: ScanSearch },
      { label: "Decidir", Icon: Scale },
    ]

const LOADING_MSGS = [
  "Lendo arquivo…",
  "Limpando colunas…",
  "Perfilando qualidade…",
  "Gerando resumo…",
]

export default function HomePage() {
  const router = useRouter()
  const { isAuthenticated, loading: authLoading } = useAuth()
  const [dragging, setDragging] = useState(false)
  const [error, setError] = useState("")
  const [loading, setLoading] = useState(false)
  const [samplesOpen, setSamplesOpen] = useState(false)
  const [msgIdx, setMsgIdx] = useState(0)
  const [demoRun, setDemoRun] = useState(0)
  const [demoStep, setDemoStep] = useState<ProtectionStep>("reading")
  const dropRef = useRef<HTMLDivElement>(null)

  const demoOn = demoRun > 0 && !loading

  useEffect(() => {
    if (!authLoading && isAuthenticated) {
      router.replace("/dashboard")
    }
  }, [authLoading, isAuthenticated, router])

  useEffect(() => {
    if (!loading) return
    const id = window.setInterval(() => {
      setMsgIdx((i) => (i + 1) % LOADING_MSGS.length)
    }, 1200)
    return () => window.clearInterval(id)
  }, [loading])

  function startDemo() {
    setError("")
    setDemoStep("reading")
    setDemoRun((n) => n + 1)
    dropRef.current?.scrollIntoView({
      block: "nearest",
      behavior: prefersReducedMotion() ? "auto" : "smooth",
    })
  }

  function onDrop(e: DragEvent) {
    e.preventDefault()
    setDragging(false)
    const file = e.dataTransfer.files?.[0]
    if (file && !loading) void upload(file)
  }

  async function upload(file: File) {
    setLoading(true)
    setDemoRun(0)
    setError("")
    setMsgIdx(0)
    setSamplesOpen(false)
    try {
      const form = new FormData()
      form.append("file", file)
      const res = await fetch("/api/analyses", { method: "POST", body: form })
      if (!res.ok) {
        const data = await res.json().catch(() => ({}))
        throw new Error(data.message || "Falha no upload.")
      }
      const data = await res.json()
      router.push(`/analyses/${data.id}`)
    } catch (e) {
      setError(e instanceof Error ? e.message : "Falha no upload.")
      setLoading(false)
    }
  }

  async function loadSample(sample: (typeof SAMPLES)[number]) {
    setLoading(true)
    setError("")
    setMsgIdx(0)
    setSamplesOpen(false)
    try {
      const res = await fetch(sample.file)
      const blob = await res.blob()
      const file = new File([blob], sample.filename, { type: "text/csv" })
      await upload(file)
    } catch {
      setError("Não foi possível carregar o exemplo.")
      setLoading(false)
    }
  }

  return (
    // The whole page takes the file: a drop next to the box would make the browser open it.
    <div
      className="min-h-svh"
      onDragOver={(e) => {
        e.preventDefault()
        if (loading || !e.dataTransfer.types.includes("Files")) return
        setDragging(true)
        setDemoRun(0)
      }}
      onDragLeave={(e) => {
        if (!e.currentTarget.contains(e.relatedTarget as Node | null)) setDragging(false)
      }}
      onDrop={onDrop}
    >
      <DropIntroOverlay />
      <SiteHeader />

      <main className="mx-auto flex max-w-2xl flex-col px-5 pb-16 pt-10">
        <div className="text-center">
          <h1 className="font-bebas text-7xl md:text-8xl">
            <DropLogoMark intro />
          </h1>
          <p className="mt-2 text-sm text-muted-foreground">Dados limpos, Insights claros.</p>
          {PROTECTION_READY ? (
            <p className="mt-1 text-balance text-sm">
              Os nomes que o Drop reconhece ficam no seu computador.{" "}
              <button
                type="button"
                disabled={loading}
                onClick={startDemo}
                className="inline-block py-1 text-muted-foreground underline decoration-border underline-offset-4 outline-none transition-colors hover:text-foreground hover:decoration-foreground focus-visible:ring-3 focus-visible:ring-ring/50 disabled:opacity-50"
              >
                Ver como funciona
              </button>
            </p>
          ) : null}
        </div>

        <ol className="mt-8 grid grid-cols-4 gap-2 border-y border-border py-5">
          {FLOW.map(({ label, Icon }, i) => (
            <li
              key={label}
              className={cn(
                "flex flex-col items-center gap-2 transition-opacity duration-300",
                demoOn && demoStep !== "done" && i !== (demoStep === "reading" ? 0 : 1) && "opacity-35",
              )}
            >
              <Icon className="size-4 text-foreground" strokeWidth={1.5} aria-hidden />
              <span className="font-mono text-[10px] uppercase tracking-widest text-muted-foreground">
                {label}
              </span>
            </li>
          ))}
        </ol>

        <div
          ref={dropRef}
          className={cn(
            "relative mt-8 flex flex-col items-center justify-center border border-dashed transition-all duration-300 has-[:focus-visible]:border-foreground has-[:focus-visible]:ring-3 has-[:focus-visible]:ring-ring/50",
            // Room for the demo, so nothing on the page moves when it starts.
            PROTECTION_READY ? "min-h-76 px-4 py-5 sm:min-h-60 sm:px-6" : "px-6 py-14",
            dragging
              ? "scale-[1.01] border-foreground bg-muted/30"
              : "border-border hover:border-foreground/50",
          )}
        >
          {/* On top of everything, so the whole box opens the file picker. */}
          <label className={cn("absolute inset-0 z-10", loading ? "cursor-wait" : "cursor-pointer")}>
            <span className="sr-only">Selecionar um arquivo CSV, XLSX ou JSON</span>
            <input
              type="file"
              accept=".csv,.xlsx,.xls,.json"
              className="sr-only"
              disabled={loading}
              onChange={(e) => {
                const file = e.target.files?.[0]
                // Empty again, so the same file can be picked after an error.
                e.target.value = ""
                if (file) void upload(file)
              }}
            />
          </label>
          {loading ? (
            <div className="flex flex-col items-center gap-3">
              <div className="size-2 rounded-full bg-foreground animate-drop-pulse" />
              <p role="status" className="font-mono text-xs tracking-wide text-muted-foreground">
                {LOADING_MSGS[msgIdx]}
                <span className="animate-stream-blink">_</span>
              </p>
            </div>
          ) : dragging ? (
            <p className="text-sm">Solte para começar</p>
          ) : demoOn ? (
            <ProtectionDemo key={demoRun} step={demoStep} onStep={setDemoStep} />
          ) : (
            <div className="text-center">
              <p className="text-sm">Arraste CSV, XLSX ou JSON</p>
              <p className="mt-1 font-mono text-[10px] uppercase tracking-widest text-muted-foreground">
                ou clique para selecionar
              </p>
            </div>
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

        <button
          type="button"
          disabled={loading}
          onClick={() => setSamplesOpen(true)}
          className="mt-5 w-full border border-dashed border-border py-3 text-sm text-muted-foreground transition-colors hover:border-foreground hover:text-foreground disabled:opacity-50"
        >
          Testar com um exemplo →
        </button>

        <p className="mt-8 text-center font-mono text-[10px] uppercase tracking-widest text-muted-foreground">
          {isAuthenticated ? (
            "Upload vinculado à sua conta"
          ) : (
            <>
              Anônimo · 24h ·{" "}
              <Link href="/login" className="underline hover:text-foreground">
                entrar para salvar
              </Link>
            </>
          )}
        </p>
      </main>

      <SampleDialog
        open={samplesOpen}
        onClose={() => setSamplesOpen(false)}
        samples={SAMPLES}
        onSelect={(s) => void loadSample(s)}
        disabled={loading}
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
