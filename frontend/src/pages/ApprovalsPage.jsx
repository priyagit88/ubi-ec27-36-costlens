import { useEffect, useState } from 'react'
import { Link } from 'react-router'
import { ApiError, decideRecommendation, fetchRecommendationPage } from '../api'
import { useAuth } from '../auth/AuthContext'
import { AppHeader } from '../components/AppHeader'
import { actionText, STATUS_WORD } from '../components/anomalies/recommendationText'
import { AgentTrace } from '../components/optimisation/AgentTrace'
import { EmptyState, ErrorBox, Loading } from '../components/PageStates'
import { moneyCents, teamName } from '../format'

const errorText = (err) => (err instanceof ApiError ? err.message : "Can't reach the API")

function PendingItem({ rec, onDecided }) {
  const [reason, setReason] = useState('')
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState(null)

  async function decide(decision) {
    setBusy(true)
    setError(null)
    try {
      await decideRecommendation(rec.id, decision, reason)
      onDecided()
    } catch (err) {
      setError(errorText(err))
      setBusy(false)
    }
  }

  return (
    <li className="approval">
      <p className="strong">
        {actionText(rec)}
        {rec.resource_id && <span className="muted mono"> {rec.resource_id}</span>}
      </p>
      <p className="small">
        {moneyCents(rec.estimated_savings)} {rec.savings_period === 'month' ? 'a month' : 'once'} estimated ·{' '}
        <Link to={`/optimisation?id=${encodeURIComponent(rec.anomaly_id)}`} className="link">
          anomaly {rec.anomaly_id}
        </Link>{' '}
        · drafted by {rec.created_by}
      </p>
      <p className="muted small">{rec.savings_basis}</p>
      <p className="small">{rec.explanation}</p>
      <AgentTrace evidence={rec.evidence} />
      <label className="field">
        <span>
          Reason <span className="muted">(needed to reject, kept in the audit log)</span>
        </span>
        <input className="input" value={reason} maxLength={500} onChange={(e) => setReason(e.target.value)} />
      </label>
      {error && (
        <p role="alert" className="alert alert--start">
          {error}
        </p>
      )}
      <div className="rec__actions">
        <button
          type="button"
          className="btn btn--primary"
          disabled={busy || !rec.can_decide}
          onClick={() => void decide('approved')}
        >
          Approve
        </button>
        <button
          type="button"
          className="btn"
          disabled={busy || !rec.can_decide || !reason.trim()}
          onClick={() => void decide('rejected')}
        >
          Reject
        </button>
      </div>
    </li>
  )
}

// Approval (assignment 6.1, role-aware): the team lead's queue of drafted actions for their team. The
// server enforces the same rule (403 for any other role, AC-07) and writes every decision to the audit log.
export function ApprovalsPage() {
  const { user } = useAuth()
  const isApprover = user?.role === 'team_lead'
  const [pending, setPending] = useState(null)
  const [decided, setDecided] = useState([])
  const [error, setError] = useState(null)
  const [reload, setReload] = useState(0)

  useEffect(() => {
    if (!isApprover) return
    let current = true
    Promise.all([
      fetchRecommendationPage({ status: 'pending', limit: '100' }),
      fetchRecommendationPage({ limit: '30' }),
    ])
      .then(([open, recent]) => {
        if (!current) return
        setError(null)
        setPending(open.items)
        setDecided(recent.items.filter((r) => r.status !== 'pending').slice(0, 10))
      })
      .catch((err) => current && setError(errorText(err)))
    return () => {
      current = false
    }
  }, [isApprover, reload])

  return (
    <div className="app">
      <AppHeader />
      <main className="container page">
        <div className="page-head">
          <div className="page-head__title">
            <h1>Approvals</h1>
            {user?.team_id && (
              <p className="muted">Recommendations for {teamName(user.team_id)} waiting for your decision.</p>
            )}
          </div>
        </div>

        {!isApprover && (
          <EmptyState
            message="Only team leads approve recommendations."
            hint="Your role can follow recommendations in the Optimisation workspace."
          />
        )}

        {isApprover && (
          <>
            {error && (
              <ErrorBox
                title="Couldn't load the approval queue"
                message={error}
                onRetry={() => setReload((r) => r + 1)}
              />
            )}
            {!pending && !error && <Loading label="Loading the approval queue…" />}
            {pending && (
              <section className="panel" aria-label="Waiting for approval">
                <div className="panel__head">
                  <h2>Waiting for you ({pending.length})</h2>
                </div>
                {pending.length === 0 ? (
                  <EmptyState
                    message="Nothing to approve."
                    hint="New drafts from the Optimisation Agent appear here."
                  />
                ) : (
                  <ul className="rows">
                    {pending.map((r) => (
                      <PendingItem key={r.id} rec={r} onDecided={() => setReload((n) => n + 1)} />
                    ))}
                  </ul>
                )}
              </section>
            )}
            {decided.length > 0 && (
              <section className="panel" aria-label="Recently decided">
                <div className="panel__head">
                  <h2>Recently decided</h2>
                </div>
                <div className="table-wrap">
                  <table className="table">
                    <thead>
                      <tr>
                        <th>Anomaly</th>
                        <th>Action</th>
                        <th className="r">Estimated saving</th>
                        <th>Status</th>
                        <th>Decided by</th>
                      </tr>
                    </thead>
                    <tbody>
                      {decided.map((r) => (
                        <tr key={r.id}>
                          <td className="mono">{r.anomaly_id}</td>
                          <td>{actionText(r)}</td>
                          <td className="r">{moneyCents(r.estimated_savings)}</td>
                          <td>
                            {STATUS_WORD[r.status]}
                            {r.decision_note && <span className="muted"> · “{r.decision_note}”</span>}
                          </td>
                          <td className="muted">{r.decided_by ?? '—'}</td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              </section>
            )}
          </>
        )}
      </main>
    </div>
  )
}
