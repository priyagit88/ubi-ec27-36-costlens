import type { PipelineRun, SummaryValue } from '../../api'
import { RunStatusBadge } from './HealthBadges'

// { rows: { aws: 50000, azure: 50000 }, checks: 16 } -> "rows: aws 50,000 · azure 50,000 · checks: 16"
function describe(value: SummaryValue): string {
  if (value === null) return '–'
  if (typeof value === 'number') return value.toLocaleString('en-US')
  if (Array.isArray(value)) return value.map(describe).join(', ')
  if (typeof value === 'object') {
    return Object.entries(value).map(([k, v]) => `${k} ${describe(v)}`).join(' · ')
  }
  return String(value)
}

// One run's stages in pipeline order: status, how long each took (bar in one hue, the order is the
// pipeline's, not ranked), and what it recorded. Stage names are the pipeline's own step names.
export function StageList({ run }: { run: PipelineRun }) {
  const longest = Math.max(...run.stages.map((s) => s.seconds), 0.01)
  return (
    <div>
      {run.error && (
        <p role="alert" className="alert alert--start mono">
          {run.error}
        </p>
      )}
      <ul className="stages">
        {run.stages.map((s) => {
          const summary = Object.entries(s.summary).map(([k, v]) => `${k}: ${describe(v)}`).join(' · ')
          return (
            <li key={s.name}>
              <span className="strong">{s.name}</span>
              <RunStatusBadge status={s.status} />
              <div className="stages__track" aria-hidden="true">
                <div className="stages__bar" style={{ width: `${(s.seconds / longest) * 100}%` }} />
              </div>
              <span className="num">{s.seconds.toFixed(1)} s</span>
              <span className="stages__what muted small">{summary}</span>
            </li>
          )
        })}
      </ul>
    </div>
  )
}
