// Small, made-up API answers for the page tests (the shapes match src/api.ts).
import type {
  Anomaly, AnomalyDetail, AnomalyPage, BudgetOverview, CostSummary, DataHealth, DqCheck, FilterOptions,
  PipelineRun, UntaggedReport,
} from '../api'

export const OPTIONS: FilterOptions = {
  first_day: '2026-09-01', last_day: '2026-11-29', providers: ['aws', 'azure'],
  teams: ['payments', 'search'], environments: ['prod', 'dev'], service_categories: ['Compute'],
  services: ['Amazon Elastic Compute Cloud'],
}

export const SUMMARY: CostSummary = {
  measure: 'billed', total_cost: 249469.59, billed_cost: 249469.59, effective_cost: 238184.55,
  discount_savings: 11285.04, days: 90, daily_average: 2771.88, teams: 8, services: 20,
  first_day: '2026-09-01', last_day: '2026-11-29',
}

export const ANOMALY: Anomaly = {
  anomaly_id: 'anom-1', usage_date: '2026-11-24', day_type: 'weekday', provider: 'azure', team: 'payments',
  environment: 'prod', service_name: 'SQL Database', service_category: 'Database', actual_cost: 64.7,
  expected_cost: 35.2, cost_delta: 29.5, z_score: 5.2, severity: 'critical', status: 'open', note: null,
  status_updated_by: null, status_updated_at: null,
}

export const ANOMALY_PAGE: AnomalyPage = {
  items: [ANOMALY, { ...ANOMALY, anomaly_id: 'anom-2', team: 'search', usage_date: '2026-11-20', severity: 'medium' }],
  total: 2, limit: 50, offset: 0, status_counts: { open: 2, acknowledged: 0, resolved: 0 },
}

export const ANOMALY_DETAIL: AnomalyDetail = {
  ...ANOMALY,
  series: [{ day: '2026-11-23', cost: 35 }, { day: '2026-11-24', cost: 64.7 }],
  history: [{
    id: 1, created_at: '2026-12-06T07:00:00Z', user_id: 3, user_name: 'Pay Lead', user_role: 'team_lead',
    action: 'anomaly.status_changed', entity_type: 'anomaly', entity_id: 'anom-1',
    old_value: { status: 'open' }, new_value: { status: 'acknowledged' }, note: 'planned load test',
  }],
}

export const BUDGETS: BudgetOverview = {
  as_of: '2026-11-29', month: '2026-11-01', months: ['2026-10-01', '2026-11-01'], days_in_month: 30,
  days_with_data: 29, budget: 79000, actual: 76888, forecast: 79736, forecast_pct: 1.01, status: 'over',
  method: 'Weekday-aware run rate', teams: [
    { team: 'payments', budget: 9000, actual: 8000, forecast: 8300, forecast_pct: 0.92, status: 'at_risk' },
    { team: 'search', budget: 10000, actual: 6000, forecast: 6200, forecast_pct: 0.62, status: 'on_track' },
  ],
  history: [
    { month: '2026-10-01', budget: 79000, actual: 70000, forecast: 70000, complete: true, status: 'on_track' },
    { month: '2026-11-01', budget: 79000, actual: 76888, forecast: 79736, complete: false, status: 'over' },
  ],
}

export const UNTAGGED: UntaggedReport = {
  untagged_cost: 12000, total_cost: 249469.59, share: 0.048,
  months: [{ month: '2026-11-01', untagged_cost: 4000, total_cost: 80000, share: 0.05 }],
  top_services: [{ service_name: 'Storage', provider: 'azure', cost: 3000 }],
}

export const RUN: PipelineRun = {
  run_id: 'run-ok', period: '2026-09-01_2026-11-29', providers: ['aws', 'azure'], generate: false,
  status: 'succeeded', started_at: '2026-12-06T07:00:00Z', finished_at: '2026-12-06T07:00:30Z',
  duration_seconds: 30, error: null,
  stages: [
    { name: 'bronze', status: 'succeeded', seconds: 2, summary: { rows: { aws: 50000, azure: 50000 } } },
    { name: 'gold', status: 'succeeded', seconds: 1.5, summary: { rows: 27180 } },
  ],
}

export const FAILED_RUN: PipelineRun = {
  ...RUN, run_id: 'run-bad', status: 'failed', started_at: '2026-12-06T08:00:00Z', error: 'quality: 1 error check failed',
  stages: [{ name: 'quality', status: 'failed', seconds: 0.4, summary: {} }],
}

export const HEALTH: DataHealth = {
  data_first_day: '2026-09-01', data_last_day: '2026-11-29', latest_run: RUN, last_success: RUN,
  dq: { total: 16, passed: 16, warnings: 0, failed: 0, run_at: '2026-12-06T07:00:10Z' },
  detector: { run_id: 'run-ok', planted: 20, caught: 18, recall: 0.9, precision: 1 },
}

export const CHECKS: DqCheck[] = [{
  check_name: 'required_focus_columns_present', provider: 'aws', period: RUN.period, severity: 'error',
  status: 'pass', failed_rows: 0, total_rows: 50000, details: 'all present', run_at: '2026-12-06T07:00:10Z',
}]

const none = { count: 0, monthly: 0, one_off: 0 }
export const NO_SAVINGS = { realised: none, approved: none, pending: none, by_team: [] }
