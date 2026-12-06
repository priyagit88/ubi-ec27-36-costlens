import { NavLink } from 'react-router'
import { useAuth } from '../auth/AuthContext'
import { ROLE_LABELS } from '../format'

const LINKS = [
  { to: '/', label: 'Dashboard' },
  { to: '/costs', label: 'Costs' },
  { to: '/anomalies', label: 'Anomalies' },
  { to: '/budgets', label: 'Budgets' },
  { to: '/data-health', label: 'Data health' },
  { to: '/account', label: 'Account' },
]

// Top bar on every logged-in page: app name, page links, who is logged in, log out.
export function AppHeader() {
  const { user, logout } = useAuth()
  if (!user) return null
  return (
    <header className="border-b border-slate-200 bg-white">
      <div className="mx-auto flex max-w-7xl flex-wrap items-center justify-between gap-3 px-4 py-3">
        <div className="flex items-center gap-6">
          <span className="text-xl font-bold text-teal-700">CostLens</span>
          <nav className="flex gap-1 text-sm">
            {LINKS.map((link) => (
              <NavLink
                key={link.to}
                to={link.to}
                end
                className={({ isActive }) =>
                  `rounded-lg px-3 py-1.5 ${isActive ? 'bg-teal-50 font-medium text-teal-800' : 'text-slate-600 hover:bg-slate-100'}`
                }
              >
                {link.label}
              </NavLink>
            ))}
          </nav>
        </div>
        <div className="flex items-center gap-3 text-sm">
          <span className="hidden text-slate-700 sm:inline">{user.full_name}</span>
          <span className="rounded-full bg-teal-50 px-3 py-1 font-medium text-teal-800">{ROLE_LABELS[user.role]}</span>
          <button type="button" onClick={logout}
            className="rounded-lg border border-slate-300 px-3 py-1 text-slate-700 hover:bg-slate-100">
            Log out
          </button>
        </div>
      </div>
    </header>
  )
}
