import { useEffect, useState } from 'react'
import { useSearchParams } from 'react-router'
import { ApiError, fetchAnomalies, fetchAnomaly, fetchFilterOptions, fetchRecommendationPage } from '../api'
import { useAuth } from '../auth/AuthContext'
import { AppHeader } from '../components/AppHeader'
import { SeverityBadge } from '../components/anomalies/Badges'
import { RecommendationSection } from '../components/anomalies/RecommendationSection'
import { actionText, STATUS_WORD } from '../components/anomalies/recommendationText'
import { FilterSelect, SearchBox } from '../components/lists/ListControls'
import { CommitmentSimulator } from '../components/optimisation/CommitmentSimulator'
import { EmptyState, ErrorBox, Loading } from '../components/PageStates'
import { moneyCents, providerName, shortDate, teamName } from '../format'

const STATUSES = ['pending', 'approved', 'rejected', 'executed']
const errorText = (err) => (err instanceof Error ? err.message : String(err))

// Optimisation workspace (assignment 6.1): pick an open anomaly, let the Optimisation Agent investigate it,
// read its step trace and evidence, and follow every recommendation to its decision. Plus the commitment
// discount simulator (FR-S01). Approving happens on the Approvals page, for team leads only.
export function OptimisationPage() {
  const { user, logout } = useAuth()
  const [params, setParams] = useSearchParams()
  const selectedId = params.get('id')
  const [q, setQ] = useState('')
  const [anomalies, setAnomalies] = useState(null)
  const [anomalyError, setAnomalyError] = useState(null)
  const [recStatus, setRecStatus] = useState(undefined)
  const [recs, setRecs] = useState(null)
  const [recError, setRecError] = useState(null)
  const [providers, setProviders] = useState([])
  const [reload, setReload] = useState(0)
  const [picked, setPicked] = useState(null)

  const canDraft = (team) =>
    user?.role === 'admin' || user?.role === 'finops' || (user?.role === 'team_lead' && user.team_id === team)

  useEffect(() => {
    fetchFilterOptions()
      .then((o) => setProviders(o.providers))
      .catch(() => setProviders([]))
  }, [])

  useEffect(() => {
    let current = true
    fetchAnomalies({ status: 'open', q: q || undefined, limit: '50' })
      .then((page) => {
        if (current) {
          setAnomalies(page)
          setAnomalyError(null)
        }
      })
      .catch((err) => {
        if (!current) return
        if (err instanceof ApiError && err.status === 401) logout()
        setAnomalyError(errorText(err))
      })
    return () => {
      current = false
    }
  }, [q, reload, logout])

  useEffect(() => {
    let current = true
    fetchRecommendationPage({ status: recStatus, limit: '20' })
      .then((page) => {
        if (current) {
          setRecs(page)
          setRecError(null)
        }
      })
      .catch((err) => current && setRecError(errorText(err)))
    return () => {
      current = false
    }
  }, [recStatus, reload, selectedId])

  function select(id) {
    const next = new URLSearchParams(params)
    if (id) next.set('id', id)
    else next.delete('id')
    setParams(next)
  }

  // The chosen anomaly may be outside the open list (picked from the recommendations table): load it.
  useEffect(() => {
    let current = true
    if (selectedId)
      fetchAnomaly(selectedId)
        .then((a) => current && setPicked(a))
        .catch(() => current && setPicked(null))
    return () => {
      current = false
    }
  }, [selectedId])
  const selected =
    picked?.anomaly_id === selectedId ? picked : anomalies?.items.find((a) => a.anomaly_id === selectedId)

  return (
    <div className="app">
      <AppHeader />
      <main className="container page">
        <div className="page-head">
          <div className="page-head__title">
            <h1>Optimisation workspace</h1>
            <p className="muted">
              The agent investigates an anomaly with its tools and drafts an action. Only the team's lead can approve
              it.
            </p>
          </div>
        </div>

        <div className="workspace">
          <section className="panel" aria-label="Open anomalies">
            <div className="panel__head">
              <h2>Open anomalies</h2>
            </div>
            <SearchBox label="Search" placeholder="Service, team or ID" value={q} onSearch={setQ} />
            {anomalyError && (
              <ErrorBox
                title="Couldn't load anomalies"
                message={anomalyError}
                onRetry={() => setReload((r) => r + 1)}
              />
            )}
            {!anomalies && !anomalyError && <Loading label="Loading anomalies…" />}
            {anomalies && anomalies.items.length === 0 && (
              <EmptyState
                message="No open anomalies."
                hint={q ? 'Try another search.' : 'Every cost spike has been reviewed.'}
              />
            )}
            {anomalies && anomalies.items.length > 0 && (
              <ul className="picklist">
                {anomalies.items.map((a) => (
                  <li key={a.anomaly_id}>
                    <button
                      type="button"
                      aria-current={a.anomaly_id === selectedId}
                      onClick={() => select(a.anomaly_id)}
                    >
                      <span className="strong">{a.service_name}</span>
                      <SeverityBadge severity={a.severity} />
                      <span className="muted small">
                        {teamName(a.team)} · {providerName(a.provider)} · {shortDate(a.usage_date)}
                      </span>
                      <span className="small">{moneyCents(a.actual_cost)}</span>
                    </button>
                  </li>
                ))}
              </ul>
            )}
            {anomalies && anomalies.total > anomalies.items.length && (
              <p className="muted small">
                Showing the newest {anomalies.items.length} of {anomalies.total}. Search to narrow.
              </p>
            )}
          </section>

          <section className="panel" aria-label="Agent">
            {!selectedId && (
              <EmptyState
                message="Pick an anomaly on the left."
                hint="Then ask the agent for a recommendation. Its step trace shows every tool it used."
              />
            )}
            {selectedId && (
              <div className="stack">
                <div className="panel__head">
                  <div className="panel__title">
                    <h2>{selected ? `${selected.service_name}, ${teamName(selected.team)}` : selectedId}</h2>
                    {selected && (
                      <p className="muted small">
                        {providerName(selected.provider)} · {selected.environment} · {shortDate(selected.usage_date)} ·{' '}
                        {moneyCents(selected.actual_cost)} against {moneyCents(selected.expected_cost)} expected
                      </p>
                    )}
                  </div>
                  <a className="btn" href={`/anomalies?id=${encodeURIComponent(selectedId)}`}>
                    Open anomaly
                  </a>
                </div>
                <RecommendationSection
                  key={selectedId}
                  anomalyId={selectedId}
                  canDraft={selected ? canDraft(selected.team) : false}
                  traceOpen
                />
              </div>
            )}
          </section>
        </div>

        <section className="panel" aria-label="Recommendations">
          <div className="panel__head">
            <div className="panel__title">
              <h2>Recommendations</h2>
              <p className="muted small">{recs ? `${recs.total} in total` : ''}</p>
            </div>
            <FilterSelect
              label="Status"
              value={recStatus}
              options={STATUSES}
              allLabel="All statuses"
              format={(s) => STATUS_WORD[s]}
              onChange={(v) => setRecStatus(v)}
            />
          </div>
          {recError && (
            <ErrorBox
              title="Couldn't load recommendations"
              message={recError}
              onRetry={() => setReload((r) => r + 1)}
            />
          )}
          {!recs && !recError && <Loading label="Loading recommendations…" />}
          {recs && recs.items.length === 0 && (
            <EmptyState message="No recommendations yet." hint="Pick an anomaly above and ask the agent for one." />
          )}
          {recs && recs.items.length > 0 && (
            <div className="table-wrap">
              <table className="table">
                <thead>
                  <tr>
                    <th>Anomaly</th>
                    <th>Team</th>
                    <th>Action</th>
                    <th className="r">Estimated saving</th>
                    <th>Status</th>
                    <th>Drafted by</th>
                  </tr>
                </thead>
                <tbody>
                  {recs.items.map((r) => (
                    <tr key={r.id}>
                      <td>
                        <button type="button" className="link" onClick={() => select(r.anomaly_id)}>
                          {r.anomaly_id}
                        </button>
                      </td>
                      <td>{teamName(r.team)}</td>
                      <td>{actionText(r)}</td>
                      <td className="r">
                        {moneyCents(r.estimated_savings)}{' '}
                        <span className="muted small">{r.savings_period === 'month' ? 'a month' : 'once'}</span>
                      </td>
                      <td>{STATUS_WORD[r.status]}</td>
                      <td className="muted">{r.created_by}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </section>

        <CommitmentSimulator providers={providers} />
      </main>
    </div>
  )
}
