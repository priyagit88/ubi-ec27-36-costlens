import { useState } from 'react'
import { NavLink } from 'react-router'
import { useAuth } from '../auth/AuthContext'
import { ROLE_LABELS } from '../format'

// `roles`: shown only to these roles (role-aware navigation, assignment 6.1). The server enforces the same
// rules; hiding a link is only so nobody is offered an action they can't take.
const ALL_LINKS = [
  { to: '/', label: 'Dashboard' },
  { to: '/costs', label: 'Costs' },
  { to: '/anomalies', label: 'Anomalies' },
  { to: '/optimisation', label: 'Optimisation' },
  { to: '/approvals', label: 'Approvals', roles: ['team_lead'] },
  { to: '/budgets', label: 'Budgets' },
  { to: '/data-health', label: 'Data health' },
  { to: '/assistant', label: 'Assistant' },
  { to: '/account', label: 'Account' },
]

const linkClass = ({ isActive }) => `nav__link${isActive ? ' is-active' : ''}`

// Top bar on every logged-in page: app name, page links, who is logged in, log out.
// Below 1024 px (md..lg can't fit the links + the user area) the links fold into a ☰ menu (Step F.3, D-049).
export function AppHeader() {
  const { user, logout } = useAuth()
  const [menuOpen, setMenuOpen] = useState(false)
  if (!user) return null
  const LINKS = ALL_LINKS.filter((link) => !link.roles || link.roles.includes(user.role))

  const logoutButton = (
    <button type="button" onClick={logout} className="btn">
      Log out
    </button>
  )

  return (
    <header className="topbar">
      <div className="container topbar__row">
        <div className="topbar__left">
          <span className="brand">CostLens</span>
          <nav aria-label="Main" className="nav">
            {LINKS.map((link) => (
              <NavLink key={link.to} to={link.to} end className={linkClass}>
                {link.label}
              </NavLink>
            ))}
          </nav>
        </div>
        <div className="user">
          <span>{user.full_name}</span>
          <span className="muted">{ROLE_LABELS[user.role]}</span>
          {logoutButton}
        </div>
        <button
          type="button"
          onClick={() => setMenuOpen(!menuOpen)}
          aria-expanded={menuOpen}
          aria-controls="mobile-menu"
          aria-label={menuOpen ? 'Close menu' : 'Open menu'}
          className="btn menu-button"
        >
          <svg
            width="16"
            height="16"
            viewBox="0 0 16 16"
            fill="none"
            stroke="currentColor"
            strokeWidth="1.5"
            aria-hidden="true"
          >
            <path d={menuOpen ? 'M3 3l10 10M13 3L3 13' : 'M2 4h12M2 8h12M2 12h12'} />
          </svg>
        </button>
      </div>

      {menuOpen && (
        <div id="mobile-menu" className="container menu">
          <nav aria-label="Main" className="nav">
            {LINKS.map((link) => (
              // Close the menu when a page is picked, so the new page isn't hidden behind it.
              <NavLink key={link.to} to={link.to} end className={linkClass} onClick={() => setMenuOpen(false)}>
                {link.label}
              </NavLink>
            ))}
          </nav>
          <div className="user">
            <span>{user.full_name}</span>
            <span className="muted">{ROLE_LABELS[user.role]}</span>
            {logoutButton}
          </div>
        </div>
      )}
    </header>
  )
}
