import { useEffect, useState } from 'react'
import { API_BASE_URL, fetchHealth } from './api'

// Status page (Step F.1): shows whether the API and the database are reachable, refreshed every 10 s.
// Later steps replace this with the login page and the dashboard.

const REFRESH_MS = 10_000

type CheckState = 'checking' | 'up' | 'down'

type Status = {
  api: CheckState
  database: CheckState
  error: string | null
  checkedAt: Date | null
}

const BADGE: Record<CheckState, { label: string; className: string }> = {
  checking: { label: 'Checking…', className: 'bg-slate-100 text-slate-600' },
  up: { label: 'Up', className: 'bg-emerald-100 text-emerald-800' },
  down: { label: 'Down', className: 'bg-red-100 text-red-800' },
}

function StatusCard({ title, description, state }: { title: string; description: string; state: CheckState }) {
  const badge = BADGE[state]
  return (
    <div className="rounded-xl border border-slate-200 bg-white p-5 shadow-sm">
      <div className="flex items-center justify-between gap-4">
        <h2 className="text-lg font-semibold text-slate-900">{title}</h2>
        <span className={`rounded-full px-3 py-1 text-sm font-medium ${badge.className}`}>{badge.label}</span>
      </div>
      <p className="mt-2 text-sm text-slate-500">{description}</p>
    </div>
  )
}

export default function App() {
  const [status, setStatus] = useState<Status>({
    api: 'checking',
    database: 'checking',
    error: null,
    checkedAt: null,
  })

  useEffect(() => {
    async function check() {
      try {
        const health = await fetchHealth()
        setStatus({ api: 'up', database: health.database, error: null, checkedAt: new Date() })
      } catch (err) {
        // If the API can't be reached we also can't know the database state, so both show "down".
        const message = err instanceof Error ? err.message : String(err)
        setStatus({ api: 'down', database: 'down', error: message, checkedAt: new Date() })
      }
    }
    check()
    const timer = setInterval(check, REFRESH_MS)
    return () => clearInterval(timer) // stop polling when the page is closed
  }, [])

  return (
    <main className="min-h-screen bg-slate-50 px-4 py-10">
      <div className="mx-auto max-w-3xl">
        <header>
          <h1 className="text-3xl font-bold text-teal-700">CostLens</h1>
          <p className="mt-1 text-slate-600">Multi-cloud FinOps cost intelligence</p>
        </header>

        <section className="mt-8 grid gap-4 sm:grid-cols-2" aria-label="System status">
          <StatusCard title="API" description={`FastAPI backend at ${API_BASE_URL}`} state={status.api} />
          <StatusCard title="Database" description="PostgreSQL, as reported by /health" state={status.database} />
        </section>

        {status.error && (
          <div role="alert" className="mt-4 rounded-lg border border-red-200 bg-red-50 p-4 text-sm text-red-800">
            Can't reach the API ({status.error}). Is the backend running? Try{' '}
            <code className="font-mono">docker compose up -d backend</code>.
          </div>
        )}

        <p className="mt-6 text-xs text-slate-500">
          {status.checkedAt
            ? `Last checked ${status.checkedAt.toLocaleTimeString()} · refreshes every ${REFRESH_MS / 1000} s`
            : 'Checking…'}
        </p>
      </div>
    </main>
  )
}
