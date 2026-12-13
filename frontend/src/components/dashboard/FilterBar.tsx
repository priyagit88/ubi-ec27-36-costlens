import type { CostFilters, FilterOptions, Measure } from '../../api'
import { providerName, teamName } from '../../format'

const FIELD = 'input'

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
    <label className="field">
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
    <div className="toolbar">
      <label className="field">
        From
        <input type="date" className={FIELD} value={filters.start ?? ''}
          min={options.first_day ?? undefined} max={filters.end ?? options.last_day ?? undefined}
          onChange={(e) => onChange('start', e.target.value)} />
      </label>
      <label className="field">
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

      <div className="field">
        Cost
        <div className="segmented" role="group" aria-label="Cost measure">
          {(['billed', 'effective'] as const).map((m) => (
            <button key={m} type="button" aria-pressed={measure === m}
              onClick={() => onChange('measure', m === 'billed' ? '' : m)}>
              {m === 'billed' ? 'Billed' : 'Effective'}
            </button>
          ))}
        </div>
      </div>

      <button type="button" onClick={onReset} className="link">
        Reset filters
      </button>
    </div>
  )
}
