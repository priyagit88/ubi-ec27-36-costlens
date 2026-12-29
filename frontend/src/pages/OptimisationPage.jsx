import { useEffect, useState } from 'react'
import { useSearchParams } from 'react-router'
import { ApiError, fetchAnomalies, fetchAnomaly, fetchFilterOptions, fetchRecommendationPage } from '../api'
import { useAuth } from '../auth/AuthContext'
import { SeverityBadge } from '../components/anomalies/Badges'
import { RecommendationSection } from '../components/anomalies/RecommendationSection'
import { actionText, STATUS_WORD } from '../components/anomalies/recommendationText'
import { FilterSelect, Pager, SearchBox } from '../components/lists/ListControls'
import { CommitmentSimulator } from '../components/optimisation/CommitmentSimulator'
import { EmptyState, ErrorBox, Loading } from '../components/PageStates'
import { DateRangePicker } from '../components/ui/DateRangePicker'
import { InfoTip } from '../components/ui/InfoTip'
import { moneyCents, shortDate, teamName } from '../format'

const STATUSES = ['pending', 'approved', 'rejected', 'executed']
const PICK_PAGE = 6
const REC_PAGE = 8
const errorText = (err) => (err instanceof Error ? err.message : String(err))

// Optimisation workspace (assignment 6.1): pick an open anomaly, let the Optimisation Agent investigate it,
// read its step trace and evidence, and follow every recommendation to its decision. Plus the commitment
// discount simulator (FR-S01). Approving happens on the Approvals page, for team leads only.
export function OptimisationPage() {
  const { user, logout } = useAuth()
  const [params, setParams] = useSearchParams()
  const selectedId = params.get('id')
  const [q, setQ] = useState('')
  const [dates, setDates] = useState({ start: '', end: '' })
  const [pickOffset, setPickOffset] = useState(0)
  const [recOffset, setRecOffset] = useState(0)
  const [anomalies, setAnomalies] = useState(null)
  const [anomalyError, setAnomalyError] = useState(null)
  const [recStatus, setRecStatus] = useState(undefined)
  const [recs, setRecs] = useState(null)
  const [recError, setRecError] = useState(null)
  const [options, setOptions] = useState(null)
  const [reload, setReload] = useState(0)
  const [picked, setPicked] = useState(null)

  const canDraft = (team) =>
    user?.role === 'admin' || user?.role === 'finops' || (user?.role === 'team_lead' && user.team_id === team)

  useEffect(() => {
    fetchFilterOptions()
      .then(setOptions)
      .catch(() => setOptions(null))
  }, [])

  useEffect(() => {
    let current = true
    fetchAnomalies({
      status: 'open',
      q: q || undefined,
      start: dates.start || undefined,
      end: dates.end || undefined,
      limit: String(PICK_PAGE),
      offset: String(pickOffset),
    })
      .then((page) => {
        if (current) {
          setAnomalies(page)
          setAnomalyError(null)
        }
      })
      .catch((err) => {
        if (!current) return
        if (err instanceof ApiError && err.status === 401) logout()
        setAnomalyError(errorText(err))
      })
    return () => {
      current = false
    }
  }, [q, dates, pickOffset, reload, logout])

  useEffect(() => {
    let current = true
    fetchRecommendationPage({ status: recStatus, limit: String(REC_PAGE), offset: String(recOffset) })
      .then((page) => {
        if (current) {
          setRecs(page)
          setRecError(null)
        }
      })
      .catch((err) => current && setRecError(errorText(err)))
    return () => {
      current = false
    }
  }, [recStatus, recOffset, reload, selectedId])

  function select(id) {
    const next = new URLSearchParams(params)
    if (id) next.set('id', id)
    else next.delete('id')
    setParams(next)
  }

  // The chosen anomaly may be outside the open list (picked from the recommendations table): load it.
  useEffect(() => {
    let current = true
    if (selectedId)
      fetchAnomaly(selectedId)
        .then((a) => current && setPicked(a))
        .catch(() => current && setPicked(null))
    return () => {
      current = false
    }
  }, [selectedId])
  const selected =
    picked?.anomaly_id === selectedId ? picked : anomalies?.items.find((a) => a.anomaly_id === selectedId)

  return (
    <div className="app">
      <main className="container page">
        <div className="page-head">
          <div className="page-head__title">
            <h1>Optimisation</h1>
            <InfoTip label="How the agent works" align="start">
              The agent investigates an anomaly with its tools and drafts an action. Only the team's lead can approve
              it.
            </InfoTip>
          </div>
        </div>

        <div className="workspace">
          <section className="panel" aria-label="Open anomalies">
            <div className="panel__head">
              <h2>Open anomalies</h2>
              {anomalies && <span className="chip">{anomalies.total}</span>}
            </div>
            <SearchBox label="Search" placeholder="Service, team or ID" value={q} onSearch={(v) => {
                setQ(v)
                setPickOffset(0)
              }} />
            <DateRangePicker
              start={dates.start}
              end={dates.end}
              min={options?.first_day ?? undefined}
              max={options?.last_day ?? undefined}
              onChange={(start, end) => {
                setDates({ start, end })
                setPickOffset(0)
              }}
            />
            {anomalyError && (
              <ErrorBox
                title="Couldn't load anomalies"
                message={anomalyError}
                onRetry={() => setReload((r) => r + 1)}
              />
            )}
            {!anomalies && !anomalyError && <Loading label="Loading anomalies…" />}
            {anomalies && anomalies.items.length === 0 && (
              <EmptyState
                message="No open anomalies."
                hint={
                  q || dates.start || dates.end
                    ? 'Try another search or other dates.'
                    : 'Every cost spike has been reviewed.'
                }
              />
            )}
            {anomalies && anomalies.items.length > 0 && (
              <ul className="picklist">
                {anomalies.items.map((a) => (
                  <li key={a.anomaly_id}>
                    <button
                      type="button"
                      aria-current={a.anomaly_id === selectedId}
                      onClick={() => select(a.anomaly_id)}
                    >
                      <span className="strong">{a.service_name}</span>
                      <SeverityBadge severity={a.severity} />
                      <span className="muted">
                        {teamName(a.team)} · {shortDate(a.usage_date)}
                      </span>
                      <span className="strong">{moneyCents(a.actual_cost)}</span>
                    </button>
                  </li>
                ))}
              </ul>
            )}
            {anomalies && (
              <Pager total={anomalies.total} limit={PICK_PAGE} offset={pickOffset} onOffset={setPickOffset} />
            )}
          </section>

          <section className="panel" aria-label="Agent">
            {!selectedId && (
              <EmptyState
                message="Pick an anomaly on the left."
                hint="The agent's recommendation and its step trace show up here."
              />
            )}
            {selectedId && (
              <div className="stack">
                <div className="panel__head">
                  <div className="panel__title">
                    <h2>{selected ? `${selected.service_name}, ${teamName(selected.team)}` : selectedId}</h2>
                    {selected && (
                      <span className="chip">
                        {moneyCents(selected.actual_cost)} vs {moneyCents(selected.expected_cost)} expected
                      </span>
                    )}
                  </div>
                  <a className="btn" href={`/anomalies?id=${encodeURIComponent(selectedId)}`}>
                    Open anomaly
                  </a>
                </div>
                <RecommendationSection
                  key={selectedId}
                  anomalyId={selectedId}
                  canDraft={selected ? canDraft(selected.team) : false}
                  traceOpen
                />
              </div>
            )}
          </section>
        </div>

        <section className="panel" aria-label="Recommendations">
          <div className="panel__head">
            <div className="panel__title">
              <h2>Recommendations</h2>
              {recs && <span className="chip">{recs.total} in total</span>}
            </div>
            <FilterSelect
              label="Status"
              value={recStatus}
              options={STATUSES}
              allLabel="All statuses"
              format={(s) => STATUS_WORD[s]}
              onChange={(v) => {
                setRecStatus(v)
                setRecOffset(0)
              }}
            />
          </div>
          {recError && (
            <ErrorBox
              title="Couldn't load recommendations"
              message={recError}
              onRetry={() => setReload((r) => r + 1)}
            />
          )}
          {!recs && !recError && <Loading label="Loading recommendations…" />}
          {recs && recs.items.length === 0 && (
            <EmptyState message="No recommendations yet." />
          )}
          {recs && recs.items.length > 0 && (
            <div className="table-wrap">
              <table className="table table--stack">
                <thead>
                  <tr>
                    <th>Anomaly</th>
                    <th>Team</th>
                    <th>Action</th>
                    <th className="r">Estimated saving</th>
                    <th>Status</th>
                    <th>Drafted by</th>
                  </tr>
                </thead>
                <tbody>
                  {recs.items.map((r) => (
                    <tr key={r.id}>
                      <td data-label="Anomaly">
                        <button type="button" className="link" onClick={() => select(r.anomaly_id)}>
                          {r.anomaly_id}
                        </button>
                      </td>
                      <td data-label="Team">{teamName(r.team)}</td>
                      <td data-label="Action" data-title>{actionText(r)}</td>
                      <td data-label="Estimated saving" className="r">
                        {moneyCents(r.estimated_savings)}{' '}
                        <span className="muted">{r.savings_period === 'month' ? '/ month' : 'once'}</span>
                      </td>
                      <td data-label="Status">{STATUS_WORD[r.status]}</td>
                      <td data-label="Drafted by" className="muted">{r.created_by}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
          {recs && <Pager total={recs.total} limit={REC_PAGE} offset={recOffset} onOffset={setRecOffset} />}
        </section>

        <CommitmentSimulator providers={options?.providers ?? []} />
      </main>
    </div>
  )
}
