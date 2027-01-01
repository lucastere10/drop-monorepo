import { cn } from "@/lib/utils"

interface DropLogoMarkProps {
  /** Plays the intro on these same letters (see "Intro" in globals.css). */
  readonly intro?: boolean
  readonly className?: string
}

/** The DRO/P wordmark. Each part is its own box so the intro can move it; the spacing is the same as plain text. */
export function DropLogoMark({ intro = false, className }: DropLogoMarkProps) {
  return (
    <span
      className={cn(
        "font-bebas inline-block whitespace-nowrap tracking-[0.04em]",
        intro && "drop-intro-mark",
        className,
      )}
    >
      <span className="sr-only">DRO/P</span>
      <span aria-hidden>
        <span className="inline-block" data-part="dro">
          DRO
        </span>
        <span className="inline-block" data-part="slash">
          /
        </span>
        <span className="inline-block" data-part="p">
          P
        </span>
      </span>
    </span>
  )
}
