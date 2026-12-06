import { useEffect, useState } from 'react'
import {
  ApiError,
  fetchDataHealth,
  fetchDqChecks,
  fetchPipelineRuns,
  type DataHealth,
  type DqCheck,
  type PipelineRun,
} from '../api'
import { useAuth } from '../auth/AuthContext'
import { AppHeader } from '../components/AppHeader'
import { DqStatusBadge, RunStatusBadge } from '../components/health/HealthBadges'
import { StageList } from '../components/health/StageList'
import { EmptyState, ErrorBox, Loading } from '../components/PageStates'
import { dateTime, percent, providerName, shortDate } from '../format'

type PageData = { health: DataHealth; runs: PipelineRun[]; checks: DqCheck[] }

// "required_focus_columns_present" -> "Required FOCUS columns present"
const checkName = (name: string) =>
  (name.charAt(0).toUpperCase() + name.slice(1)).replaceAll('_', ' ').replace(/\bfocus\b/i, 'FOCUS')

const seconds = (s: number | null) => (s === null ? '–' : `${Math.round(s)} s`)

function Tile({ label, value, note }: { label: string; value: string; note?: string }) {
  return (
    <div className="rounded-xl border border-slate-200 bg-white p-4 shadow-sm">
      <p className="text-sm text-slate-500">{label}</p>
      <p className="mt-1 text-xl font-semibold text-slate-900 tabular-nums">{value}</p>
      {note && <p className="mt-0.5 text-xs text-slate-500">{note}</p>}
    </div>
  )
}

