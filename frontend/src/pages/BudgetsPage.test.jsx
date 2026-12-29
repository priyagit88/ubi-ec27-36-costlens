import { screen, waitFor } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { describe, expect, it } from 'vitest'
import { BUDGETS, UNTAGGED } from '../test/fixtures'
import { fakeApi, PAYMENTS_LEAD, renderAs } from '../test/helpers'
import { BudgetsPage } from './BudgetsPage'

// The forecast also appears in the month-by-month list, so look for it in the hero section.
async function heroText() {
  return (await screen.findByText(/forecast for the month/)).closest('section').textContent
}

const budgetsApi = (overview = BUDGETS) => fakeApi((url) => (url.pathname === '/costs/untagged' ? UNTAGGED : overview))

describe('BudgetsPage', () => {
  it('shows the month-end forecast and one meter per team', async () => {
    budgetsApi()
    renderAs(<BudgetsPage />, { route: '/budgets' })

    expect(await heroText()).toContain('$79,736')
    expect(screen.getByText(/of \$79,000 budget · 101%/)).toBeInTheDocument()
    expect(screen.getByText(/\$76,888 so far \(29 of 30 days\)/)).toBeInTheDocument()
    expect(
      screen.getByRole('img', { name: 'Payments: actual $8,000, forecast $8,300 of $9,000 budget' }),
    ).toBeInTheDocument()
  })

  it('picks another month through the URL', async () => {
    const api = budgetsApi()
    renderAs(<BudgetsPage />, { route: '/budgets' })
    await userEvent.click(await screen.findByRole('button', { name: 'Oct 2026' }))

    expect(screen.getByTestId('url')).toHaveTextContent('/budgets?month=2026-10-01')
    await waitFor(() => expect(api.mock.calls.some(([u]) => String(u).includes('month=2026-10-01'))).toBe(true))
  })

  it('shows untagged cost to finops only', async () => {
    budgetsApi()
    renderAs(<BudgetsPage />, { route: '/budgets' })
    expect(await screen.findByRole('heading', { name: 'Untagged cost' })).toBeInTheDocument()
    expect(screen.getByText('$12,000 · 4.8% of all spend')).toBeInTheDocument()
  })

  it('shows a team lead only their team, without untagged cost', async () => {
    const api = budgetsApi({ ...BUDGETS, teams: [BUDGETS.teams[0]] })
    renderAs(<BudgetsPage />, { user: PAYMENTS_LEAD, route: '/budgets' })
    expect(await heroText()).toContain('$79,736')

    expect(screen.queryByRole('heading', { name: 'Untagged cost' })).not.toBeInTheDocument()
    expect(api.mock.calls.some(([u]) => String(u).includes('/costs/untagged'))).toBe(false)
  })

  it('shows the empty state for a month without budgets', async () => {
    budgetsApi({ ...BUDGETS, teams: [] })
    renderAs(<BudgetsPage />, { route: '/budgets' })
    expect(await screen.findByText('No budgets set for Nov 2026.')).toBeInTheDocument()
  })

  it('shows an error with Retry', async () => {
    let failed = false
    fakeApi((url) => {
      if (url.pathname === '/budgets/overview' && !failed) {
        failed = true
        throw new TypeError('Failed to fetch')
      }
      return url.pathname === '/costs/untagged' ? UNTAGGED : BUDGETS
    })
    renderAs(<BudgetsPage />, { route: '/budgets' })
    expect(await screen.findByRole('alert')).toHaveTextContent("Couldn't load budgets: Failed to fetch")
    await userEvent.click(screen.getByRole('button', { name: 'Retry' }))
    expect(await heroText()).toContain('$79,736')
  })
})
