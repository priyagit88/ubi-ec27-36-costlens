import { screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { describe, expect, it } from 'vitest'
import type { CostPage, CostRow } from '../api'
import { OPTIONS } from '../test/fixtures'
import { fakeApi, PAYMENTS_LEAD, renderAs } from '../test/helpers'
import { CostsPage } from './CostsPage'

const row = (day: string, cost: number): CostRow => ({
  usage_date: day, provider: 'aws', team: 'payments', environment: 'prod',
  service_name: 'Amazon Elastic Compute Cloud', service_category: 'Compute', billed_cost: cost, effective_cost: cost * 0.9,
})

const page = (items: CostRow[], total = items.length, offset = 0): CostPage => ({
  items, total, limit: 50, offset, billed_total: 1234.5, effective_total: 1111,
})

describe('CostsPage', () => {
  it('loads and shows the rows with their totals', async () => {
    fakeApi((url) => (url.pathname === '/costs/filters' ? OPTIONS : page([row('2026-11-29', 12.5), row('2026-11-28', 3)])))
    renderAs(<CostsPage />, { route: '/costs' })

    expect(screen.getByRole('status')).toHaveTextContent('Loading costs…')
    expect(await screen.findByText('$1,235')).toBeInTheDocument()
    const rows = within(screen.getByRole('table')).getAllByRole('row')
    expect(rows).toHaveLength(3) // header + 2 rows
    expect(rows[1]).toHaveTextContent('Nov 29')
    expect(rows[1]).toHaveTextContent('$12.50')
  })

  it('puts a filter in the URL and asks the API for it, back on page 1', async () => {
    const api = fakeApi((url) => (url.pathname === '/costs/filters' ? OPTIONS : page([row('2026-11-29', 1)], 120, 50)))
    renderAs(<CostsPage />, { route: '/costs?offset=50' })
    await screen.findByText('Showing 51–100 of 120')

    await userEvent.selectOptions(screen.getByRole('combobox', { name: 'Team' }), 'payments')

    expect(screen.getByTestId('url')).toHaveTextContent('/costs?team=payments')
    await waitFor(() => expect(String(api.mock.calls.at(-1)?.[0])).toContain('/costs?team=payments'))
  })

  it('shows the empty state and clears the filters', async () => {
    fakeApi((url) => (url.pathname === '/costs/filters' ? OPTIONS : page([])))
    renderAs(<CostsPage />, { route: '/costs?q=zzzz' })

    expect(await screen.findByText('No costs match these filters.')).toBeInTheDocument()
    await userEvent.click(screen.getByRole('button', { name: 'Clear filters' }))
    expect(screen.getByTestId('url')).toHaveTextContent(/^\/costs$/)
  })

  it('says there is no data yet when nothing is filtered', async () => {
    fakeApi((url) => (url.pathname === '/costs/filters' ? OPTIONS : page([])))
    renderAs(<CostsPage />, { route: '/costs?sort=cost_desc' })

    expect(await screen.findByText('The pipeline has not loaded any cost data yet.')).toBeInTheDocument()
    expect(screen.queryByRole('button', { name: 'Clear filters' })).not.toBeInTheDocument()
  })

  it('shows an error with Retry, and Retry loads the data', async () => {
    let calls = 0
    fakeApi((url) => {
      if (url.pathname === '/costs/filters') return OPTIONS
      calls += 1
      if (calls === 1) throw new TypeError('Failed to fetch')
      return page([row('2026-11-29', 7)])
    })
    renderAs(<CostsPage />, { route: '/costs' })

    expect(await screen.findByRole('alert')).toHaveTextContent("Couldn't load costs: Failed to fetch")
    await userEvent.click(screen.getByRole('button', { name: 'Retry' }))
    expect(await screen.findByText('$7.00')).toBeInTheDocument()
    expect(screen.queryByRole('alert')).not.toBeInTheDocument()
  })

  it('logs out when the session has expired', async () => {
    fakeApi((url) => (url.pathname === '/costs/filters' ? OPTIONS : { status: 401, body: { detail: 'Not logged in' } }))
    const { auth } = renderAs(<CostsPage />, { route: '/costs' })
    await waitFor(() => expect(auth.logout).toHaveBeenCalled())
  })

  it('hides the Team filter from a team lead', async () => {
    fakeApi((url) => (url.pathname === '/costs/filters' ? OPTIONS : page([row('2026-11-29', 1)])))
    renderAs(<CostsPage />, { user: PAYMENTS_LEAD, route: '/costs' })
    await screen.findByRole('table')
    expect(screen.queryByRole('combobox', { name: 'Team' })).not.toBeInTheDocument()
  })
})
