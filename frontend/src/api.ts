// All calls to the CostLens API go through this file, so the base URL, the login token and error
// handling live in one place.

import { log } from './log'

// Set at build time from VITE_API_BASE_URL (.env / Docker build arg); falls back to the local API.
export const API_BASE_URL: string = import.meta.env.VITE_API_BASE_URL ?? 'http://localhost:8000'

// --- login token ------------------------------------------------------------------------------------
// Kept in sessionStorage: survives a page refresh, cleared when the tab is closed (decisions.md D-037).
const TOKEN_KEY = 'costlens.token'

export const tokenStore = {
  get: (): string | null => sessionStorage.getItem(TOKEN_KEY),
  set: (token: string) => sessionStorage.setItem(TOKEN_KEY, token),
  clear: () => sessionStorage.removeItem(TOKEN_KEY),
}

// --- types (match the backend's response models) ----------------------------------------------------
export type Role = 'admin' | 'finops' | 'team_lead' | 'viewer'

export type User = {
  id: number
  email: string
  full_name: string
  role: Role
  team_id: string | null
  team_name: string | null
}

export type Health = {
  status: 'ok' | 'degraded' | 'down' // degraded = the AI models are not ready, everything else works
  version?: string
  uptime_seconds?: number
  database_ms?: number | null
  database: 'up' | 'down'
  ai: 'up' | 'no_model' | 'down' // local AI models (Ollama), decisions.md D-052
}

type LoginResponse = {
  access_token: string
  token_type: 'bearer'
  expires_in: number
  user: User
}

// An error the API answered with (status code + its `detail` message + the request ID, decisions.md D-043).
export class ApiError extends Error {
  status: number
  requestId: string | null

  constructor(status: number, message: string, requestId: string | null = null) {
    super(message)
    this.status = status
    this.requestId = requestId
  }
}

// The API's `detail` is a sentence, or (for 422 validation errors) a list of { msg } objects.
function detailText(detail: unknown, status: number): string {
  if (typeof detail === 'string') return detail
  if (Array.isArray(detail) && detail.length > 0 && typeof detail[0]?.msg === 'string') return detail[0].msg
  return `API answered ${status}`
}

// fetch() + base URL + token + timeout (5 s unless the call says otherwise) + readable errors.
async function request<T>(path: string, init: RequestInit = {}, timeoutMs = 5000): Promise<T> {
  const headers = new Headers(init.headers)
  const token = tokenStore.get()
  if (token) headers.set('Authorization', `Bearer ${token}`)
  if (init.body) headers.set('Content-Type', 'application/json')

  const method = init.method ?? 'GET'
  const logPath = path.split('?')[0] // the query string (filters) is left out of the log
  let response: Response
  try {
    response = await fetch(`${API_BASE_URL}${path}`, {
      ...init,
      headers,
      signal: AbortSignal.timeout(timeoutMs), // a hanging backend shows as an error instead of loading forever
    })
  } catch (err) {
    // No answer at all: backend down, network error or the timeout.
    const error = err instanceof Error ? `${err.name}: ${err.message}` : String(err)
    log.error('api.unreachable', { method, path: logPath, error })
    throw err
  }
  if (!response.ok) {
    const body = await response.json().catch(() => null)
    const requestId: string | null = body?.request_id ?? response.headers.get('X-Request-ID')
    let message = detailText(body?.detail, response.status)
    // 4xx = the request was refused (warning), 5xx = our bug (error). The request ID matches the API's log.
    const logLine = { method, path: logPath, status: response.status, requestId, message }
    if (response.status >= 500) log.error('api.error', logLine)
    else log.warn('api.error', logLine)
    // A server error is our bug: show the ID so the user can quote it and we can find the log lines.
    if (response.status >= 500 && requestId) message += ` (request ID ${requestId})`
    throw new ApiError(response.status, message, requestId)
  }
  return (await response.json()) as T
}

// --- costs (GET /costs/..., decisions.md D-039) ------------------------------------------------------
export type Measure = 'billed' | 'effective'
export type GroupBy = 'day' | 'provider' | 'team' | 'environment' | 'service_category' | 'service_name'

// Dashboard filters as they appear in the page URL; empty = "all".
export type CostFilters = {
  start?: string
  end?: string
  provider?: string
  team?: string
  environment?: string
  service_category?: string
  measure?: Measure
}

