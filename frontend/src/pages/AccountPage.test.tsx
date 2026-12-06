import { screen } from '@testing-library/react'
import { describe, expect, it } from 'vitest'
import { fakeApi, PAYMENTS_LEAD, renderAs } from '../test/helpers'
import { AccountPage } from './AccountPage'

describe('AccountPage', () => {
  it("shows the user's role, team and the system status", async () => {
    fakeApi(() => ({ status: 'ok', database: 'up' }))
    renderAs(<AccountPage />, { user: PAYMENTS_LEAD, route: '/account' })

    expect(screen.getByRole('heading', { name: 'Pay Lead' })).toBeInTheDocument()
    expect(screen.getByText('Payments')).toBeInTheDocument()
    expect(screen.getByText("Sees your team's costs and submits recommendations.")).toBeInTheDocument()
    expect(await screen.findAllByText('Up')).toHaveLength(2) // API + database
  })

  it('shows both as down when the API cannot be reached', async () => {
    fakeApi(() => {
      throw new TypeError('Failed to fetch')
    })
    renderAs(<AccountPage />, { route: '/account' })
    expect(await screen.findAllByText('Down')).toHaveLength(2)
  })
})
