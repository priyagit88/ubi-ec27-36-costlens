import { useEffect, useMemo, useState } from 'react'
import { useSearchParams } from 'react-router'
import {
  ApiError,
  fetchAnomalies,
  fetchFilterOptions,
  type AnomalyFilters,
  type AnomalyPage,
  type FilterOptions,
} from '../api'
import { useAuth } from '../auth/AuthContext'
import { AppHeader } from '../components/AppHeader'
import { AnomalyDetailPanel } from '../components/anomalies/AnomalyDetailPanel'
import { SeverityBadge, StatusBadge } from '../components/anomalies/Badges'
import { FIELD, FilterSelect, Pager, SearchBox } from '../components/lists/ListControls'
import { ClearFiltersButton, EmptyState, ErrorBox, Loading } from '../components/PageStates'
import { moneyCents, providerName, shortDate, teamName } from '../format'

const FILTER_KEYS = ['start', 'end', 'provider', 'team', 'severity', 'status', 'q', 'offset'] as const

const capitalise = (s: string) => s.charAt(0).toUpperCase() + s.slice(1)

// Anomalies (Step B.7 + F.5): every flagged cost spike, filterable, with a detail panel and review status.
// URL example: /anomalies?severity=critical&status=open&q=ec2&offset=50&id=anom-1a2b3c4d5e6f
export function AnomaliesPage() {
  const { user, logout } = useAuth()
  const [searchParams, setSearchParams] = useSearchParams()
  const [options, setOptions] = useState<FilterOptions | null>(null)
  const [list, setList] = useState<{ key: string; page: AnomalyPage } | null>(null)
  const [error, setError] = useState<{ key: string; message: string } | null>(null)
  // Bumped after a status change or by "Retry", to load the same list again.
  const [version, setVersion] = useState(0)

  const filters = useMemo<AnomalyFilters>(() => {
    const f: Record<string, string> = {}
    for (const key of FILTER_KEYS) {
      const value = searchParams.get(key)
      if (value) f[key] = value
    }
    return f as AnomalyFilters
  }, [searchParams])
  const selectedId = searchParams.get('id')

  const seesAllTeams = user?.role === 'admin' || user?.role === 'finops'
  const requestKey = `${JSON.stringify(filters)}|${version}`
  const loading = list?.key !== requestKey && error?.key !== requestKey

  useEffect(() => {
    fetchFilterOptions().then(setOptions).catch(() => setOptions(null))
  }, [])

  useEffect(() => {
    let current = true
    fetchAnomalies(filters)
      .then((page) => current && setList({ key: requestKey, page }))
      .catch((err) => {
        if (!current) return
        if (err instanceof ApiError && err.status === 401) logout()
        setError({ key: requestKey, message: err instanceof Error ? err.message : String(err) })
      })
    return () => {
      current = false
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps -- requestKey captures filters + version
  }, [requestKey])

  function setParam(key: string, value: string | null) {
    const next = new URLSearchParams(searchParams)
    if (value) next.set(key, value)
    else next.delete(key)
    // A new filter or search starts again at the first page; opening a row or paging does not.
    if (key !== 'offset' && key !== 'id') next.delete('offset')
    setSearchParams(next)
  }

  // admin/finops may change any anomaly, a team lead only their own team's, a viewer none.
  const canEdit = (team: string) =>
    seesAllTeams || (user?.role === 'team_lead' && user.team_id === team)

  const page = list?.page
  const items = page?.items ?? []
  const counts = page?.status_counts ?? { open: 0, acknowledged: 0, resolved: 0 }
  const hasFilters = Object.keys(filters).some((k) => k !== 'offset')

  return (
    <div className="min-h-screen bg-slate-50">
      <AppHeader />
      <main className="mx-auto max-w-7xl space-y-6 px-4 py-6">
        <div>
          <h1 className="text-2xl font-semibold text-slate-900">Cost anomalies</h1>
          <p className="text-sm text-slate-500">
            Days where a service cost far more than its usual level (same weekday/weekend baseline, z ≥ 3 and ≥ 50% above
            expected).
          </p>
        </div>

        <div className="flex flex-wrap items-end gap-3 rounded-xl border border-slate-200 bg-white p-4 shadow-sm">
          <SearchBox label="Search" placeholder="Service, team, environment or ID" value={filters.q ?? ''}
            onSearch={(q) => setParam('q', q)} />
          <label className="flex flex-col gap-1 text-xs font-medium text-slate-500">
            From
            <input type="date" className={FIELD} value={filters.start ?? ''} onChange={(e) => setParam('start', e.target.value)} />
          </label>
          <label className="flex flex-col gap-1 text-xs font-medium text-slate-500">
            To
            <input type="date" className={FIELD} value={filters.end ?? ''} onChange={(e) => setParam('end', e.target.value)} />
          </label>
          <FilterSelect label="Severity" value={filters.severity} options={['critical', 'high', 'medium']}
            format={capitalise} onChange={(v) => setParam('severity', v)} />
          <FilterSelect label="Status" value={filters.status} options={['open', 'acknowledged', 'resolved']}
            format={capitalise} onChange={(v) => setParam('status', v)} />
          <FilterSelect label="Provider" value={filters.provider} options={options?.providers ?? []}
            format={providerName} onChange={(v) => setParam('provider', v)} />
          {seesAllTeams && (
            <FilterSelect label="Team" value={filters.team} options={options?.teams ?? []} format={teamName}
              onChange={(v) => setParam('team', v)} />
          )}
          <button type="button" onClick={() => setSearchParams(new URLSearchParams())}
            className="ml-auto text-sm text-teal-700 hover:underline">
            Reset filters
          </button>
        </div>

        {error?.key === requestKey && (
          <ErrorBox title="Couldn't load anomalies" message={error.message} onRetry={() => setVersion((v) => v + 1)} />
        )}

        <div className={`grid gap-6 ${selectedId ? 'lg:grid-cols-[minmax(0,1fr)_420px]' : ''}`}>
          {!list && loading && <Loading label="Loading anomalies…" />}
          {list && <section className={`min-w-0 self-start rounded-xl border border-slate-200 bg-white shadow-sm transition-opacity ${loading ? 'opacity-50' : ''}`}
            aria-busy={loading}>
            <p className="border-b border-slate-100 px-5 py-3 text-sm text-slate-600" aria-live="polite">
              <span className="font-semibold text-slate-900">{list.page.total}</span> anomalies ·{' '}
              {counts.open} open · {counts.acknowledged} acknowledged · {counts.resolved} resolved
            </p>
            {items.length === 0 ? (
              <EmptyState message="No anomalies match these filters."
                hint={hasFilters ? 'Try a wider date range or fewer filters.' : 'The detector has not flagged any cost spikes.'}
                action={hasFilters && <ClearFiltersButton onClick={() => setSearchParams(new URLSearchParams())} />} />
            ) : (
              <div className="overflow-x-auto">
                <table className="w-full min-w-[44rem] text-sm">
                  <thead className="text-left text-xs text-slate-500">
                    <tr>
                      <th className="px-5 py-2 font-medium">Date</th>
                      <th className="px-2 py-2 font-medium">Team · env · service</th>
                      <th className="px-2 py-2 font-medium">Provider</th>
                      <th className="px-2 py-2 text-right font-medium">Actual</th>
                      <th className="px-2 py-2 text-right font-medium">Expected</th>
                      <th className="px-2 py-2 font-medium">Severity</th>
                      <th className="px-5 py-2 font-medium">Status</th>
                    </tr>
                  </thead>
                  <tbody className="tabular-nums">
                    {items.map((a) => (
                      <tr key={a.anomaly_id} onClick={() => setParam('id', a.anomaly_id)}
                        className={`cursor-pointer border-t border-slate-100 hover:bg-slate-50 ${a.anomaly_id === selectedId ? 'bg-teal-50 hover:bg-teal-50' : ''}`}>
                        <td className="whitespace-nowrap px-5 py-2">
                          {/* a real button so the row can be opened with the keyboard */}
                          <button type="button" className="text-teal-700 hover:underline"
                            onClick={(e) => { e.stopPropagation(); setParam('id', a.anomaly_id) }}>
                            {shortDate(a.usage_date)}
                          </button>
                        </td>
                        <td className="px-2 py-2 text-slate-800">
                          {teamName(a.team)} · {a.environment} · <span className="text-slate-500">{a.service_name}</span>
                        </td>
                        <td className="px-2 py-2 text-slate-600">{providerName(a.provider)}</td>
                        <td className="px-2 py-2 text-right text-slate-900">{moneyCents(a.actual_cost)}</td>
                        <td className="px-2 py-2 text-right text-slate-500">{moneyCents(a.expected_cost)}</td>
                        <td className="px-2 py-2"><SeverityBadge severity={a.severity} /></td>
                        <td className="px-5 py-2"><StatusBadge status={a.status} /></td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
            <Pager total={list.page.total} limit={list.page.limit} offset={list.page.offset}
              onOffset={(offset) => setParam('offset', offset ? String(offset) : null)} />
          </section>}

          {selectedId && (
            <div className="lg:sticky lg:top-6 lg:self-start">
              <AnomalyDetailPanel anomalyId={selectedId} canEdit={canEdit}
                onClose={() => setParam('id', null)} onSaved={() => setVersion((v) => v + 1)} />
            </div>
          )}
        </div>
      </main>
    </div>
  )
}
