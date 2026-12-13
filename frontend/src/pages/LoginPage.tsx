import { useState, type FormEvent } from 'react'
import { Navigate, useLocation, useNavigate } from 'react-router'
import { ApiError } from '../api'
import { useAuth } from '../auth/AuthContext'

// Seeded demo accounts (backend/app/seed.py). Clicking one fills in the email.
const DEMO_ACCOUNTS = [
  { email: 'admin@costlens.example', label: 'Admin' },
  { email: 'finops@costlens.example', label: 'FinOps analyst' },
  { email: 'lead.payments@costlens.example', label: 'Team lead, Payments' },
  { email: 'viewer.checkout@costlens.example', label: 'Viewer, Checkout' },
]

export function LoginPage() {
  const { user, login } = useAuth()
  const navigate = useNavigate()
  const location = useLocation()
  const [email, setEmail] = useState('')
  const [password, setPassword] = useState('')
  const [error, setError] = useState<string | null>(null)
  const [submitting, setSubmitting] = useState(false)

  // Where to go after login: the page that sent us here, or home.
  const from = (location.state as { from?: string } | null)?.from ?? '/'

  if (user) return <Navigate to={from} replace />

  async function handleSubmit(event: FormEvent) {
    event.preventDefault()
    setError(null)
    setSubmitting(true)
    try {
      await login(email, password)
      navigate(from, { replace: true })
    } catch (err) {
      setError(
        err instanceof ApiError ? err.message : "Can't reach the API. Is the backend running?",
      )
    } finally {
      setSubmitting(false)
    }
  }

  return (
    <main className="signin">
      <div>
        <h1>CostLens</h1>
        <p className="muted">Multi-cloud FinOps cost intelligence</p>
      </div>

      <form onSubmit={handleSubmit}>
        <h2>Sign in</h2>

        <label htmlFor="email" className="field">Email</label>
        <input id="email" type="email" autoComplete="username" required value={email}
          onChange={(e) => setEmail(e.target.value)} className="input" />

        <label htmlFor="password" className="field">Password</label>
        <input id="password" type="password" autoComplete="current-password" required value={password}
          onChange={(e) => setPassword(e.target.value)} className="input" />

        {error && (
          <p role="alert" className="alert alert--start">{error}</p>
        )}

        <button type="submit" disabled={submitting} className="btn btn--primary">
          {submitting ? 'Signing in…' : 'Sign in'}
        </button>
      </form>

      <div>
        <p className="strong">Demo accounts</p>
        <p className="muted">
          Password: the <code className="mono">DEMO_USER_PASSWORD</code> value in <code className="mono">.env</code>
        </p>
        <ul>
          {DEMO_ACCOUNTS.map((account) => (
            <li key={account.email}>
              <button type="button" onClick={() => setEmail(account.email)} className="link">
                {account.email}
              </button>
              <span className="muted small">{account.label}</span>
            </li>
          ))}
        </ul>
      </div>
    </main>
  )
}
