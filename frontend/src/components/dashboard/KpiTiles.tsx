import type { CostSummary } from '../../api'
import { money, shortDate } from '../../format'

function Tile({ label, value, note }: { label: string; value: string; note?: string }) {
  return (
    <div className="rounded-xl border border-slate-200 bg-white p-5 shadow-sm">
      <p className="text-sm text-slate-500">{label}</p>
      <p className="mt-1 text-2xl font-semibold text-slate-900">{value}</p>
      {note && <p className="mt-1 text-xs text-slate-500">{note}</p>}
    </div>
  )
}

// One hero number (total cost) plus three supporting tiles.
export function KpiTiles({ summary }: { summary: CostSummary }) {
  const measureLabel = summary.measure === 'billed' ? 'Billed cost' : 'Effective cost (after discounts)'
  const range =
    summary.first_day && summary.last_day
      ? `${shortDate(summary.first_day)} – ${shortDate(summary.last_day)} · ${summary.days} days`
      : 'No data in this range'

  return (
    <div className="grid gap-4 lg:grid-cols-4">
      <div className="rounded-xl border border-slate-200 bg-white p-5 shadow-sm lg:col-span-1">
        <p className="text-sm text-slate-500">{measureLabel}</p>
        <p className="mt-1 text-5xl font-semibold tracking-tight text-slate-900">{money(summary.total_cost)}</p>
        <p className="mt-2 text-xs text-slate-500">{range}</p>
      </div>
      <Tile label="Daily average" value={money(summary.daily_average)} note="Total ÷ days with costs" />
      <Tile
        label="Discount savings"
        value={money(summary.discount_savings)}
        note={`Billed ${money(summary.billed_cost)} − effective ${money(summary.effective_cost)}`}
      />
      <Tile label="Teams · services" value={`${summary.teams} · ${summary.services}`} note="With costs in this view" />
    </div>
  )
}
