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
