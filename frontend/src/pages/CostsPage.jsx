import { useEffect, useMemo, useState } from 'react'
import { useSearchParams } from 'react-router'
import { ApiError, fetchCosts, fetchFilterOptions } from '../api'
import { useAuth } from '../auth/AuthContext'
import { AppHeader } from '../components/AppHeader'
import { FIELD, FilterSelect, Pager, SearchBox } from '../components/lists/ListControls'
import { ClearFiltersButton, EmptyState, ErrorBox, Loading } from '../components/PageStates'
import { money, moneyCents, providerName, shortDate, teamName } from '../format'

const FILTER_KEYS = [
  'start',
  'end',
  'provider',
  'team',
  'environment',
  'service_category',
  'service',
  'q',
  'sort',
  'offset',
]

const SORTS = {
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
  const [options, setOptions] = useState(null)
  const [list, setList] = useState(null)
  const [error, setError] = useState(null)
  const [attempt, setAttempt] = useState(0) // bumped by "Retry" to send the same request again

  const filters = useMemo(() => {
    const f = {}
    for (const key of FILTER_KEYS) {
      const value = searchParams.get(key)
      if (value) f[key] = value
    }
    return f
  }, [searchParams])

  const seesAllTeams = user?.role === 'admin' || user?.role === 'finops'
  const requestKey = `${JSON.stringify(filters)}|${attempt}`
  const loading = list?.key !== requestKey && error?.key !== requestKey

  useEffect(() => {
    fetchFilterOptions()
      .then(setOptions)
      .catch(() => setOptions(null))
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

  function setParam(key, value) {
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
    <div className="app">
      <AppHeader />
      <main className="container page">
        <div className="page-head">
          <div className="page-head__title">
            <h1>Costs</h1>
            <p className="muted">
              Daily cost per team, environment and service from the Gold layer. Search, filter, sort and page through
              every row.
            </p>
          </div>
        </div>

        <div className="toolbar">
          <SearchBox
            label="Search"
            placeholder="Service, category, team or environment"
            value={filters.q ?? ''}
            onSearch={(q) => setParam('q', q)}
          />
          <label className="field">
            From
            <input
              type="date"
              className={FIELD}
              value={filters.start ?? ''}
              min={options?.first_day ?? undefined}
              max={options?.last_day ?? undefined}
              onChange={(e) => setParam('start', e.target.value)}
            />
          </label>
          <label className="field">
            To
            <input
              type="date"
              className={FIELD}
              value={filters.end ?? ''}
              min={options?.first_day ?? undefined}
              max={options?.last_day ?? undefined}
              onChange={(e) => setParam('end', e.target.value)}
            />
          </label>
          <FilterSelect
            label="Provider"
            value={filters.provider}
            options={options?.providers ?? []}
            format={providerName}
            onChange={(v) => setParam('provider', v)}
          />
          {seesAllTeams && (
            <FilterSelect
              label="Team"
              value={filters.team}
              options={options?.teams ?? []}
              format={teamName}
              onChange={(v) => setParam('team', v)}
            />
          )}
          <FilterSelect
            label="Environment"
            value={filters.environment}
            options={options?.environments ?? []}
            onChange={(v) => setParam('environment', v)}
          />
          <FilterSelect
            label="Category"
            value={filters.service_category}
            options={options?.service_categories ?? []}
            onChange={(v) => setParam('service_category', v)}
          />
          <FilterSelect
            label="Service"
            value={filters.service}
            options={options?.services ?? []}
            onChange={(v) => setParam('service', v)}
          />
          <FilterSelect
            label="Sort"
            value={filters.sort ?? 'date_desc'}
            allLabel=""
            options={Object.keys(SORTS)}
            format={(v) => SORTS[v]}
            onChange={(v) => setParam('sort', v === 'date_desc' ? null : v)}
          />
          <button type="button" onClick={() => setSearchParams(new URLSearchParams())} className="link">
            Reset filters
          </button>
        </div>

        {error?.key === requestKey && (
          <ErrorBox title="Couldn't load costs" message={error.message} onRetry={() => setAttempt((a) => a + 1)} />
        )}

        {!list && loading && <Loading label="Loading costs…" />}

        {list && (
          <section className={`panel ${loading ? 'stale' : ''}`} aria-busy={loading}>
            <p className="table-meta" aria-live="polite">
              <span className="total">{money(list.page.billed_total)}</span> billed across{' '}
              <span className="strong">{list.page.total.toLocaleString('en-US')}</span> rows,{' '}
              {money(list.page.effective_total)} after discounts
            </p>
            {items.length === 0 ? (
              <EmptyState
                message="No costs match these filters."
                hint={
                  hasFilters
                    ? 'Try a wider date range or fewer filters.'
                    : 'The pipeline has not loaded any cost data yet.'
                }
                action={hasFilters && <ClearFiltersButton onClick={() => setSearchParams(new URLSearchParams())} />}
              />
            ) : (
              <div className="table-wrap">
                <table className="table">
                  <thead>
                    <tr>
                      <th>Date</th>
                      <th>Team and environment</th>
                      <th>Service</th>
                      <th>Provider</th>
                      <th className="r">Billed</th>
                      <th className="r">Effective</th>
                    </tr>
                  </thead>
                  <tbody>
                    {items.map((r, i) => (
                      <tr key={`${r.usage_date}-${r.provider}-${r.team}-${r.environment}-${r.service_name}-${i}`}>
                        <td className="nowrap">{shortDate(r.usage_date)}</td>
                        <td>
                          {teamName(r.team)} · {r.environment}
                        </td>
                        <td>
                          {r.service_name} <span className="muted">({r.service_category})</span>
                        </td>
                        <td>{providerName(r.provider)}</td>
                        <td className="r">{moneyCents(r.billed_cost)}</td>
                        <td className="r muted">{moneyCents(r.effective_cost)}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
            <Pager
              total={list.page.total}
              limit={list.page.limit}
              offset={list.page.offset}
              onOffset={(offset) => setParam('offset', offset ? String(offset) : null)}
            />
          </section>
        )}
      </main>
    </div>
  )
}
