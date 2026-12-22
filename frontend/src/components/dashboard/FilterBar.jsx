import { providerName, teamName } from '../../format'
import { FilterSelect } from '../lists/ListControls'
import { DateRangePicker } from '../ui/DateRangePicker'
import { Segmented } from '../ui/Segmented'

// One filter row above all charts; every change updates the page URL (so a view can be refreshed/shared).
export function FilterBar({ filters, options, showTeam, onChange, onRange, onReset }) {
  const measure = filters.measure ?? 'billed'
  const hasFilters = Object.keys(filters).length > 0
  return (
    <div className="toolbar toolbar--pills">
      <div className="toolbar__scroll">
        <DateRangePicker
          start={filters.start ?? ''}
          end={filters.end ?? ''}
          min={options.first_day ?? undefined}
          max={options.last_day ?? undefined}
          onChange={onRange}
        />
        <FilterSelect
          label="Provider"
          value={filters.provider}
          options={options.providers}
          format={providerName}
          onChange={(v) => onChange('provider', v)}
        />
        {showTeam && (
          <FilterSelect
            label="Team"
            value={filters.team}
            options={options.teams}
            format={teamName}
            onChange={(v) => onChange('team', v)}
          />
        )}
        <FilterSelect
          label="Environment"
          value={filters.environment}
          options={options.environments}
          onChange={(v) => onChange('environment', v)}
        />
        <FilterSelect
          label="Category"
          value={filters.service_category}
          options={options.service_categories}
          onChange={(v) => onChange('service_category', v)}
        />

      </div>
      <span className="toolbar__end">
        {hasFilters && (
          <button type="button" onClick={onReset} className="link">
            Reset
          </button>
        )}
        <Segmented
          label="Cost measure"
          value={measure}
          options={[{ value: 'billed', label: 'Billed' }, { value: 'effective', label: 'Effective' }]}
          onChange={(m) => onChange('measure', m === 'billed' ? '' : m)}
        />
      </span>
    </div>
  )
}
