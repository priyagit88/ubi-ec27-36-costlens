import { useEffect, useState } from 'react'
import { ApiError, fetchAnomaly, updateAnomalyStatus } from '../../api'
import { dateTime, moneyCents, providerName, ROLE_LABELS, shortDate, teamName } from '../../format'
import { AnomalySeriesChart } from '../charts/AnomalySeriesChart'
import { ErrorBox, Loading } from '../PageStates'
import { SeverityBadge, StatusBadge } from './Badges'
import { RecommendationSection } from './RecommendationSection'
import { SlackPreview } from './SlackPreview'

function Stat({ label, value }) {
  return (
    <div>
      <dt>{label}</dt>
      <dd>{value}</dd>
    </div>
  )
}

const STATUS_WORD = { open: 'Open', acknowledged: 'Acknowledged', resolved: 'Resolved' }

function statusOf(value) {
  const status = value?.status
  return typeof status === 'string' ? (STATUS_WORD[status] ?? status) : '—'
}

// The anomaly's audit trail (decisions.md D-046): who changed the status, when, from what to what.
function History({ entries }) {
  return (
    <section aria-label="Status history">
      <h3>History</h3>
      {entries.length === 0 ? (
        <p className="muted small">No status changes yet.</p>
      ) : (
        <ol>
          {entries.map((e) => (
            <li key={e.id} className="small">
              <span className="strong">
                {statusOf(e.old_value)} → {statusOf(e.new_value)}
              </span>{' '}
              by {e.user_name} ({ROLE_LABELS[e.user_role]}),{' '}
              <time dateTime={e.created_at}>{dateTime(e.created_at)}</time>
              {e.note && <p className="muted">“{e.note}”</p>}
            </li>
          ))}
        </ol>
      )}
    </section>
  )
}

// Right-hand panel for one anomaly: numbers, the series chart and (if allowed) the status form.
export function AnomalyDetailPanel({ anomalyId, canEdit, onClose, onSaved }) {
  const [detail, setDetail] = useState(null)
  const [loadError, setLoadError] = useState(null)
  const [status, setStatus] = useState('open')
  const [note, setNote] = useState('')
  const [saving, setSaving] = useState(false)
  const [saveError, setSaveError] = useState(null)
  const [attempt, setAttempt] = useState(0) // bumped by "Retry" to load the detail again

  useEffect(() => {
    let current = true
    fetchAnomaly(anomalyId)
      .then((d) => {
        if (!current) return
        setDetail(d)
        setStatus(d.status)
        setNote(d.note ?? '')
        setSaveError(null)
      })
      .catch(
        (err) => current && setLoadError({ id: anomalyId, message: err instanceof Error ? err.message : String(err) }),
      )
    return () => {
      current = false
    }
  }, [anomalyId, attempt])

  async function handleSave(event) {
    event.preventDefault()
    setSaving(true)
    setSaveError(null)
    try {
      await updateAnomalyStatus(anomalyId, status, note)
      // Reload the detail so the history shows the entry the server just wrote.
      setDetail(await fetchAnomaly(anomalyId))
      onSaved()
    } catch (err) {
      setSaveError(err instanceof ApiError ? err.message : "Can't reach the API")
    } finally {
      setSaving(false)
    }
  }

  const shown = detail?.anomaly_id === anomalyId ? detail : null
  const error = loadError?.id === anomalyId ? loadError.message : null

  return (
    <aside className="detail" aria-label="Anomaly details">
      <div className="detail__head">
        <h2>Anomaly details</h2>
        <button type="button" onClick={onClose} className="btn">
          Close ✕
        </button>
      </div>

      {error && (
        <ErrorBox
          title="Couldn't load this anomaly"
          message={error}
          onRetry={() => {
            setLoadError(null)
            setAttempt((a) => a + 1)
          }}
        />
      )}
      {!shown && !error && <Loading />}

      {shown && (
        <>
          <div>
            <p className="strong">
              {teamName(shown.team)} · {shown.environment} · {shown.service_name}
            </p>
            <p className="muted">
              {providerName(shown.provider)}, {shortDate(shown.usage_date)} ({shown.day_type})
            </p>
            <div className="detail__marks">
              <SeverityBadge severity={shown.severity} />
              <StatusBadge status={shown.status} />
            </div>
          </div>

          <dl className="detail__stats">
            <Stat label="Actual cost" value={moneyCents(shown.actual_cost)} />
            <Stat label="Expected cost" value={moneyCents(shown.expected_cost)} />
            <Stat
              label="Above expected"
              value={`+${moneyCents(shown.cost_delta)} (+${Math.round((shown.cost_delta / shown.expected_cost) * 100)}%)`}
            />
            <Stat label="z-score" value={shown.z_score.toFixed(1)} />
          </dl>

          <div>
            <p className="muted small">Daily cost of this service, ±14 days (billed)</p>
            <AnomalySeriesChart
              series={shown.series}
              spikeDay={shown.usage_date}
              actual={shown.actual_cost}
              expected={shown.expected_cost}
            />
          </div>

          <RecommendationSection key={shown.anomaly_id} anomalyId={shown.anomaly_id} canDraft={canEdit(shown.team)} />

          <SlackPreview key={`slack-${shown.anomaly_id}`} anomalyId={shown.anomaly_id} />

          <History entries={shown.history} />

          {canEdit(shown.team) ? (
            <form onSubmit={handleSave}>
              <label className="field">
                Status
                <select value={status} onChange={(e) => setStatus(e.target.value)} className="input">
                  <option value="open">Open</option>
                  <option value="acknowledged">Acknowledged</option>
                  <option value="resolved">Resolved</option>
                </select>
              </label>
              <label className="field">
                <span>
                  Note <span className="muted">(optional, max 500)</span>
                </span>
                <textarea
                  value={note}
                  onChange={(e) => setNote(e.target.value)}
                  maxLength={500}
                  rows={2}
                  className="input"
                  placeholder="e.g. planned load test"
                />
              </label>
              {saveError && (
                <p role="alert" className="alert alert--start">
                  {saveError}
                </p>
              )}
              <button type="submit" disabled={saving} className="btn btn--primary">
                {saving ? 'Saving…' : 'Save status'}
              </button>
            </form>
          ) : (
            <p className="muted small">Your role can view but not change anomalies.</p>
          )}
        </>
      )}
    </aside>
  )
}
