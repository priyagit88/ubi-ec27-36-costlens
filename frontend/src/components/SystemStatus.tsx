import { useEffect, useState } from 'react'
import { API_BASE_URL, fetchHealth } from '../api'

// API, database and AI model status cards from GET /health, refreshed every 10 s (step F.1; AI: D-052).

const REFRESH_MS = 10_000

type CheckState = 'checking' | 'up' | 'down' | 'no_model'

type Status = {
  info: string | null
  api: CheckState
  database: CheckState
  ai: CheckState
  error: string | null
  checkedAt: Date | null
}

function uptime(seconds: number): string {
  if (seconds < 90) return `${seconds} s`
  if (seconds < 5400) return `${Math.round(seconds / 60)} min`
  return `${(seconds / 3600).toFixed(1)} h`
}

const BADGE: Record<CheckState, { label: string; color: string }> = {
  checking: { label: 'Checking…', color: 'var(--color-muted)' },
  up: { label: 'Up', color: 'var(--color-ok)' },
  down: { label: 'Down', color: 'var(--color-critical)' },
  // Ollama runs but a model is missing, usually because the first download is still going.
  no_model: { label: 'Downloading model', color: 'var(--color-warn)' },
}

function StatusCard({ title, description, state }: { title: string; description: string; state: CheckState }) {
  const badge = BADGE[state]
  return (
    <li>
      <h3>{title}</h3>
      <span className="mark">
        <svg width="10" height="10" viewBox="0 0 10 10" aria-hidden="true">
          {state === 'up' ? <circle cx="5" cy="5" r="5" fill={badge.color} />
            : <path d="M5 0 L10 5 L5 10 L0 5 Z" fill={badge.color} />}
        </svg>
        {badge.label}
      </span>
      <p className="muted">{description}</p>
    </li>
  )
}

export function SystemStatus() {
  const [status, setStatus] = useState<Status>({
    info: null, api: 'checking', database: 'checking', ai: 'checking', error: null, checkedAt: null,
  })

  useEffect(() => {
    async function check() {
      try {
        const health = await fetchHealth()
        const parts = [
          health.version && `version ${health.version}`,
          health.uptime_seconds != null && `running for ${uptime(health.uptime_seconds)}`,
          health.database_ms != null && `database answered in ${health.database_ms} ms`,
        ].filter(Boolean)
        setStatus({ info: parts.join(', ') || null, api: 'up', database: health.database, ai: health.ai,
          error: null, checkedAt: new Date() })
      } catch (err) {
        // If the API can't be reached we also can't know the database or AI state, so all show "down".
        const message = err instanceof Error ? err.message : String(err)
        setStatus({ info: null, api: 'down', database: 'down', ai: 'down', error: message, checkedAt: new Date() })
      }
    }
    check()
    const timer = setInterval(check, REFRESH_MS)
    return () => clearInterval(timer) // stop polling when the component is removed
  }, [])

  return (
    <section aria-label="System status">
      <ul className="services">
        <StatusCard title="API" description={`FastAPI backend at ${API_BASE_URL}`} state={status.api} />
        <StatusCard title="Database" description="PostgreSQL, as reported by /health" state={status.database} />
        <StatusCard title="AI model" description="Local language models (Ollama) for the agent and chat"
          state={status.ai} />
      </ul>
      {status.error && (
        <div role="alert" className="alert alert--start">
          <span>
            Can't reach the API ({status.error}). Is the backend running? Try{' '}
            <code className="mono">docker compose up -d backend</code>.
          </span>
        </div>
      )}
      {status.ai !== 'up' && status.ai !== 'checking' && status.database === 'up' && (
        <p className="muted small">
          Degraded: costs, anomalies and budgets work, but the assistant and the agent need the AI models.
        </p>
      )}
      {status.info && <p className="muted small">API {status.info}.</p>}
      <p className="muted small">
        {status.checkedAt
          ? `Last checked ${status.checkedAt.toLocaleTimeString()}, refreshes every ${REFRESH_MS / 1000} s`
          : 'Checking…'}
      </p>
    </section>
  )
}