export type CostSummary = {
  measure: Measure
  total_cost: number
  billed_cost: number
  effective_cost: number
  discount_savings: number
  days: number
  daily_average: number
  teams: number
  services: number
  first_day: string | null
  last_day: string | null
}

export type BreakdownItem = { key: string; split: string | null; cost: number }

export type FilterOptions = {
  first_day: string | null
  last_day: string | null
  providers: string[]
  teams: string[]
  environments: string[]
  service_categories: string[]
  services: string[]
}

// One page of a list endpoint (decisions.md D-047): ?limit=&offset= in, { items, total, ... } out.
export type Page<T> = { items: T[]; total: number; limit: number; offset: number }
export type Paging = { q?: string; limit?: string; offset?: string }
export const PAGE_SIZE = 50

// GET /costs?team=&service=: the Gold daily rows, filtered, searched, sorted and paged.
export type CostSort = 'date_desc' | 'date_asc' | 'cost_desc' | 'cost_asc'
export type CostListFilters = Omit<CostFilters, 'measure'> & Paging & { service?: string; sort?: CostSort }
export type CostRow = {
  usage_date: string
  provider: string
  team: string
  environment: string
  service_name: string
  service_category: string
  billed_cost: number
  effective_cost: number
}
export type CostPage = Page<CostRow> & { billed_total: number; effective_total: number }

// Only non-empty filters go into the query string.
function query(params: Record<string, string | undefined>): string {
  const search = new URLSearchParams()
  for (const [key, value] of Object.entries(params)) {
    if (value) search.set(key, value)
  }
  const text = search.toString()
  return text ? `?${text}` : ''
}

export const fetchCostSummary = (filters: CostFilters) =>
  request<CostSummary>(`/costs/summary${query(filters)}`)

export const fetchCostBreakdown = (filters: CostFilters, groupBy: GroupBy, splitBy?: GroupBy) =>
  request<{ items: BreakdownItem[] }>(
    `/costs/breakdown${query({ ...filters, group_by: groupBy, split_by: splitBy })}`,
  ).then((body) => body.items)

export const fetchFilterOptions = () => request<FilterOptions>('/costs/filters')

export const fetchCosts = (filters: CostListFilters) => request<CostPage>(`/costs${query(filters)}`)

// --- anomalies (GET/PATCH /anomalies, decisions.md D-040) --------------------------------------------
export type Severity = 'medium' | 'high' | 'critical'
export type AnomalyStatus = 'open' | 'acknowledged' | 'resolved'

export type AnomalyFilters = {
  start?: string
  end?: string
  provider?: string
  team?: string
  severity?: Severity
  status?: AnomalyStatus
} & Paging

export type Anomaly = {
  anomaly_id: string
  usage_date: string
  day_type: string
  provider: string
  team: string
  environment: string
  service_name: string
  service_category: string
  actual_cost: number
  expected_cost: number
  cost_delta: number
  z_score: number
  severity: Severity
  status: AnomalyStatus
  note: string | null
  status_updated_by: string | null
  status_updated_at: string | null
}

// One row of the append-only audit trail (decisions.md D-046).
export type AuditEntry = {
  id: number
  created_at: string
  user_id: number
  user_name: string
  user_role: Role
  action: string
  entity_type: string
  entity_id: string
  old_value: Record<string, unknown> | null
  new_value: Record<string, unknown> | null
  note: string | null
}

export type AnomalyDetail = Anomaly & {
  series: { day: string; cost: number }[]
  history: AuditEntry[] // every status change, newest first
}

export type AnomalyPage = Page<Anomaly> & { status_counts: Record<AnomalyStatus, number> }

export const fetchAnomalies = (filters: AnomalyFilters) => request<AnomalyPage>(`/anomalies${query(filters)}`)

export const fetchAnomaly = (id: string) => request<AnomalyDetail>(`/anomalies/${encodeURIComponent(id)}`)

export const updateAnomalyStatus = (id: string, status: AnomalyStatus, note: string) =>
  request<Anomaly>(`/anomalies/${encodeURIComponent(id)}`, {
    method: 'PATCH',
    body: JSON.stringify({ status, note }),
  })

// --- budgets + untagged cost (decisions.md D-041) -----------------------------------------------------
export type BudgetStatus = 'on_track' | 'at_risk' | 'over'

export type TeamBudget = {
  team: string
  budget: number
  actual: number
  forecast: number
  forecast_pct: number | null
  status: BudgetStatus
}

