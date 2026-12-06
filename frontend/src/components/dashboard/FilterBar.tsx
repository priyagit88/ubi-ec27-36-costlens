import type { CostFilters, FilterOptions, Measure } from '../../api'
import { providerName, teamName } from '../../format'

const FIELD = 'rounded-lg border border-slate-300 bg-white px-2 py-1.5 text-sm text-slate-800'

function Select({
  label,
  value,
  options,
  format,
  onChange,
}: {
  label: string
  value: string | undefined
  options: string[]
  format?: (v: string) => string
  onChange: (v: string) => void
}) {
  return (
    <label className="flex flex-col gap-1 text-xs font-medium text-slate-500">
      {label}
      <select value={value ?? ''} onChange={(e) => onChange(e.target.value)} className={FIELD}>
        <option value="">All</option>
        {options.map((o) => (
          <option key={o} value={o}>{format ? format(o) : o}</option>
        ))}
      </select>
    </label>
  )
}

// One filter row above all charts; every change updates the page URL (so a view can be refreshed/shared).
export function FilterBar({
  filters,
  options,
  showTeam,
  onChange,
  onReset,
}: {
  filters: CostFilters
  options: FilterOptions
  showTeam: boolean
  onChange: (key: keyof CostFilters, value: string) => void
  onReset: () => void
}) {
  const measure: Measure = filters.measure ?? 'billed'
  return (
    <div className="flex flex-wrap items-end gap-3 rounded-xl border border-slate-200 bg-white p-4 shadow-sm">
      <label className="flex flex-col gap-1 text-xs font-medium text-slate-500">
        From
        <input type="date" className={FIELD} value={filters.start ?? ''}
          min={options.first_day ?? undefined} max={filters.end ?? options.last_day ?? undefined}
          onChange={(e) => onChange('start', e.target.value)} />
      </label>
      <label className="flex flex-col gap-1 text-xs font-medium text-slate-500">
        To
        <input type="date" className={FIELD} value={filters.end ?? ''}
          min={filters.start ?? options.first_day ?? undefined} max={options.last_day ?? undefined}
          onChange={(e) => onChange('end', e.target.value)} />
      </label>
      <Select label="Provider" value={filters.provider} options={options.providers} format={providerName}
        onChange={(v) => onChange('provider', v)} />
      {showTeam && (
        <Select label="Team" value={filters.team} options={options.teams} format={teamName}
          onChange={(v) => onChange('team', v)} />
      )}
      <Select label="Environment" value={filters.environment} options={options.environments}
        onChange={(v) => onChange('environment', v)} />
      <Select label="Category" value={filters.service_category} options={options.service_categories}
        onChange={(v) => onChange('service_category', v)} />

      <div className="flex flex-col gap-1 text-xs font-medium text-slate-500">
        Cost
        <div className="flex overflow-hidden rounded-lg border border-slate-300" role="group" aria-label="Cost measure">
          {(['billed', 'effective'] as const).map((m) => (
            <button key={m} type="button" aria-pressed={measure === m}
              onClick={() => onChange('measure', m === 'billed' ? '' : m)}
              className={`px-3 py-1.5 text-sm ${measure === m ? 'bg-teal-700 text-white' : 'bg-white text-slate-700 hover:bg-slate-100'}`}>
              {m === 'billed' ? 'Billed' : 'Effective'}
            </button>
          ))}
        </div>
      </div>

      <button type="button" onClick={onReset} className="ml-auto text-sm text-teal-700 hover:underline">
        Reset filters
      </button>
    </div>
  )
}
