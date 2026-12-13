import type { AnomalyStatus, Severity } from '../../api'

// Severity uses the reserved status colours (warning / serious / critical) and ALWAYS comes with a
// different icon shape + a word, so it never depends on colour alone (dataviz rules, decisions.md D-040).
const SEVERITY: Record<Severity, { label: string; color: string; shape: string }> = {
  medium: { label: 'Medium', color: 'var(--color-warn)', shape: 'circle' },
  high: { label: 'High', color: 'var(--color-serious)', shape: 'triangle' },
  critical: { label: 'Critical', color: 'var(--color-critical)', shape: 'diamond' },
}

function SeverityIcon({ shape, color }: { shape: string; color: string }) {
  return (
    <svg width="12" height="12" viewBox="0 0 12 12" aria-hidden="true">
      {shape === 'circle' && <circle cx="6" cy="6" r="5" fill={color} />}
      {shape === 'triangle' && <path d="M6 1 L11 11 L1 11 Z" fill={color} />}
      {shape === 'diamond' && <path d="M6 0 L12 6 L6 12 L0 6 Z" fill={color} />}
    </svg>
  )
}

export function SeverityBadge({ severity }: { severity: Severity }) {
  const s = SEVERITY[severity]
  return (
    <span className="mark">
      <SeverityIcon shape={s.shape} color={s.color} />
      {s.label}
    </span>
  )
}

const STATUS: Record<AnomalyStatus, string> = {
  open: 'Open',
  acknowledged: 'Acknowledged',
  resolved: 'Resolved',
}

export function StatusBadge({ status }: { status: AnomalyStatus }) {
  return <span className={`status--${status}`}>{STATUS[status]}</span>
}
