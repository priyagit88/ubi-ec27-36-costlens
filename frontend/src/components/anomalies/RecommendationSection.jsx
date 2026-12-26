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
import { InfoTip } from '../ui/InfoTip'
import { DotsLoader } from '../ui/Loaders'
import { StatefulButton } from '../ui/StatefulButton'

// A failed action must not end in the button's success tick.
const mustSucceed = (ok) => {
  if (!ok) throw new Error('failed')
}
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
      return true
    } catch (err) {
      setError(message(err))
      return false
    } finally {
      setBusy(null)
    }
  }

  return (
    <section aria-label="Recommendation" className="rec">
      <div className="panel__title">
        <h3>Recommendation</h3>
        {latest && <span className="chip">{STATUS_WORD[latest.status]}</span>}
      </div>
      {error && (
        <p role="alert" className="alert alert--start">
          {error}
        </p>
      )}

      {latest && (
        <>
          <p className="strong">{actionText(latest)}</p>
          <p className="rec__saving">
            {moneyCents(latest.estimated_savings)}
            <span>
              {latest.savings_period === 'month' ? 'a month' : 'once'}
              {latest.action === 'investigate' ? ', at stake' : ', estimated saving'}
            </span>
            {latest.savings_basis && <InfoTip label="How this amount was worked out">{latest.savings_basis}</InfoTip>}
          </p>
          {latest.explanation && (
            <div className="ai-note">
              <span className="ai-note__tag" title="Written by AI. Check it against the figures.">AI</span>
              <p>{latest.explanation}</p>
            </div>
          )}
          <AgentTrace
            evidence={latest.evidence}
            action={latest.action}
            resourceId={latest.resource_id}
            open={traceOpen}
          />
          {(latest.decided_by || latest.decision_note) && (
            <p className="muted">
              {latest.decided_by && `Decided by ${latest.decided_by}`}
              {latest.decision_note && ` · “${latest.decision_note}”`}
            </p>
          )}
        </>
      )}

      {latest?.can_decide && (
        <>
          <label className="field">
            Reason
            <input
              value={reason}
              onChange={(e) => setReason(e.target.value)}
              maxLength={500}
              className="input"
              placeholder="Needed to reject"
            />
          </label>
          <div className="rec__actions">
            <StatefulButton
              disabled={busy !== null}
              onClick={async () => mustSucceed(await run('saving', () => decideRecommendation(latest.id, 'approved', reason)))}
            >
              Approve
            </StatefulButton>
            <button
              type="button"
              disabled={busy !== null || !reason.trim()}
              className="btn btn--danger"
              onClick={() => run('saving', () => decideRecommendation(latest.id, 'rejected', reason))}
            >
              Reject
            </button>
          </div>
        </>
      )}

      {latest?.can_execute && (
        <div className="rec__actions">
          <StatefulButton
            disabled={busy !== null}
            onClick={async () => mustSucceed(await run('running', () => executeRecommendation(latest.id)))}
          >
            Carry out (simulated)
          </StatefulButton>
        </div>
      )}

      {loaded && canDraft && (!latest || latest.status === 'rejected' || latest.status === 'executed') && (
        <div className="rec__actions">
          <button
            type="button"
            disabled={busy !== null}
            className="btn btn--accent"
            onClick={() => run('drafting', () => draftRecommendation(anomalyId))}
          >
            {latest ? 'Draft a new one' : 'Draft a recommendation'}
          </button>
        </div>
      )}
      {loaded && !latest && !canDraft && <p className="muted">No recommendation yet.</p>}
      {busy === 'drafting' && <DotsLoader label="The agent is investigating, about 30 seconds…" />}
    </section>
  )
}
