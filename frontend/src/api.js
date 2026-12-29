// All calls to the CostLens API go through this file, so the base URL, the login token and error
// handling live in one place.

import { log } from './log'

// Set at build time from VITE_API_BASE_URL (.env / Docker build arg); falls back to the local API.
export const API_BASE_URL = import.meta.env.VITE_API_BASE_URL ?? 'http://localhost:8000'

// --- login token ------------------------------------------------------------------------------------
// Kept in sessionStorage: survives a page refresh, cleared when the tab is closed (decisions.md D-037).
const TOKEN_KEY = 'costlens.token'

export const tokenStore = {
  get: () => sessionStorage.getItem(TOKEN_KEY),
  set: (token) => sessionStorage.setItem(TOKEN_KEY, token),
  clear: () => sessionStorage.removeItem(TOKEN_KEY),
}

// --- types (match the backend's response models) ----------------------------------------------------

// An error the API answered with (status code + its `detail` message + the request ID, decisions.md D-043).
export class ApiError extends Error {
  constructor(status, message, requestId = null) {
    super(message)
    this.status = status
    this.requestId = requestId
  }
}

// The API's `detail` is a sentence, or (for 422 validation errors) a list of { msg } objects.
function detailText(detail, status) {
  if (typeof detail === 'string') return detail
  if (Array.isArray(detail) && detail.length > 0 && typeof detail[0]?.msg === 'string') return detail[0].msg
  return `API answered ${status}`
}

// fetch() + base URL + token + timeout (5 s unless the call says otherwise) + readable errors.
async function request(path, init = {}, timeoutMs = 5000) {
  const headers = new Headers(init.headers)
  const token = tokenStore.get()
  if (token) headers.set('Authorization', `Bearer ${token}`)
  if (init.body) headers.set('Content-Type', 'application/json')

  const method = init.method ?? 'GET'
  const logPath = path.split('?')[0] // the query string (filters) is left out of the log
  let response
  try {
    response = await fetch(`${API_BASE_URL}${path}`, {
      ...init,
      headers,
      // A hanging backend shows as an error instead of loading forever; a caller's own signal can stop it too.
      signal: AbortSignal.any([AbortSignal.timeout(timeoutMs), ...(init.signal ? [init.signal] : [])]),
    })
  } catch (err) {
    if (init.signal?.aborted) throw err // the user pressed Stop: not a fault, nothing to log
    // No answer at all: backend down, network error or the timeout.
    const error = err instanceof Error ? `${err.name}: ${err.message}` : String(err)
    log.error('api.unreachable', { method, path: logPath, error })
    throw err
  }
  if (!response.ok) {
    const body = await response.json().catch(() => null)
    const requestId = body?.request_id ?? response.headers.get('X-Request-ID')
    let message = detailText(body?.detail, response.status)
    // 4xx = the request was refused (warning), 5xx = our bug (error). The request ID matches the API's log.
    const logLine = { method, path: logPath, status: response.status, requestId, message }
    if (response.status >= 500) log.error('api.error', logLine)
    else log.warn('api.error', logLine)
    // A server error is our bug: show the ID so the user can quote it and we can find the log lines.
    if (response.status >= 500 && requestId) message += ` (request ID ${requestId})`
    throw new ApiError(response.status, message, requestId)
  }
  return await response.json()
}

// --- costs (GET /costs/..., decisions.md D-039) ------------------------------------------------------

// Dashboard filters as they appear in the page URL; empty = "all".

// One page of a list endpoint (decisions.md D-047): ?limit=&offset= in, { items, total, ... } out.
export const PAGE_SIZE = 50

// GET /costs?team=&service=: the Gold daily rows, filtered, searched, sorted and paged.

// Only non-empty filters go into the query string.
function query(params) {
  const search = new URLSearchParams()
  for (const [key, value] of Object.entries(params)) {
    if (value) search.set(key, value)
  }
  const text = search.toString()
  return text ? `?${text}` : ''
}

export const fetchCostSummary = (filters) => request(`/costs/summary${query(filters)}`)

export const fetchCostBreakdown = (filters, groupBy, splitBy) =>
  request(`/costs/breakdown${query({ ...filters, group_by: groupBy, split_by: splitBy })}`).then((body) => body.items)