export type MonthBudget = {
  month: string
  budget: number
  actual: number
  forecast: number
  complete: boolean
  status: BudgetStatus
}

export type BudgetOverview = {
  as_of: string | null
  month: string
  months: string[]
  days_in_month: number
  days_with_data: number
  budget: number
  actual: number
  forecast: number
  forecast_pct: number | null
  status: BudgetStatus
  method: string
  teams: TeamBudget[]
  history: MonthBudget[]
}

export type UntaggedReport = {
  untagged_cost: number
  total_cost: number
  share: number
  months: { month: string; untagged_cost: number; total_cost: number; share: number }[]
  top_services: { service_name: string; provider: string; cost: number }[]
}

export const fetchBudgetOverview = (month?: string) =>
  request<BudgetOverview>(`/budgets/overview${query({ month })}`)

export const fetchUntagged = () => request<UntaggedReport>('/costs/untagged')

// --- data health: pipeline runs + data quality (decisions.md D-042) ----------------------------------
export type RunStatus = 'running' | 'succeeded' | 'failed'
export type StageStatus = 'succeeded' | 'failed' | 'skipped'
export type DqStatus = 'pass' | 'warn' | 'fail'

// A stage summary is whatever the pipeline recorded, e.g. { rows: { aws: 50000, azure: 50000 } }.
export type SummaryValue = string | number | boolean | null | SummaryValue[] | { [key: string]: SummaryValue }

export type PipelineStage = {
  name: string
  status: StageStatus
  seconds: number
  summary: Record<string, SummaryValue>
}

export type PipelineRun = {
  run_id: string
  period: string
  providers: string[]
  generate: boolean
  status: RunStatus
  started_at: string
  finished_at: string | null
  duration_seconds: number | null
  error: string | null
  stages: PipelineStage[]
}

export type DqCheck = {
  check_name: string
  provider: string
  period: string
  severity: 'error' | 'warning'
  status: DqStatus
  failed_rows: number
  total_rows: number
  details: string
  run_at: string
}

export type DataHealth = {
  data_first_day: string | null
  data_last_day: string | null
  latest_run: PipelineRun | null
  last_success: PipelineRun | null
  dq: { total: number; passed: number; warnings: number; failed: number; run_at: string | null }
  detector: { run_id: string; planted: number; caught: number; recall: number; precision: number } | null
}

export const fetchDataHealth = () => request<DataHealth>('/pipeline/health')
// The data health page shows the 20 newest runs.
export const fetchPipelineRuns = () =>
  request<Page<PipelineRun>>('/pipeline/runs?limit=20').then((page) => page.items)
export const fetchDqChecks = () => request<DqCheck[]>('/pipeline/dq')

// --- endpoints ----------------------------------------------------------------------------------------
export const fetchHealth = () => request<Health>('/health')

export const fetchMe = () => request<User>('/auth/me')

export const login = (email: string, password: string) =>
  request<LoginResponse>('/auth/login', { method: 'POST', body: JSON.stringify({ email, password }) })

// --- AI: policy assistant and recommendations --------------------------------------------------------
// A local model on a CPU takes seconds to tens of seconds, so these calls wait much longer than others.
const AI_TIMEOUT_MS = 180_000

export type Citation = { doc_id: string; title: string; section: string; text: string }
export type AssistantAnswer = { answered: boolean; answer: string; citations: Citation[] }

export type PolicyTopic = { id: string; title: string }

export const getPolicyTopics = () => request<PolicyTopic[]>('/chat/topics')

// `topic` limits the search to one policy document (metadata filter); left out = all policies.
export const askAssistant = (question: string, topic?: string) =>
  request<AssistantAnswer>('/chat',
    { method: 'POST', body: JSON.stringify(topic ? { question, topic } : { question }) }, AI_TIMEOUT_MS)

export type RecommendationStatus = 'pending' | 'approved' | 'rejected' | 'executed'

// The agent's audit trail (ai/agent.py): every tool call with input, output and status, and every step.
export type ToolCall = {
  step: number
  tool: string
  called_by: 'model' | 'agent'
  input: Record<string, unknown>
  output: unknown
  status: 'ok' | 'repeat' | 'refused' | 'error'
  error: string | null
  ms: number
}

