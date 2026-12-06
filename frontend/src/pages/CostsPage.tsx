import { useEffect, useMemo, useState } from 'react'
import { useSearchParams } from 'react-router'
import {
  ApiError,
  fetchCosts,
  fetchFilterOptions,
  type CostListFilters,
  type CostPage,
  type CostSort,
  type FilterOptions,
} from '../api'
import { useAuth } from '../auth/AuthContext'
import { AppHeader } from '../components/AppHeader'
import { FIELD, FilterSelect, Pager, SearchBox } from '../components/lists/ListControls'
import { ClearFiltersButton, EmptyState, ErrorBox, Loading } from '../components/PageStates'
import { money, moneyCents, providerName, shortDate, teamName } from '../format'

const FILTER_KEYS = [
  'start', 'end', 'provider', 'team', 'environment', 'service_category', 'service', 'q', 'sort', 'offset',
] as const

const SORTS: Record<CostSort, string> = {
  date_desc: 'Newest first',
  date_asc: 'Oldest first',
  cost_desc: 'Highest cost first',
  cost_asc: 'Lowest cost first',
}

// Costs (Step G.4, decisions.md D-047): every Gold daily cost row (day × provider × team × environment ×
// service), with search, filters, sorting and pages. Uses GET /costs?team=&service=.
// URL example: /costs?team=payments&service=Amazon%20EC2&sort=cost_desc&offset=50
export function CostsPage() {
  const { user, logout } = useAuth()
  const [searchParams, setSearchParams] = useSearchParams()
  const [options, setOptions] = useState<FilterOptions | null>(null)
  const [list, setList] = useState<{ key: string; page: CostPage } | null>(null)
  const [error, setError] = useState<{ key: string; message: string } | null>(null)
  const [attempt, setAttempt] = useState(0) // bumped by "Retry" to send the same request again

  const filters = useMemo<CostListFilters>(() => {
    const f: Record<string, string> = {}
    for (const key of FILTER_KEYS) {
      const value = searchParams.get(key)
      if (value) f[key] = value
    }
    return f as CostListFilters
  }, [searchParams])

  const seesAllTeams = user?.role === 'admin' || user?.role === 'finops'
  const requestKey = `${JSON.stringify(filters)}|${attempt}`
  const loading = list?.key !== requestKey && error?.key !== requestKey

  useEffect(() => {
    fetchFilterOptions().then(setOptions).catch(() => setOptions(null))
  }, [])

  useEffect(() => {
    let current = true
    fetchCosts(filters)
      .then((page) => current && setList({ key: requestKey, page }))
      .catch((err) => {
        if (!current) return
        if (err instanceof ApiError && err.status === 401) logout()
        setError({ key: requestKey, message: err instanceof Error ? err.message : String(err) })
      })
    return () => {
      current = false
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps -- requestKey captures the filters
  }, [requestKey])

  function setParam(key: string, value: string | null) {
    const next = new URLSearchParams(searchParams)
    if (value) next.set(key, value)
    else next.delete(key)
    if (key !== 'offset') next.delete('offset') // a new filter, search or sort starts at the first page
    setSearchParams(next)
  }

  const page = list?.page
  const items = page?.items ?? []
  // Sort and page aren't filters: with only those set, an empty list means there is no data at all.
  const hasFilters = Object.keys(filters).some((k) => k !== 'sort' && k !== 'offset')

  return (
    <div className="min-h-screen bg-slate-50">
      <AppHeader />
      <main className="mx-auto max-w-7xl space-y-6 px-4 py-6">
        <div>
          <h1 className="text-2xl font-semibold text-slate-900">Costs</h1>
          <p className="text-sm text-slate-500">
            Daily cost per team, environment and service from the Gold layer. Search, filter, sort and page through
            every row.
          </p>
        </div>

        <div className="flex flex-wrap items-end gap-3 rounded-xl border border-slate-200 bg-white p-4 shadow-sm">
          <SearchBox label="Search" placeholder="Service, category, team or environment" value={filters.q ?? ''}
            onSearch={(q) => setParam('q', q)} />
          <label className="flex flex-col gap-1 text-xs font-medium text-slate-500">
            From
            <input type="date" className={FIELD} value={filters.start ?? ''} min={options?.first_day ?? undefined}
              max={options?.last_day ?? undefined} onChange={(e) => setParam('start', e.target.value)} />
          </label>
          <label className="flex flex-col gap-1 text-xs font-medium text-slate-500">
            To
            <input type="date" className={FIELD} value={filters.end ?? ''} min={options?.first_day ?? undefined}
              max={options?.last_day ?? undefined} onChange={(e) => setParam('end', e.target.value)} />
          </label>
          <FilterSelect label="Provider" value={filters.provider} options={options?.providers ?? []}
            format={providerName} onChange={(v) => setParam('provider', v)} />
          {seesAllTeams && (
            <FilterSelect label="Team" value={filters.team} options={options?.teams ?? []} format={teamName}
              onChange={(v) => setParam('team', v)} />
          )}
          <FilterSelect label="Environment" value={filters.environment} options={options?.environments ?? []}
            onChange={(v) => setParam('environment', v)} />
          <FilterSelect label="Category" value={filters.service_category}
            options={options?.service_categories ?? []} onChange={(v) => setParam('service_category', v)} />
          <FilterSelect label="Service" value={filters.service} options={options?.services ?? []}
            onChange={(v) => setParam('service', v)} />
          <FilterSelect label="Sort" value={filters.sort ?? 'date_desc'} allLabel=""
            options={Object.keys(SORTS)} format={(v) => SORTS[v as CostSort]}
            onChange={(v) => setParam('sort', v === 'date_desc' ? null : v)} />
          <button type="button" onClick={() => setSearchParams(new URLSearchParams())}
            className="ml-auto text-sm text-teal-700 hover:underline">
            Reset filters
          </button>
        </div>

        {error?.key === requestKey && (
          <ErrorBox title="Couldn't load costs" message={error.message} onRetry={() => setAttempt((a) => a + 1)} />
        )}

        {!list && loading && <Loading label="Loading costs…" />}

        {list && <section className={`rounded-xl border border-slate-200 bg-white shadow-sm transition-opacity ${loading ? 'opacity-50' : ''}`}
          aria-busy={loading}>
          <p className="border-b border-slate-100 px-5 py-3 text-sm text-slate-600" aria-live="polite">
            <span className="text-lg font-semibold text-slate-900">{money(list.page.billed_total)}</span> billed
            across <span className="font-semibold text-slate-900">{list.page.total.toLocaleString('en-US')}</span>{' '}
            rows · {money(list.page.effective_total)} after discounts
          </p>
          {items.length === 0 ? (
            <EmptyState message="No costs match these filters."
              hint={hasFilters ? 'Try a wider date range or fewer filters.' : 'The pipeline has not loaded any cost data yet.'}
              action={hasFilters && <ClearFiltersButton onClick={() => setSearchParams(new URLSearchParams())} />} />
          ) : (
            <div className="overflow-x-auto">
              <table className="w-full min-w-[44rem] text-sm">
                <thead className="text-left text-xs text-slate-500">
                  <tr>
                    <th className="px-5 py-2 font-medium">Date</th>
                    <th className="px-2 py-2 font-medium">Team · env</th>
                    <th className="px-2 py-2 font-medium">Service</th>
                    <th className="px-2 py-2 font-medium">Provider</th>
                    <th className="px-2 py-2 text-right font-medium">Billed</th>
                    <th className="px-5 py-2 text-right font-medium">Effective</th>
                  </tr>
                </thead>
                <tbody className="tabular-nums">
                  {items.map((r, i) => (
                    <tr key={`${r.usage_date}-${r.provider}-${r.team}-${r.environment}-${r.service_name}-${i}`}
                      className="border-t border-slate-100">
                      <td className="whitespace-nowrap px-5 py-2 text-slate-800">{shortDate(r.usage_date)}</td>
                      <td className="px-2 py-2 text-slate-800">{teamName(r.team)} · {r.environment}</td>
                      <td className="px-2 py-2 text-slate-800">
                        {r.service_name} <span className="text-slate-500">· {r.service_category}</span>
                      </td>
                      <td className="px-2 py-2 text-slate-600">{providerName(r.provider)}</td>
                      <td className="px-2 py-2 text-right text-slate-900">{moneyCents(r.billed_cost)}</td>
                      <td className="px-5 py-2 text-right text-slate-500">{moneyCents(r.effective_cost)}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
          <Pager total={list.page.total} limit={list.page.limit} offset={list.page.offset}
            onOffset={(offset) => setParam('offset', offset ? String(offset) : null)} />
        </section>}
      </main>
    </div>
  )
}
