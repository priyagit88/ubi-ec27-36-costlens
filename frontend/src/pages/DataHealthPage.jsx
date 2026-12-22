import { useEffect, useState } from 'react'
import { ApiError, fetchDataHealth, fetchDqChecks, fetchPipelineRuns } from '../api'
import { useAuth } from '../auth/AuthContext'
import { GlowingEffect } from '../components/ui/GlowingEffect'
import { InfoTip } from '../components/ui/InfoTip'
import { DqStatusBadge, RunStatusBadge } from '../components/health/HealthBadges'
import { StageList } from '../components/health/StageList'
import { Pager } from '../components/lists/ListControls'
import { usePaged } from '../components/lists/usePaged'
import { EmptyState, ErrorBox, Loading } from '../components/PageStates'
import { dateTime, percent, providerName, shortDate } from '../format'

// "required_focus_columns_present" -> "Required FOCUS columns present"
const checkName = (name) =>
  (name.charAt(0).toUpperCase() + name.slice(1)).replaceAll('_', ' ').replace(/\bfocus\b/i, 'FOCUS')

const seconds = (s) => (s === null ? '–' : `${Math.round(s)} s`)

function Fact({ label, value, note }) {
  return (
    <div className="fact">
      <GlowingEffect />
      <dt>{label}</dt>
      <dd className="fact__value">{value}</dd>
      {note && <dd className="fact__note">{note}</dd>}
    </div>
  )
}

// Data health (Step B.9 + F.7): freshness, data quality checks, pipeline runs, detector quality.
// Read-only for every role; runs are started with `docker compose run --rm pipeline`, not from here.
export function DataHealthPage() {
  const { logout } = useAuth()
  const [data, setData] = useState(null)
  const [error, setError] = useState(null)
  const [openRun, setOpenRun] = useState(null) // null = the newest run is open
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

  const runsPage = usePaged(data?.runs ?? [], 6)
  const checksPage = usePaged(data?.checks ?? [], 8)

  return (
    <div className="app">
      <main className="container page">
        <div className="page-head">
          <div className="page-head__title">
            <h1>Data health</h1>
          </div>
        </div>

        {error && (
          <ErrorBox
            title="Couldn't load data health"
            message={error}
            onRetry={() => {
              setError(null)
              setAttempt((a) => a + 1)
            }}
          />
        )}
        {!data && !error && <Loading label="Loading data health…" />}

        {h && data && (
          <>
            {latestFailed && h.latest_run && (
              <div role="alert" className="alert alert--start">
                <RunStatusBadge status="failed" />
                <span>
                  The latest run ({dateTime(h.latest_run.started_at)}) failed, so the data below is from the last
                  successful run{h.last_success && <> ({dateTime(h.last_success.started_at)})</>}.
                </span>
              </div>
            )}

            <dl className="facts">
              <Fact
                label="Data through"
                value={h.data_last_day ? shortDate(h.data_last_day) : 'No data'}
                note={h.data_first_day ? `from ${shortDate(h.data_first_day)}` : undefined}
              />
              <Fact
                label="Last successful run"
                value={h.last_success ? dateTime(h.last_success.started_at) : 'None yet'}
                note={h.last_success ? `${seconds(h.last_success.duration_seconds)} · ${h.last_success.providers.map(providerName).join(', ')}` : undefined}
              />
              <Fact
                label="Data quality checks"
                value={`${h.dq.passed} of ${h.dq.total} passed`}
                note={h.dq.warnings || h.dq.failed ? `${h.dq.warnings} warnings, ${h.dq.failed} failed` : undefined}
              />
              <Fact
                label="Anomaly detector"
                value={
                  h.detector
                    ? `${percent(h.detector.recall)} recall · ${percent(h.detector.precision)} precision`
                    : 'Not evaluated'
                }
                note={h.detector ? `${h.detector.caught} of ${h.detector.planted} planted anomalies found` : undefined}
              />
            </dl>

            <section className="panel">
              <div className="panel__head">
                <div className="panel__title">
                  <h2>Data quality checks</h2>
                  {h.dq.run_at && <span className="chip">{dateTime(h.dq.run_at)}</span>}
                  <InfoTip label="About the checks">
                    The latest result per check and provider. An error stops the pipeline; a warning is only reported.
                  </InfoTip>
                </div>
              </div>
              <div className="table-wrap">
                <table className="table table--stack">
                  <thead>
                    <tr>
                      <th>Check</th>
                      <th>Provider</th>
                      <th>Level</th>
                      <th>Result</th>
                      <th className="r">Rows failing</th>
                      <th>Details</th>
                    </tr>
                  </thead>
                  <tbody>
                    {checksPage.pageItems.map((c) => (
                      <tr key={`${c.provider}-${c.check_name}`}>
                        <td data-label="Check" data-title className="nowrap">{checkName(c.check_name)}</td>
                        <td data-label="Provider">{providerName(c.provider)}</td>
                        <td data-label="Level">{c.severity === 'error' ? 'Error' : 'Warning'}</td>
                        <td data-label="Result">
                          <DqStatusBadge status={c.status} />
                        </td>
                        <td data-label="Rows failing" className="r">
                          {c.failed_rows.toLocaleString('en-US')} of {c.total_rows.toLocaleString('en-US')}
                        </td>
                        <td data-label="Details" className="muted">{c.details}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
                <Pager {...checksPage.pager} />
                {data.checks.length === 0 && (
                  <EmptyState message="No checks have run yet." hint="Run the pipeline to check the data." />
                )}
              </div>
            </section>

            <section className="panel">
              <div className="panel__head">
                <div className="panel__title">
                  <h2>Pipeline runs</h2>
                  <InfoTip label="About pipeline runs">
                    Newest first: generate or import, bronze, silver, quality, gold, anomalies, evaluate, publish. Open a
                    run to see its stages. Runs are started outside the app.
                  </InfoTip>
                </div>
              </div>
              <ul className="runs">
                {runsPage.pageItems.map((r) => {
                  const open = r.run_id === shownRun
                  return (
                    <li key={r.run_id}>
                      <button
                        type="button"
                        aria-expanded={open}
                        onClick={() => setOpenRun(open ? '' : r.run_id)}
                        className="run"
                      >
                        <RunStatusBadge status={r.status} />
                        <span>{dateTime(r.started_at)}</span>
                        <span>{seconds(r.duration_seconds)}</span>
                        <span className="run__what">
                          <span>{r.providers.map(providerName).join(' + ')}</span>
                          <span>{r.generate ? 'new data generated' : 'existing data'}</span>
                          <span className="mono">{r.run_id}</span>
                        </span>
                        <span aria-hidden="true" className="muted">
                          <svg width="12" height="12" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.4" strokeLinecap="round" strokeLinejoin="round" style={{ transform: open ? 'rotate(180deg)' : 'none', transition: 'transform 160ms' }}><path d="M6 9l6 6 6-6" /></svg>
                        </span>
                      </button>
                      {open && <StageList run={r} />}
                    </li>
                  )
                })}
              </ul>
              <Pager {...runsPage.pager} />
              {data.runs.length === 0 && (
                <EmptyState message="No pipeline runs yet." hint="Start one with: docker compose run --rm pipeline" />
              )}
            </section>
          </>
        )}
      </main>
    </div>
  )
}
