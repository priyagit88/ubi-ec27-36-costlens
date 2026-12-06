import { useEffect, useState, type FormEvent } from 'react'
import {
  ApiError, fetchAnomaly, updateAnomalyStatus, type AnomalyDetail, type AnomalyStatus, type AuditEntry,
} from '../../api'
import { dateTime, moneyCents, providerName, ROLE_LABELS, shortDate, teamName } from '../../format'
import { AnomalySeriesChart } from '../charts/AnomalySeriesChart'
import { ErrorBox, Loading } from '../PageStates'
import { SeverityBadge, StatusBadge } from './Badges'

function Stat({ label, value }: { label: string; value: string }) {
  return (
    <div>
      <dt className="text-xs text-slate-500">{label}</dt>
      <dd className="mt-0.5 font-semibold text-slate-900">{value}</dd>
    </div>
  )
}

const STATUS_WORD: Record<string, string> = { open: 'Open', acknowledged: 'Acknowledged', resolved: 'Resolved' }

function statusOf(value: Record<string, unknown> | null): string {
  const status = value?.status
  return typeof status === 'string' ? (STATUS_WORD[status] ?? status) : '—'
}

// The anomaly's audit trail (decisions.md D-046): who changed the status, when, from what to what.
function History({ entries }: { entries: AuditEntry[] }) {
  return (
    <section className="border-t border-slate-100 pt-4" aria-label="Status history">
      <h3 className="text-sm font-medium text-slate-700">History</h3>
      {entries.length === 0 ? (
        <p className="mt-1 text-xs text-slate-500">No status changes yet.</p>
      ) : (
        <ol className="mt-2 space-y-2">
          {entries.map((e) => (
            <li key={e.id} className="text-xs text-slate-600">
              <span className="font-medium text-slate-900">{statusOf(e.old_value)} → {statusOf(e.new_value)}</span>
              {' '}by {e.user_name} ({ROLE_LABELS[e.user_role]}) · <time dateTime={e.created_at}>{dateTime(e.created_at)}</time>
              {e.note && <p className="mt-0.5 text-slate-500">“{e.note}”</p>}
            </li>
          ))}
        </ol>
      )}
    </section>
  )
}

// Right-hand panel for one anomaly: numbers, the series chart and (if allowed) the status form.
export function AnomalyDetailPanel({
  anomalyId,
  canEdit,
  onClose,
  onSaved,
}: {
  anomalyId: string
  canEdit: (team: string) => boolean
  onClose: () => void
  onSaved: () => void
}) {
  const [detail, setDetail] = useState<AnomalyDetail | null>(null)
  const [loadError, setLoadError] = useState<{ id: string; message: string } | null>(null)
  const [status, setStatus] = useState<AnomalyStatus>('open')
  const [note, setNote] = useState('')
  const [saving, setSaving] = useState(false)
  const [saveError, setSaveError] = useState<string | null>(null)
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
      .catch((err) => current && setLoadError({ id: anomalyId, message: err instanceof Error ? err.message : String(err) }))
    return () => {
      current = false
    }
  }, [anomalyId, attempt])

  async function handleSave(event: FormEvent) {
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
    <aside className="rounded-xl border border-slate-200 bg-white p-5 shadow-sm" aria-label="Anomaly details">
      <div className="flex items-start justify-between gap-3">
        <h2 className="font-semibold text-slate-900">Anomaly details</h2>
        <button type="button" onClick={onClose} className="text-sm text-slate-500 hover:text-slate-800">Close ✕</button>
      </div>

      {error && (
        <div className="mt-4">
          <ErrorBox title="Couldn't load this anomaly" message={error}
            onRetry={() => { setLoadError(null); setAttempt((a) => a + 1) }} />
        </div>
      )}
      {!shown && !error && <Loading />}

      {shown && (
        <div className="mt-3 space-y-5">
          <div>
            <p className="text-sm text-slate-900">
              {teamName(shown.team)} · {shown.environment} · {shown.service_name}
            </p>
            <p className="text-sm text-slate-500">
              {providerName(shown.provider)} · {shortDate(shown.usage_date)} ({shown.day_type})
            </p>
            <div className="mt-2 flex items-center gap-3">
              <SeverityBadge severity={shown.severity} />
              <StatusBadge status={shown.status} />
            </div>
          </div>

          <dl className="grid grid-cols-2 gap-3">
            <Stat label="Actual cost" value={moneyCents(shown.actual_cost)} />
            <Stat label="Expected cost" value={moneyCents(shown.expected_cost)} />
            <Stat label="Above expected"
              value={`+${moneyCents(shown.cost_delta)} (+${Math.round((shown.cost_delta / shown.expected_cost) * 100)}%)`} />
            <Stat label="z-score" value={shown.z_score.toFixed(1)} />
          </dl>

          <div>
            <p className="mb-1 text-xs text-slate-500">Daily cost of this service, ±14 days (billed)</p>
            <AnomalySeriesChart series={shown.series} spikeDay={shown.usage_date}
              actual={shown.actual_cost} expected={shown.expected_cost} />
          </div>

          <History entries={shown.history} />

          {canEdit(shown.team) ? (
            <form onSubmit={handleSave} className="space-y-3 border-t border-slate-100 pt-4">
              <label className="block text-sm font-medium text-slate-700">
                Status
                <select value={status} onChange={(e) => setStatus(e.target.value as AnomalyStatus)}
                  className="mt-1 block w-full rounded-lg border border-slate-300 px-2 py-1.5 text-sm">
                  <option value="open">Open</option>
                  <option value="acknowledged">Acknowledged</option>
                  <option value="resolved">Resolved</option>
                </select>
              </label>
              <label className="block text-sm font-medium text-slate-700">
                Note <span className="font-normal text-slate-500">(optional, max 500)</span>
                <textarea value={note} onChange={(e) => setNote(e.target.value)} maxLength={500} rows={2}
                  className="mt-1 block w-full rounded-lg border border-slate-300 px-2 py-1.5 text-sm"
                  placeholder="e.g. planned load test" />
              </label>
              {saveError && <p role="alert" className="text-sm text-red-700">{saveError}</p>}
              <button type="submit" disabled={saving}
                className="rounded-lg bg-teal-700 px-4 py-1.5 text-sm font-medium text-white hover:bg-teal-800 disabled:opacity-60">
                {saving ? 'Saving…' : 'Save status'}
              </button>
            </form>
          ) : (
            <p className="border-t border-slate-100 pt-4 text-xs text-slate-500">Your role can view but not change anomalies.</p>
          )}
        </div>
      )}
    </aside>
  )
}
