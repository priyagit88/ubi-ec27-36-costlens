import { render, screen, waitFor } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { MemoryRouter, Route, Routes } from 'react-router'
import { describe, expect, it } from 'vitest'
import { tokenStore } from '../api'
import { FINOPS, fakeApi, renderAs } from '../test/helpers'
import { useAuth } from './AuthContext'
import { AuthProvider } from './AuthProvider'
import { RequireAuth } from './RequireAuth'

function WhoAmI() {
  const { user, login, logout } = useAuth()
  return (
    <div>
      <p>{user ? `Hello ${user.full_name}` : 'Nobody'}</p>
      <button type="button" onClick={() => login('finops@costlens.example', 'pw')}>login</button>
      <button type="button" onClick={logout}>logout</button>
    </div>
  )
}

const app = (
  <AuthProvider>
    <MemoryRouter initialEntries={['/secret']}>
      <Routes>
        <Route path="/login" element={<p>Login page</p>} />
        <Route path="/secret" element={<RequireAuth><WhoAmI /></RequireAuth>} />
      </Routes>
    </MemoryRouter>
  </AuthProvider>
)

describe('auth', () => {
  it('sends a logged-out user to the login page', async () => {
    render(app) // no saved token: nobody is logged in
    expect(await screen.findByText('Login page')).toBeInTheDocument()
    expect(screen.queryByText('Nobody')).not.toBeInTheDocument()
  })

  it('waits while a saved session is being checked', () => {
    renderAs(<RequireAuth><p>Secret</p></RequireAuth>, { user: null, auth: { checking: true } })
    expect(screen.getByText('Checking your session…')).toBeInTheDocument()
  })

  it('restores the user from a saved token after a page refresh', async () => {
    tokenStore.set('saved')
    fakeApi(() => FINOPS)
    render(app)
    expect(await screen.findByText('Hello Fin Ops')).toBeInTheDocument()
  })

  it('forgets an expired token', async () => {
    tokenStore.set('expired')
    fakeApi(() => ({ status: 401, body: { detail: 'Token expired' } }))
    render(app)
    expect(await screen.findByText('Login page')).toBeInTheDocument()
    expect(tokenStore.get()).toBeNull()
  })

  it('saves the token on login and clears it on logout', async () => {
    tokenStore.set('old')
    fakeApi((url) => (url.pathname === '/auth/me'
      ? FINOPS
      : { access_token: 'new-token', token_type: 'bearer', expires_in: 3600, user: FINOPS }))
    render(app)
    await userEvent.click(await screen.findByRole('button', { name: 'login' }))
    await waitFor(() => expect(tokenStore.get()).toBe('new-token'))

    await userEvent.click(screen.getByRole('button', { name: 'logout' }))
    expect(tokenStore.get()).toBeNull()
    expect(await screen.findByText('Login page')).toBeInTheDocument()
  })
})
