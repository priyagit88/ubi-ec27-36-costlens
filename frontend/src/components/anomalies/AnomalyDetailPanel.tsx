import { useEffect, useState, type FormEvent } from 'react'
import { ApiError, fetchAnomaly, updateAnomalyStatus, type AnomalyDetail, type AnomalyStatus } from '../../api'
import { moneyCents, providerName, shortDate, teamName } from '../../format'
import { AnomalySeriesChart } from '../charts/AnomalySeriesChart'
import { SeverityBadge, StatusBadge } from './Badges'

function Stat({ label, value }: { label: string; value: string }) {
  return (
    <div>
      <dt className="text-xs text-slate-500">{label}</dt>
      <dd className="mt-0.5 font-semibold text-slate-900">{value}</dd>
    </div>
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
  }, [anomalyId])

  async function handleSave(event: FormEvent) {
    event.preventDefault()
    setSaving(true)
    setSaveError(null)
    try {
      const updated = await updateAnomalyStatus(anomalyId, status, note)
      setDetail((d) => (d ? { ...d, ...updated } : d))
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

      {error && <p role="alert" className="mt-4 rounded-lg bg-red-50 p-3 text-sm text-red-800">{error}</p>}
      {!shown && !error && <p className="mt-6 text-sm text-slate-500">Loading…</p>}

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

          {shown.status_updated_by && (
            <p className="text-xs text-slate-500">
              {shown.status} by {shown.status_updated_by}
              {shown.status_updated_at && ` on ${new Date(shown.status_updated_at).toLocaleString()}`}
              {shown.note && <>: “{shown.note}”</>}
            </p>
          )}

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
