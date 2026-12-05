import type { Role } from '../api'
import { useAuth } from '../auth/AuthContext'
import { SystemStatus } from '../components/SystemStatus'

// What each role will be able to do (the pages arrive in the next steps).
const ROLE_INFO: Record<Role, { label: string; description: string }> = {
  admin: { label: 'Admin', description: 'Sees every team and manages users.' },
  finops: { label: 'FinOps analyst', description: 'Sees every team and approves savings recommendations.' },
  team_lead: { label: 'Team lead', description: "Sees your team's costs and submits recommendations." },
  viewer: { label: 'Viewer', description: "Read-only view of your team's costs." },
}

export function HomePage() {
  const { user, logout } = useAuth()
  if (!user) return null // RequireAuth guarantees a user; this just satisfies TypeScript
  const role = ROLE_INFO[user.role]

  return (
    <div className="min-h-screen bg-slate-50">
      <header className="border-b border-slate-200 bg-white">
        <div className="mx-auto flex max-w-5xl items-center justify-between gap-4 px-4 py-3">
          <span className="text-xl font-bold text-teal-700">CostLens</span>
          <div className="flex items-center gap-3 text-sm">
            <span className="hidden text-slate-700 sm:inline">{user.full_name}</span>
            <span className="rounded-full bg-teal-50 px-3 py-1 font-medium text-teal-800">{role.label}</span>
            <button
              type="button"
              onClick={logout}
              className="rounded-lg border border-slate-300 px-3 py-1 text-slate-700 hover:bg-slate-100"
            >
              Log out
            </button>
          </div>
        </div>
      </header>

      <main className="mx-auto max-w-5xl px-4 py-8">
        <h1 className="text-2xl font-semibold text-slate-900">Welcome, {user.full_name}</h1>
        <dl className="mt-4 grid gap-4 rounded-xl border border-slate-200 bg-white p-5 shadow-sm sm:grid-cols-3">
          <div>
            <dt className="text-xs uppercase tracking-wide text-slate-500">Email</dt>
            <dd className="mt-1 text-slate-900">{user.email}</dd>
          </div>
          <div>
            <dt className="text-xs uppercase tracking-wide text-slate-500">Role</dt>
            <dd className="mt-1 text-slate-900">{role.label}</dd>
          </div>
          <div>
            <dt className="text-xs uppercase tracking-wide text-slate-500">Team</dt>
            <dd className="mt-1 text-slate-900">{user.team_name ?? 'All teams'}</dd>
          </div>
          <p className="text-sm text-slate-600 sm:col-span-3">{role.description}</p>
        </dl>

        <h2 className="mt-8 mb-3 text-lg font-semibold text-slate-900">System status</h2>
        <SystemStatus />
      </main>
    </div>
  )
}
