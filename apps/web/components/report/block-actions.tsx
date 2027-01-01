import { ArrowDown, ArrowUp, X, type LucideIcon } from "lucide-react"

/** Move or remove one block. Shown with the pointer or the keyboard on it, always on touch. */
export function BlockActions({
  index,
  count,
  disabled,
  onMove,
  onRemove,
}: {
  index: number
  count: number
  disabled: boolean
  onMove: (to: number) => void
  onRemove: () => void
}) {
  return (
    <div className="flex transition-opacity duration-200 [@media(hover:hover)]:opacity-0 [@media(hover:hover)]:group-hover/section:opacity-100 [@media(hover:hover)]:group-focus-within/section:opacity-100">
      <Action
        label="Mover para cima"
        Icon={ArrowUp}
        disabled={disabled || index === 0}
        onClick={() => onMove(index - 1)}
      />
      <Action
        label="Mover para baixo"
        Icon={ArrowDown}
        disabled={disabled || index === count - 1}
        onClick={() => onMove(index + 1)}
      />
      <Action label="Tirar do relatório" Icon={X} disabled={disabled} onClick={onRemove} />
    </div>
  )
}

function Action({
  label,
  Icon,
  disabled,
  onClick,
}: {
  label: string
  Icon: LucideIcon
  disabled: boolean
  onClick: () => void
}) {
  return (
    <button
      type="button"
      aria-label={label}
      title={label}
      disabled={disabled}
      onClick={onClick}
      className="p-2 text-muted-foreground outline-none transition-colors hover:text-foreground focus-visible:ring-3 focus-visible:ring-ring/50 disabled:opacity-30"
    >
      <Icon className="size-4" strokeWidth={1.5} aria-hidden />
    </button>
  )
}
