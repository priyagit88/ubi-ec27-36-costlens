import { screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { describe, expect, it } from 'vitest'
import type { CostSummary } from '../api'
import { NO_SAVINGS, OPTIONS, SUMMARY } from '../test/fixtures'
import { fakeApi, PAYMENTS_LEAD, renderAs } from '../test/helpers'
import { DashboardPage } from './DashboardPage'

// The dashboard asks for a summary and three breakdowns; answer each by its group_by.
function dashboardApi(summary: CostSummary = SUMMARY) {
  return fakeApi((url) => {
    if (url.pathname === '/costs/filters') return OPTIONS
    if (url.pathname === '/costs/summary') return summary
    if (url.pathname === '/recommendations/savings') return NO_SAVINGS
    const groupBy = url.searchParams.get('group_by')
    if (groupBy === 'day') return { items: [{ key: '2026-11-29', split: 'aws', cost: 1300 }] }
    if (groupBy === 'service_category') return { items: [{ key: 'Compute', split: null, cost: 90000 }] }
    return { items: [{ key: 'payments', split: null, cost: 40000 }, { key: 'prod', split: null, cost: 30000 }] }
  })
}

describe('DashboardPage', () => {
  it('shows the KPI tiles and the cost-by-team chart for finops', async () => {
    dashboardApi()
    renderAs(<DashboardPage />)

    expect(screen.getByText('Loading costs…')).toBeInTheDocument()
    expect(await screen.findByText('$249,470')).toBeInTheDocument()
    expect(screen.getByText('Sep 1 – Nov 29 · 90 days')).toBeInTheDocument()
    expect(screen.getByRole('heading', { name: 'Cost by team' })).toBeInTheDocument()
  })

  it("shows a chart's numbers as a table", async () => {
    dashboardApi()
    renderAs(<DashboardPage />)
    const card = (await screen.findByRole('heading', { name: 'Cost by service category' })).closest('section')!

    await userEvent.click(within(card).getByRole('button', { name: 'Table' }))
    expect(within(card).getByRole('table')).toHaveTextContent('Compute$90,000')
  })

  it('switches to effective cost through the URL', async () => {
    const api = dashboardApi()
    renderAs(<DashboardPage />)
    await screen.findByRole('heading', { name: 'Cost by team' })

    await userEvent.click(screen.getByRole('button', { name: 'Effective' }))
    expect(screen.getByTestId('url')).toHaveTextContent('/?measure=effective')
    await waitFor(() => expect(api.mock.calls.some(([u]) => String(u).includes('measure=effective'))).toBe(true))
  })

  it('shows environments instead of teams for a team lead', async () => {
    dashboardApi()
    renderAs(<DashboardPage />, { user: PAYMENTS_LEAD })
    expect(await screen.findByRole('heading', { name: 'Cost by environment' })).toBeInTheDocument()
    expect(screen.getByText(/Payments team/)).toBeInTheDocument()
  })

  it('shows the empty state when no day has costs', async () => {
    dashboardApi({ ...SUMMARY, days: 0, total_cost: 0, first_day: null, last_day: null })
    renderAs(<DashboardPage />, { route: '/?provider=aws' })

    expect(await screen.findByText('No costs for these filters.')).toBeInTheDocument()
    await userEvent.click(screen.getByRole('button', { name: 'Clear filters' }))
    expect(screen.getByTestId('url')).toHaveTextContent(/^\/$/)
  })

  it('shows an error with Retry', async () => {
    let failed = false
    fakeApi((url) => {
      if (url.pathname === '/costs/summary' && !failed) {
        failed = true
        return { status: 500, body: { detail: 'Internal server error', request_id: 'req-9' } }
      }
      if (url.pathname === '/costs/filters') return OPTIONS
      if (url.pathname === '/costs/summary') return SUMMARY
      if (url.pathname === '/recommendations/savings') return NO_SAVINGS
      return { items: [] }
    })
    renderAs(<DashboardPage />)

    expect(await screen.findByRole('alert')).toHaveTextContent('Internal server error (request ID req-9)')
    await userEvent.click(screen.getByRole('button', { name: 'Retry' }))
    expect(await screen.findByText('Sep 1 – Nov 29 · 90 days')).toBeInTheDocument()
  })
})
