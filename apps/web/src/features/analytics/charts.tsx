/** Shared chart pieces. Colour policy: one accent hue (primary) for magnitude; status colours only for mastery state. */
export const AXIS = { fontSize: 11, fill: 'var(--muted-foreground)' }
export const GRID = 'var(--border)'
export const STATUS_COLOR: Record<string, string> = { unassessed: 'var(--border-strong)', weak: 'var(--danger)', developing: 'var(--warning)', strong: 'var(--success)' }

interface TipProps { active?: boolean; payload?: { payload: Record<string, number | string> }[]; label?: string }

export function ActivityTooltip({ active, payload }: TipProps) {
  if (!active || !payload?.length) return null
  const p = payload[0].payload as Record<string, number | string>
  return (
    <div className="rounded-lg border border-border bg-surface px-3 py-2 text-xs shadow-lg">
      <p className="mb-1 font-medium">{new Date(p.date + 'T00:00').toLocaleDateString(undefined, { weekday: 'short', month: 'short', day: 'numeric' })}</p>
      <p className="text-muted-foreground">{p.reviews} card reviews · {p.questions} exam answers</p>
      <p className="text-muted-foreground">{p.tutor} tutor questions · {p.sessions} sessions done</p>
    </div>
  )
}

export function SimpleTooltip({ active, payload, format }: TipProps & { format: (p: Record<string, number | string>) => React.ReactNode }) {
  if (!active || !payload?.length) return null
  return <div className="rounded-lg border border-border bg-surface px-3 py-2 text-xs shadow-lg">{format(payload[0].payload)}</div>
}
