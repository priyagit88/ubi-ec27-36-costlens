import { describe, expect, it, vi } from 'vitest'
import { fetchCosts } from './api'
import { log, logUncaughtErrors } from './log'
import { fakeApi } from './test/helpers'

describe('log', () => {
  it('writes "[CostLens] event" with a time and the fields to the matching console level', () => {
    const warn = vi.spyOn(console, 'warn').mockImplementation(() => {})
    log.warn('api.error', { status: 403 })
    expect(warn).toHaveBeenCalledWith('[CostLens] api.error', expect.objectContaining({ status: 403 }))
    expect(warn.mock.calls[0][1]).toHaveProperty('time', expect.stringMatching(/^\d{4}-\d\d-\d\dT/))
  })

  it('logs a refused API call as a warning with the request ID the backend logged', async () => {
    const warn = vi.spyOn(console, 'warn').mockImplementation(() => {})
    fakeApi(() => ({ status: 403, body: { detail: 'You can only see your own team', request_id: 'req-7' } }))
    await fetchCosts({ team: 'search' }).catch(() => {})
    expect(warn).toHaveBeenCalledWith(
      '[CostLens] api.error',
      expect.objectContaining({
        method: 'GET',
        path: '/costs',
        status: 403,
        requestId: 'req-7',
        message: 'You can only see your own team',
      }),
    )
    // Filters stay out of the log.
    expect(JSON.stringify(warn.mock.calls)).not.toContain('team=search')
  })

  it('logs a server error as an error', async () => {
    const error = vi.spyOn(console, 'error').mockImplementation(() => {})
    fakeApi(() => ({ status: 500, body: { detail: 'Internal server error', request_id: 'req-9' } }))
    await fetchCosts({}).catch(() => {})
    expect(error).toHaveBeenCalledWith(
      '[CostLens] api.error',
      expect.objectContaining({ status: 500, requestId: 'req-9' }),
    )
  })

  it('logs an unreachable API', async () => {
    const error = vi.spyOn(console, 'error').mockImplementation(() => {})
    fakeApi(() => {
      throw new TypeError('Failed to fetch')
    })
    await expect(fetchCosts({})).rejects.toThrow('Failed to fetch')
    expect(error).toHaveBeenCalledWith(
      '[CostLens] api.unreachable',
      expect.objectContaining({
        method: 'GET',
        path: '/costs',
        error: 'TypeError: Failed to fetch',
      }),
    )
  })

  it('does not log successful calls', async () => {
    const spies = ['info', 'warn', 'error'].map((level) => vi.spyOn(console, level))
    fakeApi(() => ({ items: [], total: 0, limit: 50, offset: 0, billed_total: 0, effective_total: 0 }))
    await fetchCosts({})
    for (const spy of spies) expect(spy).not.toHaveBeenCalled()
  })

  it('logs errors that nothing else caught', () => {
    const error = vi.spyOn(console, 'error').mockImplementation(() => {})
    const target = new EventTarget()
    logUncaughtErrors(target)
    target.dispatchEvent(
      Object.assign(new Event('error'), { message: 'x is undefined', filename: 'app.js', lineno: 3 }),
    )
    target.dispatchEvent(Object.assign(new Event('unhandledrejection'), { reason: new Error('lost promise') }))
    expect(error.mock.calls.map((c) => [c[0], c[1].message])).toEqual([
      ['[CostLens] app.crash', 'x is undefined'],
      ['[CostLens] app.crash', 'lost promise'],
    ])
  })
})
