import type { AnomalyStatus, Severity } from '../../api'

// Severity uses the reserved status colours (warning / serious / critical) and ALWAYS comes with a
// different icon shape + a word, so it never depends on colour alone (dataviz rules, decisions.md D-040).
const SEVERITY: Record<Severity, { label: string; color: string; shape: string }> = {
  medium: { label: 'Medium', color: '#fbb315', shape: 'circle' },
  high: { label: 'High', color: '#f18a59', shape: 'triangle' },
  critical: { label: 'Critical', color: '#dc3c3d', shape: 'diamond' },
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
    <span className="inline-flex items-center gap-1.5 text-sm text-slate-800">
      <SeverityIcon shape={s.shape} color={s.color} />
      {s.label}
    </span>
  )
}

const STATUS: Record<AnomalyStatus, { label: string; className: string }> = {
  open: { label: 'Open', className: 'border-slate-300 bg-white text-slate-700' },
  acknowledged: { label: 'Acknowledged', className: 'border-sky-200 bg-sky-50 text-sky-800' },
  resolved: { label: 'Resolved', className: 'border-slate-200 bg-slate-100 text-slate-500' },
}

export function StatusBadge({ status }: { status: AnomalyStatus }) {
  const s = STATUS[status]
  return <span className={`rounded-full border px-2.5 py-0.5 text-xs font-medium ${s.className}`}>{s.label}</span>
}
