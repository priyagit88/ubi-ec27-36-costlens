import type { BudgetStatus } from '../../api'
import { money, percent } from '../../format'

// Budget status = reserved status colours, ALWAYS with an icon shape + a word (never colour alone).
// The meter fill follows the dataviz meter rule: accent -> warning -> critical, on a lighter track of
// the same hue (decisions.md D-041).
const STATUS: Record<BudgetStatus, { label: string; fill: string; track: string; icon: string }> = {
  on_track: { label: 'On track', fill: '#257de0', track: '#dbe8f8', icon: 'check' },
  at_risk: { label: 'At risk', fill: '#fbb315', track: '#fdf0cf', icon: 'triangle' },
  over: { label: 'Over budget', fill: '#dc3c3d', track: '#f7dada', icon: 'diamond' },
}

function StatusIcon({ status }: { status: BudgetStatus }) {
  const { fill, icon } = STATUS[status]
  return (
    <svg width="12" height="12" viewBox="0 0 12 12" aria-hidden="true" className="shrink-0">
      {icon === 'check' && (
        <>
          <circle cx="6" cy="6" r="6" fill={fill} />
          <path d="M3.2 6.2 L5.2 8.1 L8.8 4.2" stroke="#fff" strokeWidth="1.6" fill="none" />
        </>
      )}
      {icon === 'triangle' && <path d="M6 1 L11.5 11 L0.5 11 Z" fill={fill} />}
      {icon === 'diamond' && <path d="M6 0 L12 6 L6 12 L0 6 Z" fill={fill} />}
    </svg>
  )
}

export function BudgetStatusBadge({ status }: { status: BudgetStatus }) {
  return (
    <span className="inline-flex items-center gap-1.5 whitespace-nowrap text-sm text-slate-800">
      <StatusIcon status={status} />
      {STATUS[status].label}
    </span>
  )
}

export type MeterRow = {
  key: string
  label: string
  budget: number
  actual: number
  forecast: number
  status: BudgetStatus
}

// Legend for the two fill parts + the budget mark (two encodings in one bar -> always a legend).
export function MeterLegend({ showForecast }: { showForecast: boolean }) {
  return (
    <div className="flex flex-wrap items-center gap-x-5 gap-y-1 text-xs text-slate-600">
      <span className="inline-flex items-center gap-1.5">
        <span className="h-2.5 w-4 rounded-sm bg-slate-500" /> Actual so far
      </span>
      {showForecast && (
        <span className="inline-flex items-center gap-1.5">
          <span className="h-2.5 w-4 rounded-sm bg-slate-500 opacity-45" /> Forecast for the rest of the month
        </span>
      )}
      <span className="inline-flex items-center gap-1.5">
        <span className="h-3.5 w-0.5 bg-slate-900" /> Budget
      </span>
      <span className="text-slate-500">Colour and icon show the status</span>
    </div>
  )
}

// A meter list: one row per team (or month) = name, a bar against its own budget, the figures.
// All bars share one scale so they line up; the budget mark sits at 100% of each row's budget.
export function MeterList({ rows }: { rows: MeterRow[] }) {
  const ratios = rows.map((r) => (r.budget ? r.forecast / r.budget : 0))
  const scaleMax = Math.max(1.1, ...ratios) // room past 100% so overspend is visible
  const width = (value: number, budget: number) => (budget ? (value / budget / scaleMax) * 100 : 0)

  return (
    <ul className="divide-y divide-slate-100">
      {rows.map((r) => {
        const s = STATUS[r.status]
        const projected = Math.max(0, r.forecast - r.actual)
        const summary = `${r.label}: actual ${money(r.actual)}, forecast ${money(r.forecast)} of ${money(r.budget)} budget`
        return (
          <li key={r.key} title={summary}
            className="grid gap-x-4 gap-y-1.5 py-3 sm:grid-cols-[9rem_minmax(0,1fr)_17rem] sm:items-center">
            <span className="text-sm font-medium text-slate-800">{r.label}</span>
            <div role="img" aria-label={summary} className="relative h-3 rounded-full"
              style={{ backgroundColor: s.track }}>
              <div className="absolute inset-y-0 left-0 flex gap-0.5"
                style={{ width: `${width(r.actual + projected, r.budget)}%` }}>
                {r.actual > 0 && (
                  <div className="h-full rounded-l-full last:rounded-r-full"
                    style={{ backgroundColor: s.fill, flexGrow: r.actual }} />
                )}
                {projected > 0 && (
                  <div className="h-full rounded-r-full first:rounded-l-full"
                    style={{ backgroundColor: s.fill, opacity: 0.45, flexGrow: projected }} />
                )}
              </div>
              <div className="absolute -inset-y-1 w-0.5 bg-slate-900"
                style={{ left: `${100 / scaleMax}%` }} aria-hidden="true" />
            </div>
            <div className="flex items-center justify-between gap-3 text-sm tabular-nums">
              <span className="text-slate-600">
                <span className="font-semibold text-slate-900">{money(r.forecast)}</span> of {money(r.budget)}
                {r.budget > 0 && <span className="text-slate-500"> · {percent(r.forecast / r.budget)}</span>}
              </span>
              <BudgetStatusBadge status={r.status} />
            </div>
          </li>
        )
      })}
    </ul>
  )
}
