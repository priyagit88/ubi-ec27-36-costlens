import { useEffect, useMemo, useState } from 'react'
import { useSearchParams } from 'react-router'
import {
  ApiError,
  fetchCostBreakdown,
  fetchCostSummary,
  fetchFilterOptions,
  type BreakdownItem,
  type CostFilters,
  type CostSummary,
  type FilterOptions,
  type Measure,
} from '../api'
import { useAuth } from '../auth/AuthContext'
import { AppHeader } from '../components/AppHeader'
import { DailyCostChart } from '../components/charts/DailyCostChart'
import { RankedBars } from '../components/charts/RankedBars'
import { FilterBar } from '../components/dashboard/FilterBar'
import { KpiTiles } from '../components/dashboard/KpiTiles'
import { SavingsPanel } from '../components/dashboard/SavingsPanel'
import { ClearFiltersButton, EmptyState, ErrorBox, Loading } from '../components/PageStates'
import { teamName } from '../format'

const FILTER_KEYS = ['start', 'end', 'provider', 'team', 'environment', 'service_category', 'measure'] as const

type DashboardData = {
  key: string // which request (filters + grouping) this data answers
  summary: CostSummary
  daily: BreakdownItem[]
  byGroup: BreakdownItem[]
  byCategory: BreakdownItem[]
}

// Cost overview (Step B.6 + F.4). Filters live in the URL, e.g. /?provider=aws&team=search.
export function DashboardPage() {
  const { user, logout } = useAuth()
  const [searchParams, setSearchParams] = useSearchParams()
  const [options, setOptions] = useState<FilterOptions | null>(null)
  const [data, setData] = useState<DashboardData | null>(null)
  const [error, setError] = useState<{ key: string; message: string } | null>(null)
  const [attempt, setAttempt] = useState(0) // bumped by "Retry" to send the same requests again

  const filters = useMemo<CostFilters>(() => {
    const f: CostFilters = {}
    for (const key of FILTER_KEYS) {
      const value = searchParams.get(key)
      if (value) (f as Record<string, string>)[key] = value
    }
    return f
  }, [searchParams])

  const seesAllTeams = user?.role === 'admin' || user?.role === 'finops'
  // A "cost by team" chart with a single bar says nothing, so with one team in view show environments.
  const groupBy = seesAllTeams && !filters.team ? 'team' : 'environment'

  // Loading = the data on screen (or the last error) answers an older request than the current one.
  const requestKey = `${searchParams.toString()}|${groupBy}|${attempt}`
  const loading = data?.key !== requestKey && error?.key !== requestKey

  function handleError(key: string, err: unknown) {
    if (err instanceof ApiError && err.status === 401) logout() // session expired -> back to login
    setError({ key, message: err instanceof Error ? err.message : String(err) })
  }

  useEffect(() => {
    if (options) return
    fetchFilterOptions().then(setOptions).catch((err) => handleError('options', err))
    // eslint-disable-next-line react-hooks/exhaustive-deps -- load the dropdown values once (again after Retry)
  }, [attempt])

  useEffect(() => {
    let current = true // ignore answers to an older request if the filters changed meanwhile
    Promise.all([
      fetchCostSummary(filters),
      fetchCostBreakdown(filters, 'day', 'provider'),
      fetchCostBreakdown(filters, groupBy),
      fetchCostBreakdown(filters, 'service_category'),
    ])
      .then(([summary, daily, byGroup, byCategory]) => {
        if (current) setData({ key: requestKey, summary, daily, byGroup, byCategory })
      })
      .catch((err) => current && handleError(requestKey, err))
    return () => {
      current = false
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps -- requestKey already captures filters + groupBy
  }, [requestKey])

  function setFilter(key: keyof CostFilters, value: string) {
    const next = new URLSearchParams(searchParams)
    if (value) next.set(key, value)
    else next.delete(key)
    setSearchParams(next)
  }

  const measure: Measure = filters.measure ?? 'billed'

  return (
    <div className="app">
      <AppHeader />
      <main className="container page">
        <div className="page-head">
          <div className="page-head__title">
            <h1>Cost overview</h1>
            <p className="muted">
              {seesAllTeams ? 'All teams, AWS and Azure' : `${user?.team_name} team, AWS and Azure`},{' '}
              {measure === 'billed' ? 'billed cost' : 'effective cost (after negotiated discounts)'}
            </p>
          </div>
        </div>

        {options && (
          <FilterBar filters={filters} options={options} showTeam={seesAllTeams}
            onChange={setFilter} onReset={() => setSearchParams(new URLSearchParams())} />
        )}

        {error && (error.key === requestKey || error.key === 'options') && (
          <ErrorBox title="Couldn't load costs" message={error.message} onRetry={() => setAttempt((a) => a + 1)} />
        )}

        {!data && loading && <Loading label="Loading costs…" />}

        {data && data.summary.days === 0 && (
          <section>
            <EmptyState message="No costs for these filters."
              hint={searchParams.size > 0 ? 'Try a wider date range or fewer filters.' : 'The pipeline has not loaded any cost data yet.'}
              action={searchParams.size > 0 && <ClearFiltersButton onClick={() => setSearchParams(new URLSearchParams())} />} />
          </section>
        )}

        {data && data.summary.days > 0 && (
          // While new data loads, keep the old charts visible but faded (no flashing empty state).
          <div className={`stack ${loading ? 'stale' : ''}`} aria-busy={loading}>
            <KpiTiles summary={data.summary} />
            <div className="dash">
              <DailyCostChart items={data.daily} />
              <div className="stack">
                {groupBy === 'team' ? (
                  <RankedBars title="Cost by team" subtitle="Untagged = resources without a team tag"
                    items={data.byGroup} label={teamName} columnName="Team" />
                ) : (
                  <RankedBars title="Cost by environment" subtitle="prod, staging and dev"
                    items={data.byGroup} label={(k) => k} columnName="Environment" />
                )}
                <RankedBars title="Cost by service category" subtitle="Compute, database, storage, …"
                  items={data.byCategory} label={(k) => k} columnName="Category" />
              </div>
            </div>
          </div>
        )}

        <SavingsPanel showTeams={seesAllTeams} />
      </main>
    </div>
  )
}
