"use client"

/** The browser makes the PDF: its print window has "Save as PDF" and uses the A4 rules in globals.css. */
export function PrintButton() {
  return (
    <button
      type="button"
      onClick={() => window.print()}
      className="py-1 text-muted-foreground outline-none hover:text-foreground focus-visible:ring-3 focus-visible:ring-ring/50"
    >
      Salvar em PDF
    </button>
  )
}
