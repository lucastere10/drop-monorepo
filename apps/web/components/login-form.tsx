"use client"

import Link from "next/link"
import { useSearchParams } from "next/navigation"
import { Suspense, useEffect, useId, useRef, useState, type RefObject } from "react"

import { Button } from "@/components/ui/button"
import { cn } from "@/lib/utils"

const SHELL =
  "mx-auto flex min-h-svh w-full max-w-md flex-col px-6 pt-[max(4rem,env(safe-area-inset-top))] pb-16 sm:pt-24 md:pt-28"

const ACTION = "h-auto min-h-11 w-full whitespace-normal px-3 py-2.5"
const PENDING_EMAIL_KEY = "drop_login_pending_email"

const FIELD =
  "w-full min-h-11 border bg-background px-3 text-base outline-none focus-visible:border-foreground focus-visible:ring-3 focus-visible:ring-ring/50"

function rememberNext(next: string) {
  if (typeof window === "undefined") return
  sessionStorage.setItem("drop_auth_next", next.startsWith("/") ? next : "/")
}

function readableMessage(message: unknown, fallback: string) {
  if (typeof message !== "string") return fallback
  const text = message.trim()
  if (!text || text === "Falha ao enviar link.") {
    return fallback
  }
  return text
}

function LoginBrand() {
  return (
    <header className="animate-fade-up">
      <h1>
        <Link
          href="/"
          className="font-bebas inline-block text-6xl leading-none tracking-[0.04em] outline-none focus-visible:ring-3 focus-visible:ring-ring/50"
        >
          DRO/P
        </Link>
      </h1>
      <p className="mt-3 text-sm text-muted-foreground">Revele o que importa.</p>
      <p className="mt-3 font-mono text-[10px] uppercase leading-relaxed tracking-widest text-muted-foreground">
        Sem senha. O link abre o chat e os insights.
      </p>
    </header>
  )
}

function FieldError({ id, children }: Readonly<{ id: string; children: string }>) {
  return (
    <p id={id} role="alert" className="text-sm text-destructive">
      {children}
    </p>
  )
}

type LoginSuccessProps = Readonly<{
  email: string
  error: string
  devVerifyUrl: string
  loading: boolean
  statusRef: RefObject<HTMLOutputElement | null>
  onResend: () => void
  onEdit: () => void
}>

function LoginSuccess({
  email,
  error,
  devVerifyUrl,
  loading,
  statusRef,
  onResend,
  onEdit,
}: LoginSuccessProps) {
  return (
    <output ref={statusRef} tabIndex={-1} className="mt-8 flex flex-col gap-4 outline-none">
      <p className="text-sm">
        Enviamos um link de acesso para <span className="break-all">{email}</span>.
      </p>
      <p className="text-sm text-muted-foreground">
        Abra esse e-mail para entrar. Se não aparecer, olhe o spam.
      </p>
      {error ? <FieldError id="login-resend-error">{error}</FieldError> : null}
      {devVerifyUrl ? (
        <p className="text-sm text-muted-foreground">
          Ambiente local —{" "}
          <Link href={devVerifyUrl} className="underline underline-offset-4">
            abrir o link de acesso
          </Link>
        </p>
      ) : null}
      <Button type="button" className={ACTION} disabled={loading} onClick={onResend}>
        {loading ? "Enviando…" : "Reenviar link"}
      </Button>
      <Button type="button" variant="ghost" className={ACTION} disabled={loading} onClick={onEdit}>
        Corrigir e-mail
      </Button>
    </output>
  )
}

type LoginFieldsProps = Readonly<{
  email: string
  error: string
  loading: boolean
  emailRef: RefObject<HTMLInputElement | null>
  onEmail: (value: string) => void
  onSubmit: () => void
}>

function LoginFields({ email, error, loading, emailRef, onEmail, onSubmit }: LoginFieldsProps) {
  const emailId = useId()
  const errorId = useId()
  return (
    <form
      onSubmit={(e) => {
        e.preventDefault()
        onSubmit()
      }}
      className="mt-8 flex flex-col gap-4"
    >
      <label htmlFor={emailId} className="flex flex-col gap-2 text-sm">
        <span>E-mail</span>
        <input
          ref={emailRef}
          id={emailId}
          name="email"
          type="email"
          inputMode="email"
          autoComplete="email"
          autoCapitalize="none"
          autoCorrect="off"
          spellCheck={false}
          required
          value={email}
          aria-invalid={error ? true : undefined}
          aria-describedby={error ? errorId : undefined}
          onChange={(e) => onEmail(e.target.value)}
          className={cn(FIELD, error ? "border-destructive" : "border-border")}
        />
      </label>
      {error ? <FieldError id={errorId}>{error}</FieldError> : null}
      <Button type="submit" className={ACTION} disabled={loading}>
        {loading ? "Enviando…" : "Enviar link de acesso"}
      </Button>
    </form>
  )
}

function LoginFormInner() {
  const search = useSearchParams()
  const next = search.get("next") || "/dashboard"
  const emailRef = useRef<HTMLInputElement>(null)
  const statusRef = useRef<HTMLOutputElement>(null)
  const [email, setEmail] = useState("")
  const [sent, setSent] = useState(false)
  const [devVerifyUrl, setDevVerifyUrl] = useState("")
  const [error, setError] = useState("")
  const [loading, setLoading] = useState(false)

  useEffect(() => {
    const saved = sessionStorage.getItem(PENDING_EMAIL_KEY)
    if (!saved) return
    setEmail(saved)
    setSent(true)
  }, [])

  useEffect(() => {
    if (sent) statusRef.current?.focus()
  }, [sent])

  async function sendLink() {
    setLoading(true)
    setError("")
    rememberNext(next)
    try {
      const res = await fetch("/api/auth/magic-link", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ email }),
      })
      const data = res.status === 204 ? {} : await res.json().catch(() => ({}))
      if (!res.ok && res.status !== 204) {
        setError(
          readableMessage(data.message, "Não foi possível enviar o link. Confira o e-mail e tente de novo."),
        )
        return
      }
      if (typeof data.dev_verify_url === "string") setDevVerifyUrl(data.dev_verify_url)
      sessionStorage.setItem(PENDING_EMAIL_KEY, email)
      setSent(true)
    } catch {
      setError("Sem conexão. Verifique a rede e tente de novo.")
    } finally {
      setLoading(false)
    }
  }

  function editEmail() {
    sessionStorage.removeItem(PENDING_EMAIL_KEY)
    setSent(false)
    setError("")
    requestAnimationFrame(() => emailRef.current?.focus())
  }

  return (
    <div className={SHELL}>
      <LoginBrand />
      {sent ? (
        <LoginSuccess
          email={email}
          error={error}
          devVerifyUrl={devVerifyUrl}
          loading={loading}
          statusRef={statusRef}
          onResend={() => void sendLink()}
          onEdit={editEmail}
        />
      ) : (
        <LoginFields
          email={email}
          error={error}
          loading={loading}
          emailRef={emailRef}
          onEmail={setEmail}
          onSubmit={() => void sendLink()}
        />
      )}
    </div>
  )
}

function LoginFallback() {
  return (
    <div className={SHELL}>
      <LoginBrand />
    </div>
  )
}

export function LoginForm() {
  return (
    <Suspense fallback={<LoginFallback />}>
      <LoginFormInner />
    </Suspense>
  )
}