export const fetchFilterOptions = () => request('/costs/filters')

export const fetchCosts = (filters) => request(`/costs${query(filters)}`)

// --- anomalies (GET/PATCH /anomalies, decisions.md D-040) --------------------------------------------

// One row of the append-only audit trail (decisions.md D-046).

export const fetchAnomalies = (filters) => request(`/anomalies${query(filters)}`)

export const fetchAnomaly = (id) => request(`/anomalies/${encodeURIComponent(id)}`)

export const updateAnomalyStatus = (id, status, note) =>
  request(`/anomalies/${encodeURIComponent(id)}`, {
    method: 'PATCH',
    body: JSON.stringify({ status, note }),
  })

// --- budgets + untagged cost (decisions.md D-041) -----------------------------------------------------

export const fetchBudgetOverview = (month) => request(`/budgets/overview${query({ month })}`)

export const fetchUntagged = () => request('/costs/untagged')

// --- data health: pipeline runs + data quality (decisions.md D-042) ----------------------------------

// A stage summary is whatever the pipeline recorded, e.g. { rows: { aws: 50000, azure: 50000 } }.

export const fetchDataHealth = () => request('/pipeline/health')
// The data health page shows the 20 newest runs.
export const fetchPipelineRuns = () => request('/pipeline/runs?limit=20').then((page) => page.items)
export const fetchDqChecks = () => request('/pipeline/dq')

// --- endpoints ----------------------------------------------------------------------------------------
export const fetchHealth = () => request('/health')

export const fetchMe = () => request('/auth/me')

export const login = (email, password) =>
  request('/auth/login', { method: 'POST', body: JSON.stringify({ email, password }) })

// --- AI: policy assistant and recommendations --------------------------------------------------------
// A local model on a CPU takes seconds to tens of seconds, so these calls wait much longer than others.
const AI_TIMEOUT_MS = 180_000

export const getPolicyTopics = () => request('/chat/topics')

// `topic` limits the search to one policy document (metadata filter); left out = all policies.
// `signal` stops the question; the server notices the closed request and stops the model.
export const askAssistant = (question, topic, signal) =>
  request(
    '/chat',
    { method: 'POST', body: JSON.stringify(topic ? { question, topic } : { question }), signal },
    AI_TIMEOUT_MS,
  )

// The agent's audit trail (ai/agent.py): every tool call with input, output and status, and every step.

// Newest first.
export const fetchRecommendations = (anomalyId) =>
  request(`/recommendations${query({ anomaly_id: anomalyId })}`).then((page) => page.items)

// Every recommendation the user may see (the server limits team roles to their team), newest first.
export const fetchRecommendationPage = (filters) => request(`/recommendations${query(filters)}`)

export const draftRecommendation = (anomalyId) =>
  request(`/recommendations/${encodeURIComponent(anomalyId)}/draft`, { method: 'POST' }, AI_TIMEOUT_MS)

// Two endpoints, as in the assignment: POST /recommendations/{id}/approve and .../reject.
export const decideRecommendation = (id, decision, note) =>
  request(`/recommendations/${id}/${decision === 'approved' ? 'approve' : 'reject'}`, {
    method: 'POST',
    body: JSON.stringify({ note }),
  })

// Savings tracked (PDF workflow step 6). Monthly and one-off amounts are separate on purpose.

export const fetchSavings = () => request('/recommendations/savings')

export const executeRecommendation = (id) => request(`/recommendations/${id}/execute`, { method: 'POST' })

// --- FR-S01 commitment discount simulation (an estimate) ---------------------------------------------

export const fetchCommitmentSimulation = (params) =>
  request(
    `/costs/commitment-simulation${query({
      coverage: String(params.coverage),
      discount_pct: String(params.discount_pct),
      window_days: String(params.window_days),
      provider: params.provider,
      team: params.team,
    })}`,
  )

// --- FR-S02 Slack-style notification preview (nothing is sent) ---------------------------------------

export const fetchNotificationPreview = (anomalyId) =>
  request(`/anomalies/${encodeURIComponent(anomalyId)}/notification`)
