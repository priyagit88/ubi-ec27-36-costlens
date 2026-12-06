import type { PipelineRun, SummaryValue } from '../../api'
import { SINGLE_SERIES } from '../charts/chartTheme'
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
    <div className="space-y-3">
      {run.error && (
        <p role="alert" className="rounded-lg border border-red-200 bg-red-50 p-3 font-mono text-xs text-red-800">
          {run.error}
        </p>
      )}
      <ul className="divide-y divide-slate-100">
        {run.stages.map((s) => {
          const summary = Object.entries(s.summary).map(([k, v]) => `${k}: ${describe(v)}`).join(' · ')
          return (
            <li key={s.name} className="grid gap-x-4 gap-y-1 py-2 text-sm sm:grid-cols-[6.5rem_7.5rem_minmax(0,1fr)]">
              <span className="font-medium text-slate-800">{s.name}</span>
              <RunStatusBadge status={s.status} />
              <div className="min-w-0">
                <div className="flex items-center gap-2">
                  <div className="h-2 flex-1 rounded-full bg-slate-100" aria-hidden="true">
                    <div className="h-2 rounded-full"
                      style={{ width: `${(s.seconds / longest) * 100}%`, backgroundColor: SINGLE_SERIES }} />
                  </div>
                  <span className="w-14 text-right tabular-nums text-slate-600">{s.seconds.toFixed(1)} s</span>
                </div>
                {summary && <p className="mt-1 break-words text-xs text-slate-500">{summary}</p>}
              </div>
            </li>
          )
        })}
      </ul>
    </div>
  )
}