export type AgentStep =
  | { kind: 'model'; step: number; turn: number; asked_for: string[]; text: string; ms: number }
  | ({ kind: 'tool' } & Omit<ToolCall, 'output'>)
  | { kind: 'stop'; step: number; reason: string }
  | { kind: 'explain'; step: number; ms?: number; skipped?: string }

export type RecommendationEvidence = {
  tool_calls?: ToolCall[]
  steps?: AgentStep[]
  policies?: { doc_id: string; title: string; section: string }[]
  stopped_by?: string
  model_turns?: number
  limits?: { max_model_turns: number; max_tool_calls: number; timeout_seconds: number }
}

export type Recommendation = {
  id: number
  anomaly_id: string
  team: string
  provider?: string
  service_name?: string
  created_at?: string
  evidence?: RecommendationEvidence
  resource_id: string | null
  action: 'stop' | 'resize' | 'investigate'
  current_size: string | null
  target_size: string | null
  estimated_savings: number
  savings_period: 'month' | 'one-off'
  savings_basis: string
  explanation: string
  status: RecommendationStatus
  created_by: string
  decided_by: string | null
  decision_note: string | null
  executed_by: string | null
  can_decide: boolean // the server's answer for the logged-in user; it enforces the same rule
  can_execute: boolean
}

// Newest first.
export const fetchRecommendations = (anomalyId: string) =>
  request<Page<Recommendation>>(`/recommendations${query({ anomaly_id: anomalyId })}`).then((page) => page.items)

// Every recommendation the user may see (the server limits team roles to their team), newest first.
export const fetchRecommendationPage = (filters: { status?: RecommendationStatus } & Paging) =>
  request<Page<Recommendation>>(`/recommendations${query(filters)}`)

export const draftRecommendation = (anomalyId: string) =>
  request<Recommendation>(`/recommendations/${encodeURIComponent(anomalyId)}/draft`, { method: 'POST' },
    AI_TIMEOUT_MS)

// Two endpoints, as in the assignment: POST /recommendations/{id}/approve and .../reject.
export const decideRecommendation = (id: number, decision: 'approved' | 'rejected', note: string) =>
  request<Recommendation>(`/recommendations/${id}/${decision === 'approved' ? 'approve' : 'reject'}`, {
    method: 'POST',
    body: JSON.stringify({ note }),
  })

// Savings tracked (PDF workflow step 6). Monthly and one-off amounts are separate on purpose.
export type SavingsFigure = { count: number; monthly: number; one_off: number }
export type SavingsSummary = {
  realised: SavingsFigure // executed
  approved: SavingsFigure // approved, waiting to run
  pending: SavingsFigure // waiting for the team lead
  by_team: { team: string; realised: SavingsFigure; approved: SavingsFigure; pending: SavingsFigure }[]
}

export const fetchSavings = () => request<SavingsSummary>('/recommendations/savings')

export const executeRecommendation = (id: number) =>
  request<Recommendation>(`/recommendations/${id}/execute`, { method: 'POST' })

// --- FR-S01 commitment discount simulation (an estimate) ---------------------------------------------
export type CommitmentSimulation = {
  window_start: string | null
  window_end: string | null
  days: number
  coverage: number
  discount_pct: number
  on_demand_cost: number
  cost_with_commitment: number
  savings: number
  savings_pct: number
  monthly_on_demand: number
  monthly_commitment: number
  monthly_savings: number
  utilisation: number
  recommended_coverage: number
  curve: { coverage: number; monthly_savings: number; utilisation: number }[]
  note: string
}

export const fetchCommitmentSimulation = (params: {
  coverage: number; discount_pct: number; window_days: number; provider?: string; team?: string
}) =>
  request<CommitmentSimulation>(`/costs/commitment-simulation${query({
    coverage: String(params.coverage), discount_pct: String(params.discount_pct),
    window_days: String(params.window_days), provider: params.provider, team: params.team,
  })}`)

// --- FR-S02 Slack-style notification preview (nothing is sent) ---------------------------------------
export type SlackText = { type: string; text: string }
export type SlackBlock = {
  type: string
  text?: SlackText
  fields?: SlackText[]
  elements?: { type: string; text?: SlackText | string; url?: string; style?: string }[]
}
export type NotificationPreview = { channel: string; text: string; blocks: SlackBlock[] }

export const fetchNotificationPreview = (anomalyId: string) =>
  request<NotificationPreview>(`/anomalies/${encodeURIComponent(anomalyId)}/notification`)
