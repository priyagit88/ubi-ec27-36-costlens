import { screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { describe, expect, it } from 'vitest'
import { ANOMALY_DETAIL, ANOMALY_PAGE, OPTIONS } from '../test/fixtures'
import { CHECKOUT_VIEWER, fakeApi, queryFilterButton, renderAs } from '../test/helpers'
import { AnomaliesPage } from './AnomaliesPage'

function anomaliesApi() {
  return fakeApi((url, init) => {
    if (url.pathname === '/costs/filters') return OPTIONS
    if (url.pathname === '/recommendations') return { items: [], total: 0, limit: 50, offset: 0 }
    if (url.pathname === '/anomalies') return ANOMALY_PAGE
    if (init?.method === 'PATCH') return { ...ANOMALY_DETAIL, status: 'acknowledged' }
    return ANOMALY_DETAIL
  })
}

describe('AnomaliesPage', () => {
  it('lists the anomalies with the status counts', async () => {
    anomaliesApi()
    renderAs(<AnomaliesPage />, { route: '/anomalies' })

    expect(await screen.findByText('2 open · 0 acknowledged · 0 resolved', { exact: false })).toBeInTheDocument()
    const rows = within(screen.getByRole('table')).getAllByRole('row')
    expect(rows).toHaveLength(3)
    expect(rows[1]).toHaveTextContent('Payments · prod · SQL Database')
    expect(rows[1]).toHaveTextContent('Critical')
  })

  it('opens the detail panel with the history, and saves a new status', async () => {
    const api = anomaliesApi()
    renderAs(<AnomaliesPage />, { route: '/anomalies' })
    await userEvent.click(await screen.findByRole('button', { name: 'Nov 24' }))
    expect(screen.getByTestId('url')).toHaveTextContent('/anomalies?id=anom-1')

    const panel = await screen.findByRole('complementary', { name: 'Anomaly details' })
    expect(await within(panel).findByText('Open to Acknowledged')).toBeInTheDocument()
    expect(within(panel).getByText('“planned load test”')).toBeInTheDocument()

    await userEvent.selectOptions(within(panel).getByRole('combobox', { name: 'Status' }), 'resolved')
    await userEvent.clear(within(panel).getByRole('textbox', { name: /Note/ }))
    await userEvent.type(within(panel).getByRole('textbox', { name: /Note/ }), 'fixed')
    await userEvent.click(within(panel).getByRole('button', { name: 'Save status' }))

    await waitFor(() => {
      const patch = api.mock.calls.find(([, init]) => init?.method === 'PATCH')
      expect(patch).toBeDefined()
      expect(JSON.parse(String(patch[1].body))).toEqual({ status: 'resolved', note: 'fixed' })
    })
  })

  it('shows the API error when saving fails', async () => {
    fakeApi((url, init) => {
      if (url.pathname === '/anomalies') return ANOMALY_PAGE
      if (init?.method === 'PATCH') return { status: 403, body: { detail: 'Not your team' } }
      if (url.pathname === '/recommendations') return { items: [], total: 0, limit: 50, offset: 0 }
      return url.pathname === '/costs/filters' ? OPTIONS : ANOMALY_DETAIL
    })
    renderAs(<AnomaliesPage />, { route: '/anomalies?id=anom-1' })
    const panel = await screen.findByRole('complementary', { name: 'Anomaly details' })
    await userEvent.click(await within(panel).findByRole('button', { name: 'Save status' }))
    expect(await within(panel).findByRole('alert')).toHaveTextContent('Not your team')
  })

  it("lets a viewer look but not change another team's anomaly", async () => {
    anomaliesApi()
    renderAs(<AnomaliesPage />, { user: CHECKOUT_VIEWER, route: '/anomalies?id=anom-1' })
    expect(await screen.findByText('Your role can view but not change anomalies.')).toBeInTheDocument()
    expect(screen.queryByRole('button', { name: 'Save status' })).not.toBeInTheDocument()
    expect(queryFilterButton('Team')).not.toBeInTheDocument()
  })

  it('resizes the panel with the keyboard, within its limits, and resets on a double click', async () => {
    anomaliesApi()
    renderAs(<AnomaliesPage />, { route: '/anomalies?id=anom-1' })
    const handle = await screen.findByRole('separator', { name: 'Resize the details panel' })
    expect(handle).toHaveAttribute('aria-valuenow', '33')

    handle.focus()
    await userEvent.keyboard('{ArrowLeft}{ArrowLeft}')
    expect(handle).toHaveAttribute('aria-valuenow', '43')
    expect(handle.closest('.split').style.getPropertyValue('--panel-width')).toBe('43%')
    await userEvent.keyboard('{End}{ArrowLeft}')
    expect(handle).toHaveAttribute('aria-valuenow', '70')

    await userEvent.dblClick(handle)
    expect(handle).toHaveAttribute('aria-valuenow', '33')
  })

  it('closes the panel', async () => {
    anomaliesApi()
    renderAs(<AnomaliesPage />, { route: '/anomalies?id=anom-1' })
    await userEvent.click(await screen.findByRole('button', { name: 'Close' }))
    expect(screen.getByTestId('url')).toHaveTextContent(/^\/anomalies$/)
  })

  it('retries a failed detail load', async () => {
    let failed = false
    fakeApi((url) => {
      if (url.pathname === '/anomalies/anom-1' && !failed) {
        failed = true
        throw new TypeError('Failed to fetch')
      }
      if (url.pathname === '/anomalies') return ANOMALY_PAGE
      return url.pathname === '/costs/filters' ? OPTIONS : ANOMALY_DETAIL
    })
    renderAs(<AnomaliesPage />, { route: '/anomalies?id=anom-1' })
    const panel = await screen.findByRole('complementary', { name: 'Anomaly details' })
    expect(await within(panel).findByRole('alert')).toHaveTextContent("Couldn't load this anomaly")
    await userEvent.click(within(panel).getByRole('button', { name: 'Retry' }))
    expect(await within(panel).findByText('Open to Acknowledged')).toBeInTheDocument()
  })

  it('shows the empty state for a search with no match', async () => {
    fakeApi((url) =>
      url.pathname === '/anomalies'
        ? { ...ANOMALY_PAGE, items: [], total: 0, status_counts: { open: 0, acknowledged: 0, resolved: 0 } }
        : OPTIONS,
    )
    renderAs(<AnomaliesPage />, { route: '/anomalies?q=zzzz' })
    expect(await screen.findByText('No anomalies match these filters.')).toBeInTheDocument()
  })
})
