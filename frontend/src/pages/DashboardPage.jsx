import { useEffect, useMemo, useState } from 'react'
import { useSearchParams } from 'react-router'
import { ApiError, fetchCostBreakdown, fetchCostSummary, fetchFilterOptions } from '../api'
import { useAuth } from '../auth/AuthContext'
import { DailyCostChart } from '../components/charts/DailyCostChart'
import { RankedBars } from '../components/charts/RankedBars'
import { FilterBar } from '../components/dashboard/FilterBar'
import { KpiTiles } from '../components/dashboard/KpiTiles'
import { SavingsPanel } from '../components/dashboard/SavingsPanel'
import { ClearFiltersButton, EmptyState, ErrorBox, Loading } from '../components/PageStates'
import { teamName } from '../format'

const FILTER_KEYS = ['start', 'end', 'provider', 'team', 'environment', 'service_category', 'measure']

// Cost overview (Step B.6 + F.4). Filters live in the URL, e.g. /?provider=aws&team=search.
export function DashboardPage() {
  const { user, logout } = useAuth()
  const [searchParams, setSearchParams] = useSearchParams()
  const [options, setOptions] = useState(null)
  const [data, setData] = useState(null)
  const [error, setError] = useState(null)
  const [attempt, setAttempt] = useState(0) // bumped by "Retry" to send the same requests again

  const filters = useMemo(() => {
    const f = {}
    for (const key of FILTER_KEYS) {
      const value = searchParams.get(key)
      if (value) f[key] = value
    }
    return f
  }, [searchParams])

  const seesAllTeams = user?.role === 'admin' || user?.role === 'finops'
  // A "cost by team" chart with a single bar says nothing, so with one team in view show environments.
  const groupBy = seesAllTeams && !filters.team ? 'team' : 'environment'

  // Loading = the data on screen (or the last error) answers an older request than the current one.
  const requestKey = `${searchParams.toString()}|${groupBy}|${attempt}`
  const loading = data?.key !== requestKey && error?.key !== requestKey

  function handleError(key, err) {
    if (err instanceof ApiError && err.status === 401) logout() // session expired -> back to login
    setError({ key, message: err instanceof Error ? err.message : String(err) })
  }

  useEffect(() => {
    if (options) return
    fetchFilterOptions()
      .then(setOptions)
      .catch((err) => handleError('options', err))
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

  function setFilter(key, value) {
    const next = new URLSearchParams(searchParams)
    if (value) next.set(key, value)
    else next.delete(key)
    setSearchParams(next)
  }

  // Both ends in one URL update (two setFilter calls would each start from the same old URL).
  function setRange(start, end) {
    const next = new URLSearchParams(searchParams)
    for (const [key, value] of [['start', start], ['end', end]]) {
      if (value) next.set(key, value)
      else next.delete(key)
    }
    setSearchParams(next)
  }

  const measure = filters.measure ?? 'billed'

  return (
    <div className="app">
      <main className="container page">
        <div className="page-head">
          <div className="page-head__title">
            <h1>Cost overview</h1>
            <span className="chip">{seesAllTeams ? 'All teams' : `${user?.team_name} team`}</span>
            {measure !== 'billed' && <span className="chip chip--accent">After discounts</span>}
          </div>
        </div>

        {options && (
          <FilterBar
            filters={filters}
            options={options}
            showTeam={seesAllTeams}
            onChange={setFilter}
            onRange={setRange}
            onReset={() => setSearchParams(new URLSearchParams())}
          />
        )}

        {error && (error.key === requestKey || error.key === 'options') && (
          <ErrorBox title="Couldn't load costs" message={error.message} onRetry={() => setAttempt((a) => a + 1)} />
        )}

        {!data && loading && <Loading label="Loading costs…" />}

        {data && data.summary.days === 0 && (
          <section>
            <EmptyState
              message="No costs for these filters."
              hint={
                searchParams.size > 0
                  ? 'Try a wider date range or fewer filters.'
                  : 'The pipeline has not loaded any cost data yet.'
              }
              action={
                searchParams.size > 0 && <ClearFiltersButton onClick={() => setSearchParams(new URLSearchParams())} />
              }
            />
          </section>
        )}

        {data && data.summary.days > 0 && (
          // While new data loads, keep the old charts visible but faded (no flashing empty state).
          <div className={`stack ${loading ? 'stale' : ''}`} aria-busy={loading}>
            <KpiTiles summary={data.summary} daily={data.daily} />
            <div className="dash">
              <DailyCostChart items={data.daily} />
              <div className="stack">
                {groupBy === 'team' ? (
                  <RankedBars
                    title="Cost by team"
                    info="Untagged is cost from resources without a team tag."
                    items={data.byGroup}
                    label={teamName}
                    columnName="Team"
                  />
                ) : (
                  <RankedBars
                    title="Cost by environment"
                    items={data.byGroup}
                    label={(k) => k}
                    columnName="Environment"
                  />
                )}
                <RankedBars
                  title="Cost by service category"
                  items={data.byCategory}
                  label={(k) => k}
                  columnName="Category"
                />
              </div>
            </div>
          </div>
        )}

        <SavingsPanel showTeams={seesAllTeams} />
      </main>
    </div>
  )
}
