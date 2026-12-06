import { useState } from 'react'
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

const linkClass = ({ isActive }: { isActive: boolean }) =>
  `rounded-lg px-3 py-1.5 ${isActive ? 'bg-teal-50 font-medium text-teal-800' : 'text-slate-600 hover:bg-slate-100'}`

// Top bar on every logged-in page: app name, page links, who is logged in, log out.
// Below 1024 px (md..lg can't fit six links + the user area) the links fold into a ☰ menu (Step F.3, D-049).
export function AppHeader() {
  const { user, logout } = useAuth()
  const [menuOpen, setMenuOpen] = useState(false)
  if (!user) return null

  const logoutButton = (
    <button type="button" onClick={logout}
      className="rounded-lg border border-slate-300 px-3 py-1 text-slate-700 hover:bg-slate-100">
      Log out
    </button>
  )

  return (
    <header className="border-b border-slate-200 bg-white">
      <div className="mx-auto flex max-w-7xl items-center justify-between gap-3 px-4 py-3">
        <div className="flex items-center gap-6">
          <span className="text-xl font-bold text-teal-700">CostLens</span>
          <nav aria-label="Main" className="hidden gap-1 text-sm lg:flex">
            {LINKS.map((link) => (
              <NavLink key={link.to} to={link.to} end className={linkClass}>{link.label}</NavLink>
            ))}
          </nav>
        </div>
        <div className="hidden items-center gap-3 text-sm lg:flex">
          <span className="text-slate-700">{user.full_name}</span>
          <span className="rounded-full bg-teal-50 px-3 py-1 font-medium text-teal-800">{ROLE_LABELS[user.role]}</span>
          {logoutButton}
        </div>
        <button type="button" onClick={() => setMenuOpen(!menuOpen)} aria-expanded={menuOpen}
          aria-controls="mobile-menu" aria-label={menuOpen ? 'Close menu' : 'Open menu'}
          className="rounded-lg border border-slate-300 px-3 py-1 text-lg leading-none text-slate-700 hover:bg-slate-100 lg:hidden">
          <span aria-hidden="true">{menuOpen ? '✕' : '☰'}</span>
        </button>
      </div>

      {menuOpen && (
        <div id="mobile-menu" className="border-t border-slate-100 px-4 py-3 lg:hidden">
          <nav aria-label="Main" className="flex flex-col gap-1 text-sm">
            {LINKS.map((link) => (
              // Close the menu when a page is picked, so the new page isn't hidden behind it.
              <NavLink key={link.to} to={link.to} end className={linkClass} onClick={() => setMenuOpen(false)}>
                {link.label}
              </NavLink>
            ))}
          </nav>
          <div className="mt-3 flex flex-wrap items-center gap-3 border-t border-slate-100 pt-3 text-sm">
            <span className="text-slate-700">{user.full_name}</span>
            <span className="rounded-full bg-teal-50 px-3 py-1 font-medium text-teal-800">{ROLE_LABELS[user.role]}</span>
            <span className="ml-auto">{logoutButton}</span>
          </div>
        </div>
      )}
    </header>
  )
}
