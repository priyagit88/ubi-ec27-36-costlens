import { screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { describe, expect, it } from 'vitest'
import { CHECKS, FAILED_RUN, HEALTH, RUN } from '../test/fixtures'
import { fakeApi, renderAs } from '../test/helpers'
import { DataHealthPage } from './DataHealthPage'

function healthApi({ health = HEALTH, runs = [RUN], checks = CHECKS } = {}) {
  return fakeApi((url) => {
    if (url.pathname === '/pipeline/health') return health
    if (url.pathname === '/pipeline/runs') return { items: runs, total: runs.length, limit: 20, offset: 0 }
    return checks
  })
}

describe('DataHealthPage', () => {
  it('shows freshness, checks, detector quality and the newest run open', async () => {
    healthApi()
    renderAs(<DataHealthPage />, { route: '/data-health' })

    expect(await screen.findByText('Nov 29')).toBeInTheDocument()
    expect(screen.getByText('16 of 16 passed')).toBeInTheDocument()
    expect(screen.getByText('90% recall · 100% precision')).toBeInTheDocument()
    expect(screen.getByText('Required FOCUS columns present')).toBeInTheDocument()
    // The newest run is expanded: its stages and what they recorded.
    expect(screen.getByText('rows: aws 50,000 · azure 50,000')).toBeInTheDocument()
  })

  it('warns when the latest run failed and shows its error when opened', async () => {
    healthApi({ health: { ...HEALTH, latest_run: FAILED_RUN }, runs: [FAILED_RUN, RUN] })
    renderAs(<DataHealthPage />, { route: '/data-health' })

    expect(await screen.findByText(/the data below is from the last\s+successful run/)).toBeInTheDocument()
    expect(screen.getByText('quality: 1 error check failed')).toBeInTheDocument()

    // Open the older run instead: the failed run's stages close, the good run's open.
    const [, older] = screen
      .getAllByRole('button', { expanded: false })
      .concat(screen.getAllByRole('button', { expanded: true }))
      .filter((b) => b.textContent?.includes('run-'))
      .sort((a) => (a.textContent?.includes('run-bad') ? -1 : 1))
    await userEvent.click(older)
    expect(screen.getByText('rows: aws 50,000 · azure 50,000')).toBeInTheDocument()
    expect(screen.queryByText('quality: 1 error check failed')).not.toBeInTheDocument()
  })

  it('shows empty states before the first pipeline run', async () => {
    healthApi({
      health: {
        ...HEALTH,
        data_first_day: null,
        data_last_day: null,
        latest_run: null,
        last_success: null,
        detector: null,
      },
      runs: [],
      checks: [],
    })
    renderAs(<DataHealthPage />, { route: '/data-health' })

    expect(await screen.findByText('No pipeline runs yet.')).toBeInTheDocument()
    expect(screen.getByText('No checks have run yet.')).toBeInTheDocument()
    expect(screen.getByText('Not evaluated')).toBeInTheDocument()
  })

  it('shows an error with Retry', async () => {
    let failed = false
    fakeApi((url) => {
      if (!failed) {
        failed = true
        throw new TypeError('Failed to fetch')
      }
      if (url.pathname === '/pipeline/health') return HEALTH
      if (url.pathname === '/pipeline/runs') return { items: [RUN], total: 1, limit: 20, offset: 0 }
      return CHECKS
    })
    renderAs(<DataHealthPage />, { route: '/data-health' })
    expect(await screen.findByRole('alert')).toHaveTextContent("Couldn't load data health")
    await userEvent.click(screen.getByRole('button', { name: 'Retry' }))
    expect(await screen.findByText('16 of 16 passed')).toBeInTheDocument()
  })
})
