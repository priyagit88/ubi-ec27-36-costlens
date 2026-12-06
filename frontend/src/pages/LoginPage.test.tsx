import { screen, waitFor } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { describe, expect, it, vi } from 'vitest'
import { ApiError } from '../api'
import { renderAs } from '../test/helpers'
import { LoginPage } from './LoginPage'

async function signIn(email: string, password: string) {
  await userEvent.type(screen.getByLabelText('Email'), email)
  await userEvent.type(screen.getByLabelText('Password'), password)
  await userEvent.click(screen.getByRole('button', { name: 'Sign in' }))
}

describe('LoginPage', () => {
  it('logs in with the typed email and password', async () => {
    const login = vi.fn().mockResolvedValue(undefined)
    renderAs(<LoginPage />, { user: null, route: '/login', auth: { login } })

    await signIn('finops@costlens.example', 'secret')
    expect(login).toHaveBeenCalledWith('finops@costlens.example', 'secret')
    await waitFor(() => expect(screen.getByTestId('url')).toHaveTextContent(/^\/$/))
  })

  it("shows the API's message for a wrong password", async () => {
    const login = vi.fn().mockRejectedValue(new ApiError(401, 'Incorrect email or password'))
    renderAs(<LoginPage />, { user: null, route: '/login', auth: { login } })

    await signIn('finops@costlens.example', 'wrong')
    expect(await screen.findByRole('alert')).toHaveTextContent('Incorrect email or password')
    expect(screen.getByTestId('url')).toHaveTextContent('/login')
  })

  it('says so when the API cannot be reached', async () => {
    const login = vi.fn().mockRejectedValue(new TypeError('Failed to fetch'))
    renderAs(<LoginPage />, { user: null, route: '/login', auth: { login } })

    await signIn('finops@costlens.example', 'x')
    expect(await screen.findByRole('alert')).toHaveTextContent("Can't reach the API")
  })

  it('fills in the email when a demo account is clicked', async () => {
    renderAs(<LoginPage />, { user: null, route: '/login' })
    await userEvent.click(screen.getByRole('button', { name: 'lead.payments@costlens.example' }))
    expect(screen.getByLabelText('Email')).toHaveValue('lead.payments@costlens.example')
  })

  it('sends an already logged-in user straight on', () => {
    renderAs(<LoginPage />, { route: '/login' })
    expect(screen.getByTestId('url')).toHaveTextContent(/^\/$/)
  })
})
