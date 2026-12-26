import { useEffect, useState } from 'react'
import { Link } from 'react-router'
import { ApiError, decideRecommendation, fetchRecommendationPage } from '../api'
import { useAuth } from '../auth/AuthContext'
import { actionText, STATUS_WORD } from '../components/anomalies/recommendationText'
import { Pager } from '../components/lists/ListControls'
import { usePaged } from '../components/lists/usePaged'
import { AgentTrace } from '../components/optimisation/AgentTrace'
import { EmptyState, ErrorBox, Loading } from '../components/PageStates'
import { InfoTip } from '../components/ui/InfoTip'
import { StatefulButton } from '../components/ui/StatefulButton'
import { moneyCents, teamName } from '../format'

const errorText = (err) => (err instanceof ApiError ? err.message : "Can't reach the API")
// A failed action must not end in the button's success tick.
const mustSucceed = (ok) => {
  if (!ok) throw new Error('failed')
}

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
      return true
    } catch (err) {
      setError(errorText(err))
      setBusy(false)
      return false
    }
  }

  // Long cloud resource IDs: show the last part, the full ID on hover.
  const shortResource = rec.resource_id?.split('/').filter(Boolean).pop()

  return (
    <li className="approval">
      <div className="panel__title">
        <h3>{actionText(rec)}</h3>
        {shortResource && (
          <span className="chip mono" title={rec.resource_id}>
            {shortResource}
          </span>
        )}
      </div>
      <p className="rec__saving">
        {moneyCents(rec.estimated_savings)}
        <span>{rec.savings_period === 'month' ? 'a month' : 'once'}, estimated</span>
        {rec.savings_basis && <InfoTip label="How this amount was worked out">{rec.savings_basis}</InfoTip>}
      </p>
      <p className="muted">
        <Link to={`/optimisation?id=${encodeURIComponent(rec.anomaly_id)}`} className="link">
          {rec.anomaly_id}
        </Link>{' '}
        · drafted by {rec.created_by}
      </p>
      {rec.explanation && (
        <div className="ai-note">
          <span className="ai-note__tag" title="Written by AI. Check it against the figures.">AI</span>
          <p>{rec.explanation}</p>
        </div>
      )}
      <AgentTrace evidence={rec.evidence} action={rec.action} resourceId={rec.resource_id} />
      <label className="field">
        Reason
        <input
          className="input"
          value={reason}
          maxLength={500}
          placeholder="Needed to reject, kept in the audit log"
          onChange={(e) => setReason(e.target.value)}
        />
      </label>
      {error && (
        <p role="alert" className="alert alert--start">
          {error}
        </p>
      )}
      <div className="rec__actions">
        <StatefulButton disabled={busy || !rec.can_decide} onClick={async () => mustSucceed(await decide('approved'))}>
          Approve
        </StatefulButton>
        <button
          type="button"
          className="btn btn--danger"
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
        setDecided(recent.items.filter((r) => r.status !== 'pending').slice(0, 20))
      })
      .catch((err) => current && setError(errorText(err)))
    return () => {
      current = false
    }
  }, [isApprover, reload])

  const pendingPage = usePaged(pending ?? [], 3)
  const decidedPage = usePaged(decided, 5)

  return (
    <div className="app">
      <main className="container page">
        <div className="page-head">
          <div className="page-head__title">
            <h1>Approvals</h1>
            {user?.team_id && <span className="chip">{teamName(user.team_id)}</span>}
          </div>
        </div>

        {!isApprover && (
          <EmptyState
            message="Only team leads approve recommendations."
            hint="You can follow them on the Optimisation page."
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
                  <EmptyState message="Nothing to approve." />
                ) : (
                  <ul className="approvals">
                    {pendingPage.pageItems.map((r) => (
                      <PendingItem key={r.id} rec={r} onDecided={() => setReload((n) => n + 1)} />
                    ))}
                  </ul>
                )}
                <Pager {...pendingPage.pager} />
              </section>
            )}
            {decided.length > 0 && (
              <section className="panel" aria-label="Recently decided">
                <div className="panel__head">
                  <h2>Recently decided</h2>
                </div>
                <div className="table-wrap">
                  <table className="table table--stack">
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
                      {decidedPage.pageItems.map((r) => (
                        <tr key={r.id}>
                          <td data-label="Anomaly" className="mono">{r.anomaly_id}</td>
                          <td data-label="Action" data-title>{actionText(r)}</td>
                          <td data-label="Estimated saving" className="r">{moneyCents(r.estimated_savings)}</td>
                          <td data-label="Status">
                            {STATUS_WORD[r.status]}
                            {r.decision_note && <span className="muted"> · “{r.decision_note}”</span>}
                          </td>
                          <td data-label="Decided by" className="muted">{r.decided_by ?? '—'}</td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
                <Pager {...decidedPage.pager} />
              </section>
            )}
          </>
        )}
      </main>
    </div>
  )
}
