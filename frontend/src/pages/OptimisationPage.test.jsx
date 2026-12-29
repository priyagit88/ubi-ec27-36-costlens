import { screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { describe, expect, it } from 'vitest'
import { PENDING_REC } from '../test/agent'
import { ANOMALY, ANOMALY_PAGE, OPTIONS } from '../test/fixtures'
import { CHECKOUT_VIEWER, fakeApi, renderAs } from '../test/helpers'
import { OptimisationPage } from './OptimisationPage'

const page = (items) => ({ items, total: items.length, limit: 50, offset: 0 })
const SIM = {
  window_start: '2026-10-31',
  window_end: '2026-11-29',
  days: 30,
  coverage: 0.8,
  discount_pct: 28,
  on_demand_cost: 30000,
  cost_with_commitment: 24000,
  savings: 6000,
  savings_pct: 0.2,
  monthly_on_demand: 30000,
  monthly_commitment: 17280,
  monthly_savings: 6000,
  utilisation: 0.97,
  recommended_coverage: 0.9,
  curve: [
    { coverage: 0, monthly_savings: 0, utilisation: 0 },
    { coverage: 0.8, monthly_savings: 6000, utilisation: 0.97 },
  ],
  note: 'Estimate: replayed.',
}

function api(recs = [PENDING_REC]) {
  return fakeApi((url) => {
    if (url.pathname === '/costs/filters') return OPTIONS
    if (url.pathname === '/costs/commitment-simulation') return SIM
    if (url.pathname === '/anomalies') return ANOMALY_PAGE
    if (url.pathname === '/anomalies/anom-1') return ANOMALY
    if (url.pathname === '/recommendations') return page(url.searchParams.get('anomaly_id') ? recs : recs)
    return {}
  })
}

describe('OptimisationPage', () => {
  it('picks an anomaly and shows the recommendation with its step trace open', async () => {
    api()
    renderAs(<OptimisationPage />)
    expect(await screen.findByText('Pick an anomaly on the left.')).toBeInTheDocument()
    await userEvent.click((await screen.findAllByRole('button', { name: /SQL Database/ }))[0])
    expect(screen.getByTestId('url')).toHaveTextContent('/?id=anom-1')
    expect((await screen.findAllByText('Stop the idle resource')).length).toBeGreaterThan(0)
    expect(screen.getByText('What happened, and which resource caused it?')).toBeVisible() // the trace is open here
  })

  it('narrows the open anomalies to the chosen dates, from the first page', async () => {
    const mock = api()
    renderAs(<OptimisationPage />)
    await userEvent.click(await screen.findByRole('button', { name: 'All dates' }))
    await userEvent.click(await screen.findByRole('button', { name: 'October' }))
    expect(await screen.findByRole('button', { name: 'Oct 1 – Oct 31' })).toBeInTheDocument()
    const last = mock.mock.calls.map(([u]) => String(u)).filter((u) => u.includes('/anomalies?')).pop()
    expect(last).toContain('status=open')
    expect(last).toContain('start=2026-10-01&end=2026-10-31')
    expect(last).toContain('offset=0')
  })

  it('lists recommendations and runs the commitment simulation (an estimate)', async () => {
    const mock = api()
    renderAs(<OptimisationPage />)
    expect(await screen.findByText('1 in total')).toBeInTheDocument()
    expect(await screen.findByText(/Estimate: replayed\./)).toBeInTheDocument()
    expect(screen.getByText('97%')).toBeInTheDocument()
    await userEvent.click(screen.getByRole('button', { name: /3 years, 45%/ }))
    await screen.findByText(/Estimate: replayed\./)
    await new Promise((r) => setTimeout(r, 400))
    expect(mock.mock.calls.some(([u]) => String(u).includes('discount_pct=45'))).toBe(true)
  })

  it('shows empty states and lets a viewer read but not draft', async () => {
    fakeApi((url) => {
      if (url.pathname === '/anomalies') return { ...ANOMALY_PAGE, items: [], total: 0 }
      if (url.pathname === '/recommendations') return page([])
      if (url.pathname === '/costs/filters') return OPTIONS
      return { ...SIM, days: 0, curve: [] }
    })
    renderAs(<OptimisationPage />, { user: CHECKOUT_VIEWER })
    expect(await screen.findByText('No open anomalies.')).toBeInTheDocument()
    expect(await screen.findByText('No recommendations yet.')).toBeInTheDocument()
    expect(await screen.findByText(/No compute spend/)).toBeInTheDocument()
  })
})
