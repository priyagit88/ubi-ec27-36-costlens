import { useEffect, useMemo, useState } from 'react'
import { useSearchParams } from 'react-router'
import {
  ApiError,
  fetchAnomalies,
  fetchFilterOptions,
  type Anomaly,
  type AnomalyFilters,
  type FilterOptions,
} from '../api'
import { useAuth } from '../auth/AuthContext'
import { AppHeader } from '../components/AppHeader'
import { AnomalyDetailPanel } from '../components/anomalies/AnomalyDetailPanel'
import { SeverityBadge, StatusBadge } from '../components/anomalies/Badges'
import { moneyCents, providerName, shortDate, teamName } from '../format'

const FILTER_KEYS = ['start', 'end', 'provider', 'team', 'severity', 'status'] as const
const FIELD = 'rounded-lg border border-slate-300 bg-white px-2 py-1.5 text-sm text-slate-800'

function FilterSelect({ label, value, options, format, onChange }: {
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
        {options.map((o) => <option key={o} value={o}>{format ? format(o) : o}</option>)}
      </select>
    </label>
  )
}

const capitalise = (s: string) => s.charAt(0).toUpperCase() + s.slice(1)

// Anomalies (Step B.7 + F.5): every flagged cost spike, filterable, with a detail panel and review status.
// URL example: /anomalies?severity=critical&status=open&id=anom-1a2b3c4d5e6f
export function AnomaliesPage() {
  const { user, logout } = useAuth()
  const [searchParams, setSearchParams] = useSearchParams()
  const [options, setOptions] = useState<FilterOptions | null>(null)
  const [list, setList] = useState<{ key: string; items: Anomaly[] } | null>(null)
  const [error, setError] = useState<{ key: string; message: string } | null>(null)
  const [version, setVersion] = useState(0) // bumped after a status change, to reload the list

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
      .then((items) => current && setList({ key: requestKey, items }))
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
    setSearchParams(next)
  }

  // admin/finops may change any anomaly, a team lead only their own team's, a viewer none.
  const canEdit = (team: string) =>
    seesAllTeams || (user?.role === 'team_lead' && user.team_id === team)

  const items = list?.items ?? []
  const counts = { open: 0, acknowledged: 0, resolved: 0 }
  for (const a of items) counts[a.status] += 1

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
          <div role="alert" className="rounded-lg border border-red-200 bg-red-50 p-4 text-sm text-red-800">
            Couldn't load anomalies: {error.message}
          </div>
        )}

        <div className={`grid gap-6 ${selectedId ? 'lg:grid-cols-[minmax(0,1fr)_420px]' : ''}`}>
          <section className={`self-start rounded-xl border border-slate-200 bg-white shadow-sm transition-opacity ${loading && list ? 'opacity-50' : ''}`}>
            <p className="border-b border-slate-100 px-5 py-3 text-sm text-slate-600" aria-live="polite">
              {!list && loading ? 'Loading…' : (
                <>
                  <span className="font-semibold text-slate-900">{items.length}</span> anomalies ·{' '}
                  {counts.open} open · {counts.acknowledged} acknowledged · {counts.resolved} resolved
                </>
              )}
            </p>
            {list && items.length === 0 ? (
              <p className="px-5 py-16 text-center text-sm text-slate-500">No anomalies match these filters.</p>
            ) : (
              <div className="overflow-x-auto">
                <table className="w-full text-sm">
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
          </section>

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
