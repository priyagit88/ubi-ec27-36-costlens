import { useAuth } from '../auth/AuthContext'
import { SystemStatus } from '../components/SystemStatus'
import { ROLE_LABELS } from '../format'

// What each role can do in CostLens.
const ROLE_DESCRIPTIONS = {
  admin: 'Sees every team and manages users.',
  finops: 'Sees every team and drafts savings recommendations.',
  team_lead: "Sees your team's costs and approves or rejects its recommendations.",
  viewer: "Read-only view of your team's costs.",
}

// Who is logged in + system status (the former home page of step B.5 + F.2).
export function AccountPage() {
  const { user } = useAuth()
  if (!user) return null // RequireAuth guarantees a user; this is only a safety net

  return (
    <div className="app">
      <main className="container page">
        <div className="page-head">
          <div className="page-head__title">
            <h1>{user.full_name}</h1>
            <span className="chip chip--accent">{ROLE_LABELS[user.role]}</span>
          </div>
        </div>
        <section className="panel">
          <dl className="rows">
            <div>
              <dt>Email</dt>
              <dd>{user.email}</dd>
            </div>
            <div>
              <dt>Role</dt>
              <dd>{ROLE_LABELS[user.role]}</dd>
            </div>
            <div>
              <dt>Team</dt>
              <dd>{user.team_name ?? 'All teams'}</dd>
            </div>
          </dl>
        </section>
        <p className="muted">{ROLE_DESCRIPTIONS[user.role]}</p>

        <section className="panel">
          <div className="panel__head">
            <h2>System status</h2>
          </div>
          <SystemStatus />
        </section>
      </main>
    </div>
  )
}
