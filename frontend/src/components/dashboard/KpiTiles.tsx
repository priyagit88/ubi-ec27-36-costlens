import type { CostSummary } from '../../api'
import { money, shortDate } from '../../format'

function Fact({ label, value, note }: { label: string; value: string; note?: string }) {
  return (
    <div className="fact">
      <dt>{label}</dt>
      <dd className="fact__value">{value}</dd>
      {note && <dd className="fact__note">{note}</dd>}
    </div>
  )
}

// Total cost first, then three supporting figures, in one strip.
export function KpiTiles({ summary }: { summary: CostSummary }) {
  const measureLabel = summary.measure === 'billed' ? 'Billed cost' : 'Effective cost (after discounts)'
  const range =
    summary.first_day && summary.last_day
      ? `${shortDate(summary.first_day)} – ${shortDate(summary.last_day)} · ${summary.days} days`
      : 'No data in this range'

  return (
    <dl className="facts">
      <Fact label={measureLabel} value={money(summary.total_cost)} note={range} />
      <Fact label="Daily average" value={money(summary.daily_average)} note="Total ÷ days with costs" />
      <Fact
        label="Discount savings"
        value={money(summary.discount_savings)}
        note={`Billed ${money(summary.billed_cost)} − effective ${money(summary.effective_cost)}`}
      />
      <Fact label="Teams and services" value={`${summary.teams} and ${summary.services}`} note="With costs in this view" />
    </dl>
  )
}
