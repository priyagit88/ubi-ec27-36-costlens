import type { DqStatus, RunStatus, StageStatus } from '../../api'

// Status = reserved status colours, ALWAYS with an icon shape + a word, never colour alone
// (good ✓, warning ▲, critical ◆; neutral grey for skipped / running; colours in tokens.css).
type Look = { label: string; color: string; icon: 'check' | 'triangle' | 'diamond' | 'ring' | 'dot' }

const DQ: Record<DqStatus, Look> = {
  pass: { label: 'Pass', color: 'var(--color-ok)', icon: 'check' },
  warn: { label: 'Warning', color: 'var(--color-warn)', icon: 'triangle' },
  fail: { label: 'Fail', color: 'var(--color-critical)', icon: 'diamond' },
}

const RUN: Record<RunStatus | StageStatus, Look> = {
  succeeded: { label: 'Succeeded', color: 'var(--color-ok)', icon: 'check' },
  failed: { label: 'Failed', color: 'var(--color-critical)', icon: 'diamond' },
  skipped: { label: 'Skipped', color: 'var(--color-rule-2)', icon: 'ring' },
  running: { label: 'Running', color: 'var(--color-muted)', icon: 'dot' },
}

function Icon({ look }: { look: Look }) {
  const { color, icon } = look
  return (
    <svg width="12" height="12" viewBox="0 0 12 12" aria-hidden="true">
      {icon === 'check' && (
        <>
          <circle cx="6" cy="6" r="6" fill={color} />
          <path d="M3.2 6.2 L5.2 8.1 L8.8 4.2" stroke="var(--color-cotton)" strokeWidth="1.6" fill="none" />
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
    <span className="mark">
      <Icon look={look} />
      {look.label}
    </span>
  )
}

export const DqStatusBadge = ({ status }: { status: DqStatus }) => <Badge look={DQ[status]} />
export const RunStatusBadge = ({ status }: { status: RunStatus | StageStatus }) => <Badge look={RUN[status]} />
