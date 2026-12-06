import { describe, expect, it } from 'vitest'
import { ApiError, fetchCosts, login, tokenStore } from './api'
import { fakeApi } from './test/helpers'

describe('api request()', () => {
  it('sends only non-empty filters and the saved token', async () => {
    tokenStore.set('abc123')
    const api = fakeApi(() => ({ items: [], total: 0, limit: 50, offset: 0, billed_total: 0, effective_total: 0 }))

    await fetchCosts({ team: 'payments', service: '', q: 'ec2' })

    const [url, init] = api.mock.calls[0]
    expect(new URL(String(url)).pathname).toBe('/costs')
    expect(new URL(String(url)).search).toBe('?team=payments&q=ec2')
    expect(new Headers(init?.headers).get('Authorization')).toBe('Bearer abc123')
  })

  it('posts JSON for a login', async () => {
    const api = fakeApi(() => ({ access_token: 't', token_type: 'bearer', expires_in: 3600, user: {} }))
    await login('a@b.example', 'pw')
    const init = api.mock.calls[0][1]
    expect(init?.method).toBe('POST')
    expect(new Headers(init?.headers).get('Content-Type')).toBe('application/json')
    expect(JSON.parse(String(init?.body))).toEqual({ email: 'a@b.example', password: 'pw' })
  })

  it("turns the API's detail sentence into an ApiError", async () => {
    fakeApi(() => ({ status: 403, body: { detail: 'You can only see your own team', request_id: 'r1' } }))
    const error = await fetchCosts({ team: 'search' }).catch((e: unknown) => e)
    expect(error).toBeInstanceOf(ApiError)
    expect(error).toMatchObject({ status: 403, message: 'You can only see your own team', requestId: 'r1' })
  })

  it('uses the first message of a 422 validation list', async () => {
    fakeApi(() => ({ status: 422, body: { detail: [{ msg: 'start must be on or before end' }] } }))
    await expect(fetchCosts({})).rejects.toThrow('start must be on or before end')
  })

  it('adds the request ID to server errors so users can quote it', async () => {
    fakeApi(() => ({ status: 500, body: { detail: 'Internal server error', request_id: 'req-42' } }))
    await expect(fetchCosts({})).rejects.toThrow('Internal server error (request ID req-42)')
  })

  it('falls back to the status code when there is no detail', async () => {
    fakeApi(() => ({ status: 502, body: null }))
    await expect(fetchCosts({})).rejects.toThrow('API answered 502')
  })
})
