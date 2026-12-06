import type { DqStatus, RunStatus, StageStatus } from '../../api'

// Status = reserved status colours, ALWAYS with an icon shape + a word, never colour alone
// (good #0aac23 ✓, warning #fbb315 ▲, critical #dc3c3d ◆; neutral grey for skipped / running).
type Look = { label: string; color: string; icon: 'check' | 'triangle' | 'diamond' | 'ring' | 'dot' }

const DQ: Record<DqStatus, Look> = {
  pass: { label: 'Pass', color: '#0aac23', icon: 'check' },
  warn: { label: 'Warning', color: '#fbb315', icon: 'triangle' },
  fail: { label: 'Fail', color: '#dc3c3d', icon: 'diamond' },
}

const RUN: Record<RunStatus | StageStatus, Look> = {
  succeeded: { label: 'Succeeded', color: '#0aac23', icon: 'check' },
  failed: { label: 'Failed', color: '#dc3c3d', icon: 'diamond' },
  skipped: { label: 'Skipped', color: '#94a3b8', icon: 'ring' },
  running: { label: 'Running', color: '#64748b', icon: 'dot' },
}

function Icon({ look }: { look: Look }) {
  const { color, icon } = look
  return (
    <svg width="12" height="12" viewBox="0 0 12 12" aria-hidden="true" className="shrink-0">
      {icon === 'check' && (
        <>
          <circle cx="6" cy="6" r="6" fill={color} />
          <path d="M3.2 6.2 L5.2 8.1 L8.8 4.2" stroke="#fff" strokeWidth="1.6" fill="none" />
        </>
      )}
      {icon === 'triangle' && <path d="M6 1 L11.5 11 L0.5 11 Z" fill={color} />}
      {icon === 'diamond' && <path d="M6 0 L12 6 L6 12 L0 6 Z" fill={color} />}
      {icon === 'ring' && <circle cx="6" cy="6" r="4.5" fill="none" stroke={color} strokeWidth="1.5" />}
      {icon === 'dot' && <circle cx="6" cy="6" r="4" fill={color} />}
    </svg>
  )
}

function Badge({ look }: { look: Look }) {
  return (
    <span className="inline-flex items-center gap-1.5 whitespace-nowrap text-sm text-slate-800">
      <Icon look={look} />
      {look.label}
    </span>
  )
}

export const DqStatusBadge = ({ status }: { status: DqStatus }) => <Badge look={DQ[status]} />
export const RunStatusBadge = ({ status }: { status: RunStatus | StageStatus }) => <Badge look={RUN[status]} />