// Data health (Step B.9 + F.7): freshness, data quality checks, pipeline runs, detector quality.
// Read-only for every role; runs are started with `docker compose run --rm pipeline`, not from here.
export function DataHealthPage() {
  const { logout } = useAuth()
  const [data, setData] = useState<PageData | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [openRun, setOpenRun] = useState<string | null>(null) // null = the newest run is open
  const [attempt, setAttempt] = useState(0) // bumped by "Retry" to load everything again

  useEffect(() => {
    let current = true
    Promise.all([fetchDataHealth(), fetchPipelineRuns(), fetchDqChecks()])
      .then(([health, runs, checks]) => current && setData({ health, runs, checks }))
      .catch((err) => {
        if (!current) return
        if (err instanceof ApiError && err.status === 401) logout()
        setError(err instanceof Error ? err.message : String(err))
      })
    return () => {
      current = false
    }
  }, [logout, attempt])

  const h = data?.health
  const shownRun = openRun ?? data?.runs[0]?.run_id ?? null
  const latestFailed = h?.latest_run?.status === 'failed'

  return (
    <div className="min-h-screen bg-slate-50">
      <AppHeader />
      <main className="mx-auto max-w-7xl space-y-6 px-4 py-6">
        <div>
          <h1 className="text-2xl font-semibold text-slate-900">Data health</h1>
          <p className="text-sm text-slate-500">
            Where the numbers come from and whether they passed their checks. Runs are started outside the app.
          </p>
        </div>

        {error && (
          <ErrorBox title="Couldn't load data health" message={error} onRetry={() => { setError(null); setAttempt((a) => a + 1) }} />
        )}
        {!data && !error && <Loading label="Loading data health…" />}

        {h && data && (
          <>
            {latestFailed && h.latest_run && (
              <div role="alert" className="flex items-start gap-3 rounded-lg border border-red-200 bg-red-50 p-4 text-sm text-red-900">
                <RunStatusBadge status="failed" />
                <span>
                  The latest run ({dateTime(h.latest_run.started_at)}) failed, so the data below is from the last
                  successful run{h.last_success && <> ({dateTime(h.last_success.started_at)})</>}.
                </span>
              </div>
            )}

            <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
              <Tile label="Data through" value={h.data_last_day ? shortDate(h.data_last_day) : 'No data'}
                note={h.data_first_day ? `from ${shortDate(h.data_first_day)}` : undefined} />
              <Tile label="Last successful run"
                value={h.last_success ? dateTime(h.last_success.started_at) : 'None yet'}
                note={h.last_success
                  ? `took ${seconds(h.last_success.duration_seconds)} · ${h.last_success.providers.map(providerName).join(' + ')}`
                  : undefined} />
              <Tile label="Data quality checks" value={`${h.dq.passed} of ${h.dq.total} passed`}
                note={`${h.dq.warnings} warning(s) · ${h.dq.failed} failed`} />
              <Tile label="Anomaly detector"
                value={h.detector ? `${percent(h.detector.recall)} recall · ${percent(h.detector.precision)} precision` : 'Not evaluated'}
                note={h.detector
                  ? `caught ${h.detector.caught} of ${h.detector.planted} anomalies planted in the test data`
                  : undefined} />
            </div>

            <section className="rounded-xl border border-slate-200 bg-white shadow-sm">
              <div className="border-b border-slate-100 px-5 py-4">
                <h2 className="font-semibold text-slate-900">Data quality checks</h2>
                <p className="text-sm text-slate-500">
                  Latest result per check and provider{h.dq.run_at && <> · checked {dateTime(h.dq.run_at)}</>}.
                  An error-level failure stops the pipeline; a warning is reported only.
                </p>
              </div>
              <div className="overflow-x-auto">
                <table className="w-full min-w-[44rem] text-sm">
                  <thead className="text-left text-xs text-slate-500">
                    <tr>
                      <th className="px-5 py-2 font-medium">Check</th>
                      <th className="px-2 py-2 font-medium">Provider</th>
                      <th className="px-2 py-2 font-medium">Level</th>
                      <th className="px-2 py-2 font-medium">Result</th>
                      <th className="px-2 py-2 text-right font-medium">Rows failing</th>
                      <th className="px-5 py-2 font-medium">Details</th>
                    </tr>
                  </thead>
                  <tbody className="tabular-nums">
                    {data.checks.map((c) => (
                      <tr key={`${c.provider}-${c.check_name}`} className="border-t border-slate-100">
                        <td className="whitespace-nowrap px-5 py-2 text-slate-800">{checkName(c.check_name)}</td>
                        <td className="px-2 py-2 text-slate-600">{providerName(c.provider)}</td>
                        <td className="px-2 py-2 text-slate-600">{c.severity === 'error' ? 'Error' : 'Warning'}</td>
                        <td className="px-2 py-2"><DqStatusBadge status={c.status} /></td>
                        <td className="whitespace-nowrap px-2 py-2 text-right text-slate-600">
                          {c.failed_rows.toLocaleString('en-US')} of {c.total_rows.toLocaleString('en-US')}
                        </td>
                        <td className="px-5 py-2 text-slate-500">{c.details}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
                {data.checks.length === 0 && (
                  <EmptyState message="No checks have run yet." hint="Run the pipeline to check the data." />
                )}
              </div>
            </section>

            <section className="rounded-xl border border-slate-200 bg-white shadow-sm">
              <div className="border-b border-slate-100 px-5 py-4">
                <h2 className="font-semibold text-slate-900">Pipeline runs</h2>
                <p className="text-sm text-slate-500">
                  Newest first. generate → bronze → silver → quality → gold → anomalies → evaluate → publish.
                  Click a run to see its stages.
                </p>
              </div>
              <ul className="divide-y divide-slate-100">
                {data.runs.map((r) => {
                  const open = r.run_id === shownRun
                  return (
                    <li key={r.run_id}>
                      <button type="button" aria-expanded={open} onClick={() => setOpenRun(open ? '' : r.run_id)}
                        className={`grid w-full gap-x-4 gap-y-1 px-5 py-3 text-left text-sm hover:bg-slate-50 sm:grid-cols-[7.5rem_8rem_5rem_minmax(0,1fr)_1rem] sm:items-center ${open ? 'bg-slate-50' : ''}`}>
                        <RunStatusBadge status={r.status} />
                        <span className="tabular-nums text-slate-800">{dateTime(r.started_at)}</span>
                        <span className="tabular-nums text-slate-600">{seconds(r.duration_seconds)}</span>
                        <span className="truncate text-slate-500">
                          {r.providers.map(providerName).join(' + ')} · {r.generate ? 'new data generated' : 'existing data'}
                          {' · '}<span className="font-mono text-xs">{r.run_id}</span>
                        </span>
                        <span aria-hidden="true" className="text-slate-400">{open ? '▴' : '▾'}</span>
                      </button>
                      {open && <div className="px-5 pb-4"><StageList run={r} /></div>}
                    </li>
                  )
                })}
              </ul>
              {data.runs.length === 0 && (
                <EmptyState message="No pipeline runs yet."
                  hint="Start one with: docker compose run --rm pipeline" />
              )}
            </section>
          </>
        )}
      </main>
    </div>
  )
}
