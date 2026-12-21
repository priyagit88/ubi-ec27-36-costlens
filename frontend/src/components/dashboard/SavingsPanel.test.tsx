import { screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { describe, expect, it } from 'vitest'
import { NO_SAVINGS } from '../../test/fixtures'
import { fakeApi, renderAs } from '../../test/helpers'
import { SavingsPanel } from './SavingsPanel'

const SAVINGS = {
  realised: { count: 2, monthly: 120, one_off: 12.5 },
  approved: { count: 1, monthly: 300, one_off: 0 },
  pending: { count: 0, monthly: 0, one_off: 0 },
  by_team: [
    {
      team: 'payments',
      realised: { count: 2, monthly: 120, one_off: 12.5 },
      approved: { count: 1, monthly: 300, one_off: 0 },
      pending: { count: 0, monthly: 0, one_off: 0 },
    },
  ],
}

describe('SavingsPanel', () => {
  it('shows realised, approved and in-approval savings, monthly and one-off kept apart', async () => {
    fakeApi(() => SAVINGS)
    renderAs(<SavingsPanel showTeams />)
    const panel = screen.getByRole('region', { name: 'Optimisation savings' })

    expect(await within(panel).findAllByText('$120.00 / month + $12.50 one-off')).toHaveLength(2)  // tile, team row
    expect(within(panel).getByText(/2 recommendations · Approved and carried out/)).toBeInTheDocument()
    expect(within(panel).getAllByText('$300.00 / month')).toHaveLength(2)       // tile and team row
    expect(within(panel).getByText(/0 recommendations · Waiting for the team lead/)).toBeInTheDocument()
    expect(within(panel).getByRole('cell', { name: 'Payments' })).toBeInTheDocument()
  })

  it('hides the team table for a single-team user', async () => {
    fakeApi(() => SAVINGS)
    renderAs(<SavingsPanel showTeams={false} />)
    expect(await screen.findByText('$120.00 / month + $12.50 one-off')).toBeInTheDocument()
    expect(screen.queryByRole('table')).not.toBeInTheDocument()
  })

  it('says how savings appear when there are no recommendations yet', async () => {
    fakeApi(() => NO_SAVINGS)
    renderAs(<SavingsPanel showTeams />)
    expect(await screen.findByText('No recommendations yet.')).toBeInTheDocument()
    expect(screen.getByRole('link', { name: 'Go to anomalies' })).toHaveAttribute('href', '/anomalies')
  })

  it('shows an error with Retry', async () => {
    let failed = false
    fakeApi(() => {
      if (!failed) {
        failed = true
        return { status: 500, body: { detail: 'Internal server error' } }
      }
      return SAVINGS
    })
    renderAs(<SavingsPanel showTeams />)
    expect(await screen.findByRole('alert')).toHaveTextContent("Couldn't load savings")
    await userEvent.click(screen.getByRole('button', { name: 'Retry' }))
    expect(await screen.findAllByText('$120.00 / month + $12.50 one-off')).not.toHaveLength(0)
    expect(screen.queryByRole('alert')).not.toBeInTheDocument()
  })
})
