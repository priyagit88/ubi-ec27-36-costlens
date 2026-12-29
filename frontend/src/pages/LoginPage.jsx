import { useState } from 'react'
import { Navigate, useLocation, useNavigate } from 'react-router'
import { ApiError } from '../api'
import { useAuth } from '../auth/AuthContext'
import { BrandMark } from '../components/AppHeader'
import { GlowInput } from '../components/ui/GlowInput'
import { InfoTip } from '../components/ui/InfoTip'
import { Spotlight } from '../components/ui/Spotlight'

// Seeded demo accounts (backend/app/seed.py). Clicking one fills in the email.
const DEMO_ACCOUNTS = [
  { email: 'finops@costlens.example', label: 'FinOps' },
  { email: 'lead.data-platform@costlens.example', label: 'Team lead' },
  { email: 'viewer.checkout@costlens.example', label: 'Viewer' },
  { email: 'admin@costlens.example', label: 'Admin' },
]

const ICON = {
  width: 18,
  height: 18,
  viewBox: '0 0 24 24',
  fill: 'none',
  stroke: 'currentColor',
  strokeWidth: 1.8,
  strokeLinecap: 'round',
  strokeLinejoin: 'round',
  'aria-hidden': true,
}
const Eye = () => (
  <svg {...ICON}>
    <path d="M2 12s3.6-7 10-7 10 7 10 7-3.6 7-10 7S2 12 2 12Z" />
    <circle cx="12" cy="12" r="3" />
  </svg>
)
const EyeOff = () => (
  <svg {...ICON}>
    <path d="M3 3l18 18" />
    <path d="M10.6 6.1A9.8 9.8 0 0 1 12 6c6.4 0 10 6 10 6a17 17 0 0 1-3.3 3.9M6.7 7.7A16.6 16.6 0 0 0 2 12s3.6 6 10 6c1.6 0 3-.4 4.3-1" />
    <path d="M9.9 9.9a3 3 0 0 0 4.2 4.2" />
  </svg>
)

export function LoginPage() {
  const { user, login } = useAuth()
  const navigate = useNavigate()
  const location = useLocation()
  const [email, setEmail] = useState('')
  const [password, setPassword] = useState('')
  const [error, setError] = useState(null)
  const [submitting, setSubmitting] = useState(false)
  const [showPassword, setShowPassword] = useState(false)

  // Where to go after login: the page that sent us here, or home.
  const from = location.state?.from ?? '/'

  if (user) return <Navigate to={from} replace />

  async function handleSubmit(event) {
    event.preventDefault()
    setError(null)
    setSubmitting(true)
    try {
      await login(email, password)
      navigate(from, { replace: true })
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Can't reach the API. Is the backend running?")
    } finally {
      setSubmitting(false)
    }
  }

  return (
    <div className="signin-page">
      <Spotlight />
      <main className="signin">
        <div className="signin__brand">
          <BrandMark size={22} />
          <h1>CostLens</h1>
          <p className="signin__tagline">Every cloud bill, one clear view.</p>
        </div>

        <form onSubmit={handleSubmit}>
          <label htmlFor="email" className="field">
            Email
          </label>
          <GlowInput
            id="email"
            type="email"
            autoComplete="username"
            placeholder="you@company.com"
            required
            value={email}
            onChange={(e) => setEmail(e.target.value)}
          />

          <label htmlFor="password" className="field">
            Password
          </label>
          <div className="password">
            <GlowInput
              id="password"
              type={showPassword ? 'text' : 'password'}
              autoComplete="current-password"
              required
              value={password}
              onChange={(e) => setPassword(e.target.value)}
            >
              <button
                type="button"
                className="password__toggle"
                aria-pressed={showPassword}
                aria-label={showPassword ? 'Hide password' : 'Show password'}
                onClick={() => setShowPassword((v) => !v)}
              >
                {showPassword ? <EyeOff /> : <Eye />}
              </button>
            </GlowInput>
          </div>

          {error && (
            <p role="alert" className="alert alert--start">
              {error}
            </p>
          )}

          <button type="submit" disabled={submitting} className="btn btn--primary">
            {submitting ? 'Signing in…' : 'Sign in'}
          </button>
        </form>

        <div className="demo">
          <p className="demo__title">
            Demo accounts{' '}
            <InfoTip label="Demo password">The password is the DEMO_USER_PASSWORD value in .env.</InfoTip>
          </p>
          <ul className="demo__list">
            {DEMO_ACCOUNTS.map((account) => (
              <li key={account.email}>
                <button
                  type="button"
                  title={account.email}
                  aria-pressed={email === account.email}
                  onClick={() => setEmail(account.email)}
                >
                  {account.label}
                </button>
              </li>
            ))}
          </ul>
        </div>
      </main>
    </div>
  )
}
