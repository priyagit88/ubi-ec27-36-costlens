import { useEffect, useMemo, useState } from 'react'
import { useSearchParams } from 'react-router'
import { ApiError, fetchAnomalies, fetchFilterOptions } from '../api'
import { useAuth } from '../auth/AuthContext'
import { AnomalyDetailPanel } from '../components/anomalies/AnomalyDetailPanel'
import { SeverityBadge, StatusBadge } from '../components/anomalies/Badges'
import { FilterSelect, Pager, SearchBox } from '../components/lists/ListControls'
import { DateRangePicker } from '../components/ui/DateRangePicker'
import { ClearFiltersButton, EmptyState, ErrorBox, Loading } from '../components/PageStates'
import { InfoTip } from '../components/ui/InfoTip'
import { ResizeHandle } from '../components/ui/ResizeHandle'
import { moneyCents, providerName, shortDate, teamName } from '../format'

const FILTER_KEYS = ['start', 'end', 'provider', 'team', 'severity', 'status', 'q', 'offset']

const PANEL = { initial: 33, min: 30, max: 70 } // width of the details panel, % of the page

const capitalise = (s) => s.charAt(0).toUpperCase() + s.slice(1)

// Anomalies (Step B.7 + F.5): every flagged cost spike, filterable, with a detail panel and review status.
// URL example: /anomalies?severity=critical&status=open&q=ec2&offset=50&id=anom-1a2b3c4d5e6f
export function AnomaliesPage() {
  const { user, logout } = useAuth()
  const [searchParams, setSearchParams] = useSearchParams()
  const [options, setOptions] = useState(null)
  const [list, setList] = useState(null)
  const [error, setError] = useState(null)
  // Bumped after a status change or by "Retry", to load the same list again.
  const [version, setVersion] = useState(0)
  const [panelWidth, setPanelWidth] = useState(PANEL.initial) // kept while moving from one anomaly to the next

  const filters = useMemo(() => {
    const f = {}
    for (const key of FILTER_KEYS) {
      const value = searchParams.get(key)
      if (value) f[key] = value
    }
    return f
  }, [searchParams])
  const selectedId = searchParams.get('id')

  const seesAllTeams = user?.role === 'admin' || user?.role === 'finops'
  const requestKey = `${JSON.stringify(filters)}|${version}`
  const loading = list?.key !== requestKey && error?.key !== requestKey

  useEffect(() => {
    fetchFilterOptions()
      .then(setOptions)
      .catch(() => setOptions(null))
  }, [])

  useEffect(() => {
    let current = true
    fetchAnomalies(filters)
      .then((page) => current && setList({ key: requestKey, page }))
      .catch((err) => {
        if (!current) return
        if (err instanceof ApiError && err.status === 401) logout()
        setError({ key: requestKey, message: err instanceof Error ? err.message : String(err) })
      })
    return () => {
      current = false
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps -- requestKey captures filters + version
  }, [requestKey])

  function setParam(key, value) {
    const next = new URLSearchParams(searchParams)
    if (value) next.set(key, value)
    else next.delete(key)
    // A new filter or search starts again at the first page; opening a row or paging does not.
    if (key !== 'offset' && key !== 'id') next.delete('offset')
    setSearchParams(next)
  }

  // Both ends of the date range in one URL update.
  function setRange(start, end) {
    const next = new URLSearchParams(searchParams)
    for (const [key, value] of [['start', start], ['end', end]]) {
      if (value) next.set(key, value)
      else next.delete(key)
    }
    next.delete('offset')
    setSearchParams(next)
  }

  // admin/finops may change any anomaly, a team lead only their own team's, a viewer none.
  const canEdit = (team) => seesAllTeams || (user?.role === 'team_lead' && user.team_id === team)

  const page = list?.page
  const items = page?.items ?? []
  const counts = page?.status_counts ?? { open: 0, acknowledged: 0, resolved: 0 }
  const hasFilters = Object.keys(filters).some((k) => k !== 'offset')

  return (
    <div className="app">
      <main className="container page">
        <div className="page-head">
          <div className="page-head__title">
            <h1>Cost anomalies</h1>
            <InfoTip label="How anomalies are found" align="start">
              A day is flagged when a service costs far more than its usual level: compared with the 14 days
              before of the same type (weekday or weekend), z-score at least 3 and at least 50% above expected.
            </InfoTip>
          </div>
        </div>

        <div className="toolbar toolbar--pills">
          <SearchBox
            label="Search"
            placeholder="Service, team, environment or ID"
            value={filters.q ?? ''}
            onSearch={(q) => setParam('q', q)}
          />
          <div className="toolbar__scroll">
            <DateRangePicker
              start={filters.start ?? ''}
              end={filters.end ?? ''}
              min={options?.first_day ?? undefined}
              max={options?.last_day ?? undefined}
              onChange={setRange}
            />
            <FilterSelect
              label="Severity"
              value={filters.severity}
              options={['critical', 'high', 'medium']}
              format={capitalise}
              onChange={(v) => setParam('severity', v)}
            />
            <FilterSelect
              label="Status"
              value={filters.status}
              options={['open', 'acknowledged', 'resolved']}
              format={capitalise}
              onChange={(v) => setParam('status', v)}
            />
            <FilterSelect
              label="Provider"
              value={filters.provider}
              options={options?.providers ?? []}
              format={providerName}
              onChange={(v) => setParam('provider', v)}
            />
            {seesAllTeams && (
              <FilterSelect
                label="Team"
                value={filters.team}
                options={options?.teams ?? []}
                format={teamName}
                onChange={(v) => setParam('team', v)}
              />
            )}
          </div>
          {hasFilters && (
            <button type="button" onClick={() => setSearchParams(new URLSearchParams())} className="link">
              Reset filters
            </button>
          )}
        </div>

        {error?.key === requestKey && (
          <ErrorBox title="Couldn't load anomalies" message={error.message} onRetry={() => setVersion((v) => v + 1)} />
        )}

        <div className={`split ${selectedId ? 'split--open' : ''}`} style={{ '--panel-width': `${panelWidth}%` }}>
          {!list && loading && <Loading label="Loading anomalies…" />}
          {list && (
            <section className={`panel ${loading ? 'stale' : ''}`} aria-busy={loading}>
              <p className="table-meta" aria-live="polite">
                <span className="strong">{list.page.total}</span> anomalies: {counts.open} open · {counts.acknowledged}{' '}
                acknowledged · {counts.resolved} resolved
              </p>
              {items.length === 0 ? (
                <EmptyState
                  message="No anomalies match these filters."
                  hint={
                    hasFilters
                      ? 'Try a wider date range or fewer filters.'
                      : 'The detector has not flagged any cost spikes.'
                  }
                  action={hasFilters && <ClearFiltersButton onClick={() => setSearchParams(new URLSearchParams())} />}
                />
              ) : (
                <div className="table-wrap">
                  <table className="table table--stack">
                    <thead>
                      <tr>
                        <th className="pick">Date</th>
                        <th>Team · env · service</th>
                        <th>Provider</th>
                        <th className="r">Actual</th>
                        <th className="r">Expected</th>
                        <th>Severity</th>
                        <th>Status</th>
                      </tr>
                    </thead>
                    <tbody>
                      {items.map((a) => (
                        <tr
                          key={a.anomaly_id}
                          onClick={() => setParam('id', a.anomaly_id)}
                          className={`row--pick ${a.anomaly_id === selectedId ? 'row--selected' : ''}`}
                        >
                          <td data-label="Date" className="nowrap">
                            {/* a real button so the row can be opened with the keyboard */}
                            <button
                              type="button"
                              className="link"
                              onClick={(e) => {
                                e.stopPropagation()
                                setParam('id', a.anomaly_id)
                              }}
                            >
                              {shortDate(a.usage_date)}
                            </button>
                          </td>
                          <td data-label="Team · env · service" data-title>
                            {teamName(a.team)} · {a.environment} · <span className="muted">{a.service_name}</span>
                          </td>
                          <td data-label="Provider">{providerName(a.provider)}</td>
                          <td data-label="Actual" className="r strong">{moneyCents(a.actual_cost)}</td>
                          <td data-label="Expected" className="r muted">{moneyCents(a.expected_cost)}</td>
                          <td data-label="Severity">
                            <SeverityBadge severity={a.severity} />
                          </td>
                          <td data-label="Status">
                            <StatusBadge status={a.status} />
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              )}
              <Pager
                total={list.page.total}
                limit={list.page.limit}
                offset={list.page.offset}
                onOffset={(offset) => setParam('offset', offset ? String(offset) : null)}
              />
            </section>
          )}

          {selectedId && (
            <div className="drawer-area">
              <ResizeHandle label="Resize the details panel" value={panelWidth} {...PANEL} onChange={setPanelWidth} />
              <div className="drawer">
                <AnomalyDetailPanel
                  anomalyId={selectedId}
                  canEdit={canEdit}
                  onClose={() => setParam('id', null)}
                  onSaved={() => setVersion((v) => v + 1)}
                />
              </div>
            </div>
          )}
        </div>
      </main>
    </div>
  )
}
