import { screen } from '@testing-library/react'
import { describe, expect, it } from 'vitest'
import { fakeApi, PAYMENTS_LEAD, renderAs } from '../test/helpers'
import { AccountPage } from './AccountPage'

describe('AccountPage', () => {
  it("shows the user's role, team and the system status", async () => {
    fakeApi(() => ({ status: 'ok', database: 'up', ai: 'up' }))
    renderAs(<AccountPage />, { user: PAYMENTS_LEAD, route: '/account' })

    expect(screen.getByRole('heading', { name: 'Pay Lead' })).toBeInTheDocument()
    expect(screen.getByText('Payments')).toBeInTheDocument()
    expect(screen.getByText("Sees your team's costs and approves or rejects its recommendations.")).toBeInTheDocument()
    expect(await screen.findAllByText('Up')).toHaveLength(3) // API + database + AI model
  })

  it('shows both as down when the API cannot be reached', async () => {
    fakeApi(() => {
      throw new TypeError('Failed to fetch')
    })
    renderAs(<AccountPage />, { route: '/account' })
    expect(await screen.findAllByText('Down')).toHaveLength(3)
  })

  it('shows the AI model as downloading while Ollama has no model yet', async () => {
    fakeApi(() => ({ status: 'ok', database: 'up', ai: 'no_model' }))
    renderAs(<AccountPage />, { route: '/account' })
    expect(await screen.findByText('Downloading model')).toBeInTheDocument()
    expect(screen.getAllByText('Up')).toHaveLength(2)
  })
})
