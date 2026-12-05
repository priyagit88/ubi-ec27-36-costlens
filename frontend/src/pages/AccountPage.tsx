import type { Role } from '../api'
import { useAuth } from '../auth/AuthContext'
import { AppHeader } from '../components/AppHeader'
import { SystemStatus } from '../components/SystemStatus'
import { ROLE_LABELS } from '../format'

// What each role can do in CostLens.
const ROLE_DESCRIPTIONS: Record<Role, string> = {
  admin: 'Sees every team and manages users.',
  finops: 'Sees every team and approves savings recommendations.',
  team_lead: "Sees your team's costs and submits recommendations.",
  viewer: "Read-only view of your team's costs.",
}

// Who is logged in + system status (the former home page of step B.5 + F.2).
export function AccountPage() {
  const { user } = useAuth()
  if (!user) return null // RequireAuth guarantees a user; this just satisfies TypeScript

  return (
    <div className="min-h-screen bg-slate-50">
      <AppHeader />
      <main className="mx-auto max-w-7xl px-4 py-6">
        <h1 className="text-2xl font-semibold text-slate-900">{user.full_name}</h1>
        <dl className="mt-4 grid gap-4 rounded-xl border border-slate-200 bg-white p-5 shadow-sm sm:grid-cols-3">
          <div>
            <dt className="text-xs uppercase tracking-wide text-slate-500">Email</dt>
            <dd className="mt-1 text-slate-900">{user.email}</dd>
          </div>
          <div>
            <dt className="text-xs uppercase tracking-wide text-slate-500">Role</dt>
            <dd className="mt-1 text-slate-900">{ROLE_LABELS[user.role]}</dd>
          </div>
          <div>
            <dt className="text-xs uppercase tracking-wide text-slate-500">Team</dt>
            <dd className="mt-1 text-slate-900">{user.team_name ?? 'All teams'}</dd>
          </div>
          <p className="text-sm text-slate-600 sm:col-span-3">{ROLE_DESCRIPTIONS[user.role]}</p>
        </dl>

        <h2 className="mt-8 mb-3 text-lg font-semibold text-slate-900">System status</h2>
        <SystemStatus />
      </main>
    </div>
  )
}
