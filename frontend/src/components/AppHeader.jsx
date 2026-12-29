import { motion } from 'motion/react'
import { useState } from 'react'
import { Link, NavLink } from 'react-router'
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

// The white pill behind the current page slides from link to link (the animated tabs on Aceternity UI).
function NavItem({ link, pill, onClick }) {
  return (
    <NavLink to={link.to} end className={linkClass} onClick={onClick}>
      {({ isActive }) => (
        <>
          {isActive && (
            <motion.span layoutId={pill} className="nav__pill" transition={{ type: 'spring', bounce: 0.18, duration: 0.5 }} />
          )}
          <span>{link.label}</span>
        </>
      )}
    </NavLink>
  )
}

export function BrandMark({ size = 16 }) {
  return (
    <span className="brand__mark" aria-hidden="true">
      <svg width={size} height={size} viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="3"
        strokeLinecap="round" strokeLinejoin="round">
        <circle cx="10" cy="10" r="6.5" />
        <path d="M15 15l5.5 5.5" />
      </svg>
    </span>
  )
}

const initials = (name) => name.split(/\s+/).map((w) => w[0]).join('').slice(0, 2).toUpperCase()

// Top bar on every logged-in page: app name, page links, who is logged in, log out.
// Below 1152 px (md..lg can't fit the links + the user area) the links fold into a ☰ menu (Step F.3, D-049).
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
  const who = (
    <Link to="/account" className="user__link" title="Your account" aria-label={`Your account, ${user.full_name}`}
      onClick={() => setMenuOpen(false)}>
      <span className="avatar" aria-hidden="true">{initials(user.full_name)}</span>
      <span className="user__name">
        <span>{user.full_name}</span>
        <span>{ROLE_LABELS[user.role]}</span>
      </span>
    </Link>
  )

  return (
    <header className="topbar">
      <div className="container topbar__row">
        <div className="topbar__left">
          <Link to="/" className="brand">
            <BrandMark />
            CostLens
          </Link>
        </div>
        <nav aria-label="Main" className="nav topbar__nav">
          {LINKS.map((link) => (
            <NavItem key={link.to} link={link} pill="nav-pill" />
          ))}
        </nav>
        <div className="user">
          {who}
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
              <NavItem key={link.to} link={link} pill="menu-pill" onClick={() => setMenuOpen(false)} />
            ))}
          </nav>
          <div className="user">
            {who}
            {logoutButton}
          </div>
        </div>
      )}
    </header>
  )
}
