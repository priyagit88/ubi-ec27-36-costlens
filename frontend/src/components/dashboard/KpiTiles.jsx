import { money, shortDate } from '../../format'
import { NumberTicker } from '../ui/NumberTicker'

// Daily API items (day x provider) -> one total per day, oldest first.
function dailyTotals(items = []) {
  const byDay = new Map()
  for (const item of items) byDay.set(item.key, (byDay.get(item.key) ?? 0) + Number(item.cost))
  return [...byDay.entries()].sort(([a], [b]) => a.localeCompare(b)).map(([, cost]) => cost)
}

// Last 7 days against the 7 before them, as a percentage. Null when there isn't two weeks of data.
function weekTrend(totals) {
  if (totals.length < 14) return null
  const sum = (xs) => xs.reduce((a, b) => a + b, 0)
  const last = sum(totals.slice(-7))
  const before = sum(totals.slice(-14, -7))
  return before > 0 ? ((last - before) / before) * 100 : null
}

// 7-day rolling mean, so the weekday/weekend pattern doesn't turn the sparkline into a saw.
function rolling(values, n) {
  if (values.length < n) return values
  return values.slice(n - 1).map((_, i) => values.slice(i, i + n).reduce((a, b) => a + b, 0) / n)
}

function Sparkline({ values }) {
  if (values.length < 2) return null
  const w = 320
  const h = 64
  const max = Math.max(...values)
  const min = Math.min(...values)
  const span = max - min || 1
  const pts = values.map((v, i) => [(i / (values.length - 1)) * w, h - 4 - ((v - min) / span) * (h - 8)])
  const line = pts.map(([x, y], i) => `${i ? 'L' : 'M'}${x.toFixed(1)},${y.toFixed(1)}`).join(' ')
  return (
    <svg className="hero__spark" viewBox={`0 0 ${w} ${h}`} preserveAspectRatio="none" aria-hidden="true">
      <defs>
        <linearGradient id="spark-fill" x1="0" y1="0" x2="0" y2="1">
          <stop offset="0" stopColor="currentColor" stopOpacity="0.14" />
          <stop offset="1" stopColor="currentColor" stopOpacity="0" />
        </linearGradient>
      </defs>
      <path d={`${line} L${w},${h} L0,${h} Z`} fill="url(#spark-fill)" />
      <path d={line} fill="none" stroke="currentColor" strokeWidth="1.6" vectorEffect="non-scaling-stroke" strokeLinejoin="round" />
    </svg>
  )
}

function Fact({ label, value, format = money }) {
  return (
    <div className="fact">
      <dt>{label}</dt>
      <dd className="fact__value">{typeof value === 'number' ? <NumberTicker value={value} format={format} /> : value}</dd>
    </div>
  )
}

// The total first (with a sparkline and the 7-day change), then three supporting figures.
export function KpiTiles({ summary, daily }) {
  const measureLabel = summary.measure === 'billed' ? 'Billed cost' : 'Effective cost (after discounts)'
  const range =
    summary.first_day && summary.last_day
      ? `${shortDate(summary.first_day)} – ${shortDate(summary.last_day)} · ${summary.days} days`
      : 'No data in this range'
  const totals = dailyTotals(daily)
  const trend = weekTrend(totals)

  return (
    <dl className="facts facts--hero">
      <div className="fact hero">
        <dt>{measureLabel}</dt>
        <dd className="hero__value">
          <NumberTicker value={summary.total_cost} format={money} />
        </dd>
        <dd className="hero__meta">
          <span>{range}</span>
          {trend !== null && (
            <span className="hero__trend" title="Last 7 days compared with the 7 days before">
              {trend >= 0 ? '+' : '−'}{Math.abs(trend).toFixed(1)}% vs previous 7 days
            </span>
          )}
        </dd>
        <Sparkline values={rolling(totals, 7)} />
      </div>
      <Fact label="Daily average" value={summary.daily_average} />
      <Fact label="Discount savings" value={summary.discount_savings} />
      <Fact label="Teams · services" value={`${summary.teams} · ${summary.services}`} />
    </dl>
  )
}
