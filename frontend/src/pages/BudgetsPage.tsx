import { useEffect, useState } from 'react'
import { useSearchParams } from 'react-router'
import { ApiError, fetchBudgetOverview, fetchUntagged, type BudgetOverview, type UntaggedReport } from '../api'
import { useAuth } from '../auth/AuthContext'
import { AppHeader } from '../components/AppHeader'
import { BudgetStatusBadge, MeterLegend, MeterList, type MeterRow } from '../components/budgets/BudgetMeters'
import { ChartCard, DataTable } from '../components/charts/ChartCard'
import { EmptyState, ErrorBox, Loading } from '../components/PageStates'
import { RankedBars } from '../components/charts/RankedBars'
import { money, monthName, percent, shortDate, teamName } from '../format'

const STATUS_WORD = { on_track: 'On track', at_risk: 'At risk', over: 'Over budget' } as const

// Budgets (Step B.8 + F.6): budget vs actual per team, month-end forecast, untagged cost.
// URL example: /budgets?month=2026-12-01
export function BudgetsPage() {
  const { user, logout } = useAuth()
  const [searchParams, setSearchParams] = useSearchParams()
  const [data, setData] = useState<{ key: string; overview: BudgetOverview } | null>(null)
  const [error, setError] = useState<{ key: string; message: string } | null>(null)
  const [untagged, setUntagged] = useState<UntaggedReport | null>(null)
  const [attempt, setAttempt] = useState(0) // bumped by "Retry" to send the same requests again

  const seesAllTeams = user?.role === 'admin' || user?.role === 'finops'
  const month = searchParams.get('month') ?? ''
  const requestKey = `${month}|${attempt}`
  const loading = data?.key !== requestKey && error?.key !== requestKey

  function handleError(key: string, err: unknown) {
    if (err instanceof ApiError && err.status === 401) logout()
    setError({ key, message: err instanceof Error ? err.message : String(err) })
  }

  useEffect(() => {
    let current = true
    fetchBudgetOverview(month || undefined)
      .then((overview) => current && setData({ key: requestKey, overview }))
      .catch((err) => current && handleError(requestKey, err))
    return () => {
      current = false
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps -- requestKey captures month + attempt
  }, [requestKey])

  useEffect(() => {
    // Untagged cost belongs to no team: only admin and finops may see it (the API enforces this too).
    if (seesAllTeams && !untagged) fetchUntagged().then(setUntagged).catch((err) => handleError('untagged', err))
    // eslint-disable-next-line react-hooks/exhaustive-deps -- load once per role (again after Retry)
  }, [seesAllTeams, attempt])

  const o = data?.overview
  const teamRows: MeterRow[] = (o?.teams ?? []).map((t) => ({ key: t.team, label: teamName(t.team), ...t }))
  const monthRows: MeterRow[] = (o?.history ?? []).map((m) => ({ key: m.month, label: monthName(m.month), ...m }))
  const monthOver = o ? o.days_with_data === o.days_in_month : false
  const notStarted = o ? o.days_with_data === 0 : false

  return (
    <div className="min-h-screen bg-slate-50">
      <AppHeader />
      <main className="mx-auto max-w-7xl space-y-6 px-4 py-6">
        <div>
          <h1 className="text-2xl font-semibold text-slate-900">Budgets</h1>
          <p className="text-sm text-slate-500">
            {seesAllTeams ? 'All teams' : `${user?.team_name} team`} · billed cost against the monthly budget
            {o?.as_of && <> · data through {shortDate(o.as_of)}</>}
          </p>
        </div>

        {o && (
          <div className="flex flex-wrap items-center gap-2 rounded-xl border border-slate-200 bg-white p-3 shadow-sm"
            role="group" aria-label="Month">
            <span className="px-2 text-xs font-medium text-slate-500">Month</span>
            {o.months.map((m) => (
              <button key={m} type="button" aria-pressed={m === o.month}
                onClick={() => setSearchParams(new URLSearchParams({ month: m }))}
                className={`rounded-lg px-3 py-1.5 text-sm ${m === o.month
                  ? 'bg-teal-700 font-medium text-white' : 'text-slate-700 hover:bg-slate-100'}`}>
                {monthName(m)}
              </button>
            ))}
          </div>
        )}

        {error && (error.key === requestKey || error.key === 'untagged') && (
          <ErrorBox title="Couldn't load budgets" message={error.message} onRetry={() => setAttempt((a) => a + 1)} />
        )}

        {!o && loading && <Loading label="Loading budgets…" />}

        {o && o.teams.length === 0 && (
          <section className="rounded-xl border border-slate-200 bg-white shadow-sm">
            <EmptyState message={`No budgets set for ${monthName(o.month)}.`}
              hint="Pick another month above." />
          </section>
        )}

        {o && o.teams.length > 0 && (
          <div className={`space-y-6 transition-opacity ${loading ? 'opacity-50' : ''}`} aria-busy={loading}>
            {/* The one hero number of this view: the month-end forecast (or the final actual). */}
            <section className="rounded-xl border border-slate-200 bg-white p-6 shadow-sm">
              <p className="text-sm text-slate-500">
                {monthName(o.month)} · {monthOver ? 'final cost' : 'forecast for the month'}
              </p>
              <div className="mt-1 flex flex-wrap items-baseline gap-x-4 gap-y-2">
                <span className="text-5xl font-semibold tracking-tight text-slate-900 tabular-nums">
                  {money(o.forecast)}
                </span>
                <span className="text-slate-600 tabular-nums">
                  of {money(o.budget)} budget{o.forecast_pct !== null && <> · {percent(o.forecast_pct)}</>}
                </span>
                <BudgetStatusBadge status={o.status} />
              </div>
              <p className="mt-3 text-sm text-slate-500">
                {monthOver && `All ${o.days_in_month} days have data.`}
                {notStarted && `No data for this month yet: the whole month is forecast.`}
                {!monthOver && !notStarted &&
                  `${money(o.actual)} so far (${o.days_with_data} of ${o.days_in_month} days) + ${money(o.forecast - o.actual)} forecast for the remaining ${o.days_in_month - o.days_with_data} day(s).`}
                {!monthOver && <> {o.method}.</>}
              </p>
            </section>

            {/* With one team in view (team lead / viewer) a one-row list would only repeat the hero. */}
            {o.teams.length > 1 && <ChartCard title={`By team · ${monthName(o.month)}`}
              subtitle={seesAllTeams ? 'Most at risk first. Untagged cost has no budget (see below).' : undefined}
              table={<DataTable headers={['Team', 'Budget', 'Actual so far', 'Forecast', '% of budget', 'Status']}
                rows={o.teams.map((t) => [teamName(t.team), money(t.budget), money(t.actual), money(t.forecast),
                  t.forecast_pct === null ? '–' : percent(t.forecast_pct), STATUS_WORD[t.status]])} />}>
              <MeterLegend showForecast={!monthOver} />
              <div className="mt-2"><MeterList rows={teamRows} /></div>
            </ChartCard>}

            <ChartCard title="Month by month"
              subtitle={`${o.teams.length > 1 ? 'Total of the teams above' : teamName(o.teams[0]?.team ?? '')}; open months include the forecast`}
              table={<DataTable headers={['Month', 'Budget', 'Actual', 'Forecast', 'Status']}
                rows={o.history.map((m) => [monthName(m.month), money(m.budget), money(m.actual),
                  m.complete ? '(final)' : money(m.forecast), STATUS_WORD[m.status]])} />}>
              <MeterLegend showForecast />
              <div className="mt-2"><MeterList rows={monthRows} /></div>
            </ChartCard>
          </div>
        )}

        {seesAllTeams && untagged && (
          <section className="space-y-4">
            <div>
              <h2 className="text-lg font-semibold text-slate-900">Untagged cost</h2>
              <p className="text-sm text-slate-500">
                Resources without a team tag can't be charged back to a team.{' '}
                <span className="font-medium text-slate-800 tabular-nums">
                  {money(untagged.untagged_cost)} = {(untagged.share * 100).toFixed(1)}% of all spend
                </span>
                {' '}({untagged.months.map((m) => `${monthName(m.month)} ${(m.share * 100).toFixed(1)}%`).join(' · ')}).
              </p>
            </div>
            <div className="grid gap-6 lg:grid-cols-2">
              <RankedBars title="Untagged cost by month" subtitle="Billed cost with no team tag"
                items={untagged.months.map((m) => ({ key: monthName(m.month), split: null, cost: m.untagged_cost }))}
                label={(k) => k} columnName="Month" />
              {/* Each service name belongs to one cloud only, so no provider suffix (keeps the labels short). */}
              <RankedBars title="Top untagged services" subtitle="Where to start tagging"
                items={untagged.top_services.map((s) => ({ key: s.service_name, split: null, cost: s.cost }))}
                label={(k) => k} columnName="Service" labelWidth={230} />
            </div>
          </section>
        )}
      </main>
    </div>
  )
}
