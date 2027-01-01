/** Central motion tokens for Drop web (Phase C). */

export const MOTION = {
  tab: 0.15,
  fade: 0.2,
  typewriterMs: 32,
} as const

/** A little longer than the intro in globals.css (1.5 s), so it is never cut before its last frame. */
export const INTRO_MS = 1600

const INTRO_KEY = "drop-intro-seen"

/** Runs before the first paint, so a visitor who saw the intro goes straight to the page. */
export const INTRO_SCRIPT = `try{if(sessionStorage.getItem("${INTRO_KEY}")==="1")document.documentElement.dataset.intro="seen"}catch{}`

export function markIntroSeen(): void {
  document.documentElement.dataset.intro = "seen"
  try {
    sessionStorage.setItem(INTRO_KEY, "1")
  } catch {
    // Storage blocked: the intro plays again on the next visit.
  }
}

export function prefersReducedMotion(): boolean {
  if (typeof window === "undefined") return false
  return window.matchMedia("(prefers-reduced-motion: reduce)").matches
}

export function overviewTypedKey(analysisId: string): string {
  return `drop:overview-typed:${analysisId}`
}

export function hasOverviewTyped(analysisId: string): boolean {
  if (typeof window === "undefined") return true
  return sessionStorage.getItem(overviewTypedKey(analysisId)) === "1"
}

export function markOverviewTyped(analysisId: string): void {
  if (typeof window === "undefined") return
  sessionStorage.setItem(overviewTypedKey(analysisId), "1")
}

/** Strip light markdown for typewriter plain text. */
export function stripMarkdownLight(text: string): string {
  return text
    .replace(/\[([^\]]+)\]\([^)]+\)/g, "$1")
    .replace(/\*\*/g, "")
    .replace(/__/g, "")
    .replace(/`/g, "")
    .replace(/^#+\s*/gm, "")
    .replace(/\n+/g, " ")
    .trim()
}
