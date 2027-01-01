"use client"

import { useEffect } from "react"

import { INTRO_MS, markIntroSeen } from "@/lib/motion"

/**
 * The plain background behind the wordmark while the intro plays.
 * The animation is CSS only: it comes in the server HTML, so the page never shows before it, and
 * a new render cannot start it again. Here we only remember that it was seen.
 */
export function DropIntroOverlay() {
  useEffect(() => {
    const id = window.setTimeout(markIntroSeen, INTRO_MS)
    return () => window.clearTimeout(id)
  }, [])

  return <div aria-hidden className="drop-intro-veil" />
}
