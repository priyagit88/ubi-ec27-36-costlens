import type { BudgetStatus } from '../../api'
import { money, percent } from '../../format'

// Budget status = reserved status colours, ALWAYS with an icon shape + a word (never colour alone).
// The meter fill follows the dataviz meter rule: accent -> warning -> critical, on a neutral track
// (decisions.md D-041).
const STATUS: Record<BudgetStatus, { label: string; fill: string; icon: string }> = {
  on_track: { label: 'On track', fill: 'var(--color-series-1)', icon: 'check' },
  at_risk: { label: 'At risk', fill: 'var(--color-warn)', icon: 'triangle' },
  over: { label: 'Over budget', fill: 'var(--color-critical)', icon: 'diamond' },
}

function StatusIcon({ status }: { status: BudgetStatus }) {
  const { fill, icon } = STATUS[status]
  return (
    <svg width="12" height="12" viewBox="0 0 12 12" aria-hidden="true">
      {icon === 'check' && (
        <>
          <circle cx="6" cy="6" r="6" fill={fill} />
          <path d="M3.2 6.2 L5.2 8.1 L8.8 4.2" stroke="var(--color-cotton)" strokeWidth="1.6" fill="none" />
        </>
      )}
      {icon === 'triangle' && <path d="M6 1 L11.5 11 L0.5 11 Z" fill={fill} />}
      {icon === 'diamond' && <path d="M6 0 L12 6 L6 12 L0 6 Z" fill={fill} />}
    </svg>
  )
}

export function BudgetStatusBadge({ status }: { status: BudgetStatus }) {
  return (
    <span className="mark">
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
    <div className="legend">
      <span>
        <i className="key" /> Actual so far
      </span>
      {showForecast && (
        <span>
          <i className="key key--forecast" /> Forecast for the rest of the month
        </span>
      )}
      <span>
        <i className="key key--budget" /> Budget
      </span>
      <span>Colour and icon show the status</span>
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
    <ul className="meters">
      {rows.map((r) => {
        const s = STATUS[r.status]
        const projected = Math.max(0, r.forecast - r.actual)
        const summary = `${r.label}: actual ${money(r.actual)}, forecast ${money(r.forecast)} of ${money(r.budget)} budget`
        return (
          <li key={r.key} title={summary} className="meter">
            <span className="strong">{r.label}</span>
            <div role="img" aria-label={summary} className="meter__track">
              <div className="meter__fill" style={{ width: `${width(r.actual + projected, r.budget)}%` }}>
                {r.actual > 0 && (
                  <div className="meter__part" style={{ backgroundColor: s.fill, flexGrow: r.actual }} />
                )}
                {projected > 0 && (
                  <div className="meter__part" style={{ backgroundColor: s.fill, opacity: 0.45, flexGrow: projected }} />
                )}
              </div>
              <div className="meter__budget" style={{ left: `${100 / scaleMax}%` }} aria-hidden="true" />
            </div>
            <span className="meter__figures">
              <span className="strong">{money(r.forecast)}</span> <span className="muted">of {money(r.budget)}</span>
            </span>
            <span className="meter__pct muted">{r.budget > 0 && percent(r.forecast / r.budget)}</span>
            <BudgetStatusBadge status={r.status} />
          </li>
        )
      })}
    </ul>
  )
}
