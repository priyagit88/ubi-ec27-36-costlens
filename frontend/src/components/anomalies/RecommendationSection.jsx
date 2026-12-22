import { useEffect, useState } from 'react'
import {
  ApiError,
  decideRecommendation,
  draftRecommendation,
  executeRecommendation,
  fetchRecommendations,
} from '../../api'
import { moneyCents } from '../../format'
import { actionText, STATUS_WORD } from './recommendationText'
import { AgentTrace } from '../optimisation/AgentTrace'

const message = (err) => (err instanceof ApiError ? err.message : "Can't reach the API, or it took too long")

// The latest recommendation for one anomaly: ask the agent for one, approve or reject it, run it.
// Which buttons show comes from the server (can_decide / can_execute), which also enforces the rules.
export function RecommendationSection({ anomalyId, canDraft, traceOpen = false }) {
  const [latest, setLatest] = useState(null)
  const [loaded, setLoaded] = useState(false)
  const [busy, setBusy] = useState(null)
  const [error, setError] = useState(null)
  const [reason, setReason] = useState('')

  useEffect(() => {
    let current = true
    fetchRecommendations(anomalyId)
      .then((items) => {
        if (!current) return
        setLatest(items[0] ?? null)
        setLoaded(true)
      })
      .catch((err) => current && setError(message(err)))
    return () => {
      current = false
    }
  }, [anomalyId])

  async function run(label, call) {
    setBusy(label)
    setError(null)
    try {
      setLatest(await call())
    } catch (err) {
      setError(message(err))
    } finally {
      setBusy(null)
    }
  }

  return (
    <section aria-label="Recommendation" className="rec">
      <h3>Recommendation</h3>
      {error && (
        <p role="alert" className="alert alert--start">
          {error}
        </p>
      )}

      {latest && (
        <>
          <p className="strong">{actionText(latest)}</p>
          <p className="small">
            {moneyCents(latest.estimated_savings)} {latest.savings_period === 'month' ? 'a month' : 'once'}
            {latest.action === 'investigate' ? ' at stake' : ' estimated saving'}
          </p>
          <p className="muted small">{latest.savings_basis}</p>
          <p className="small">{latest.explanation}</p>
          <p className="muted small">Explanation written by AI. Check it against the figures above.</p>
          <AgentTrace evidence={latest.evidence} open={traceOpen} />
          <p className="small">
            <span className="strong">{STATUS_WORD[latest.status]}</span>
            {latest.decided_by && ` · decided by ${latest.decided_by}`}
            {latest.decision_note && ` · “${latest.decision_note}”`}
          </p>
        </>
      )}

      {latest?.can_decide && (
        <>
          <label className="field">
            <span>
              Reason <span className="muted">(for a rejection)</span>
            </span>
            <input value={reason} onChange={(e) => setReason(e.target.value)} maxLength={500} className="input" />
          </label>
          <div className="rec__actions">
            <button
              type="button"
              disabled={busy !== null}
              className="btn btn--primary"
              onClick={() => run('Saving…', () => decideRecommendation(latest.id, 'approved', reason))}
            >
              Approve
            </button>
            <button
              type="button"
              disabled={busy !== null || !reason.trim()}
              className="btn"
              onClick={() => run('Saving…', () => decideRecommendation(latest.id, 'rejected', reason))}
            >
              Reject
            </button>
          </div>
        </>
      )}

      {latest?.can_execute && (
        <div className="rec__actions">
          <button
            type="button"
            disabled={busy !== null}
            className="btn btn--primary"
            onClick={() => run('Running…', () => executeRecommendation(latest.id))}
          >
            Carry out (simulated)
          </button>
        </div>
      )}

      {loaded && canDraft && (!latest || latest.status === 'rejected' || latest.status === 'executed') && (
        <div className="rec__actions">
          <button
            type="button"
            disabled={busy !== null}
            className="btn"
            onClick={() => run('The agent is working, about 20 seconds…', () => draftRecommendation(anomalyId))}
          >
            {latest ? 'Draft a new one' : 'Draft a recommendation'}
          </button>
        </div>
      )}
      {loaded && !latest && !canDraft && <p className="muted small">No recommendation yet.</p>}
      {busy && (
        <p role="status" className="muted small">
          {busy}
        </p>
      )}
    </section>
  )
}
