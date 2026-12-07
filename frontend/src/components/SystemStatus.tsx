import { useEffect, useState } from 'react'
import { API_BASE_URL, fetchHealth } from '../api'

// API, database and AI model status cards from GET /health, refreshed every 10 s (step F.1; AI: D-052).

const REFRESH_MS = 10_000

type CheckState = 'checking' | 'up' | 'down' | 'no_model'

type Status = {
  api: CheckState
  database: CheckState
  ai: CheckState
  error: string | null
  checkedAt: Date | null
}

const BADGE: Record<CheckState, { label: string; className: string }> = {
  checking: { label: 'Checking…', className: 'bg-slate-100 text-slate-600' },
  up: { label: 'Up', className: 'bg-emerald-100 text-emerald-800' },
  down: { label: 'Down', className: 'bg-red-100 text-red-800' },
  // Ollama runs but a model is missing, usually because the first download is still going.
  no_model: { label: 'Downloading model', className: 'bg-amber-100 text-amber-900' },
}

function StatusCard({ title, description, state }: { title: string; description: string; state: CheckState }) {
  const badge = BADGE[state]
  return (
    <div className="rounded-xl border border-slate-200 bg-white p-5 shadow-sm">
      <div className="flex items-center justify-between gap-4">
        <h3 className="text-lg font-semibold text-slate-900">{title}</h3>
        <span className={`rounded-full px-3 py-1 text-sm font-medium ${badge.className}`}>{badge.label}</span>
      </div>
      <p className="mt-2 text-sm text-slate-500">{description}</p>
    </div>
  )
}

export function SystemStatus() {
  const [status, setStatus] = useState<Status>({
    api: 'checking', database: 'checking', ai: 'checking', error: null, checkedAt: null,
  })

  useEffect(() => {
    async function check() {
      try {
        const health = await fetchHealth()
        setStatus({ api: 'up', database: health.database, ai: health.ai, error: null, checkedAt: new Date() })
      } catch (err) {
        // If the API can't be reached we also can't know the database or AI state, so all show "down".
        const message = err instanceof Error ? err.message : String(err)
        setStatus({ api: 'down', database: 'down', ai: 'down', error: message, checkedAt: new Date() })
      }
    }
    check()
    const timer = setInterval(check, REFRESH_MS)
    return () => clearInterval(timer) // stop polling when the component is removed
  }, [])

  return (
    <section aria-label="System status">
      <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
        <StatusCard title="API" description={`FastAPI backend at ${API_BASE_URL}`} state={status.api} />
        <StatusCard title="Database" description="PostgreSQL, as reported by /health" state={status.database} />
        <StatusCard title="AI model" description="Local language models (Ollama) for the agent and chat"
          state={status.ai} />
      </div>
      {status.error && (
        <div role="alert" className="mt-4 rounded-lg border border-red-200 bg-red-50 p-4 text-sm text-red-800">
          Can't reach the API ({status.error}). Is the backend running? Try{' '}
          <code className="font-mono">docker compose up -d backend</code>.
        </div>
      )}
      <p className="mt-3 text-xs text-slate-500">
        {status.checkedAt
          ? `Last checked ${status.checkedAt.toLocaleTimeString()} · refreshes every ${REFRESH_MS / 1000} s`
          : 'Checking…'}
      </p>
    </section>
  )
}
