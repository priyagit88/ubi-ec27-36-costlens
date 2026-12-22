import { useEffect, useState } from 'react'
import { Link } from 'react-router'
import { fetchSavings } from '../../api'
import { moneyCents, teamName } from '../../format'
import { EmptyState, ErrorBox, Loading } from '../PageStates'
import { InfoTip } from '../ui/InfoTip'

// "$120 / month + $12 one-off": the two kinds of saving are never added together.
function amount(f) {
  const parts = []
  if (f.monthly > 0 || f.one_off === 0) parts.push(`${moneyCents(f.monthly)} / month`)
  if (f.one_off > 0) parts.push(`${moneyCents(f.one_off)} one-off`)
  return parts.join(' + ')
}

const count = (f) => `${f.count} recommendation${f.count === 1 ? '' : 's'}`

const STAGES = [
  { key: 'realised', label: 'Realised', note: 'Approved and carried out' },
  { key: 'approved', label: 'Approved', note: 'Waiting to be carried out' },
  { key: 'pending', label: 'In approval', note: "Waiting for the team lead's decision" },
]

// Savings tracked: the last step of the workflow (anomaly -> agent drafts -> lead approves -> saved).
// All recommendations so far, so it ignores the cost filters above.
export function SavingsPanel({ showTeams }) {
  const [data, setData] = useState(null)
  const [error, setError] = useState(null)
  const [attempt, setAttempt] = useState(0)

  useEffect(() => {
    let current = true
    fetchSavings()
      .then((d) => current && setData(d))
      .catch((err) => current && setError(err instanceof Error ? err.message : String(err)))
    return () => {
      current = false
    }
  }, [attempt])

  function retry() {
    setError(null) // back to the loading state, then ask again
    setAttempt((a) => a + 1)
  }

  const total = data ? data.realised.count + data.approved.count + data.pending.count : 0

  return (
    <section className="panel" aria-label="Optimisation savings">
      <div className="panel__head">
        <div className="panel__title">
          <h2>Optimisation savings</h2>
          <InfoTip label="About optimisation savings">
            Estimated savings of the agent's recommendations, all time. The filters above don't apply.
          </InfoTip>
        </div>
      </div>

      {error && <ErrorBox title="Couldn't load savings" message={error} onRetry={retry} />}
      {!data && !error && <Loading label="Loading savings…" />}

      {data && total === 0 && (
        <EmptyState
          message="No recommendations yet."
          hint="Draft one from an anomaly and its saving shows up here."
          action={
            <Link to="/anomalies" className="btn">
              Go to anomalies
            </Link>
          }
        />
      )}

      {data && total > 0 && (
        <>
          <dl className="facts">
            {STAGES.map((s) => (
              <div className="fact" key={s.key}>
                <dt>{s.label}</dt>
                <dd className="fact__value">{amount(data[s.key])}</dd>
                <dd className="fact__note" title={s.note}>
                  {count(data[s.key])}
                </dd>
              </div>
            ))}
          </dl>
          {showTeams && data.by_team.length > 0 && (
            <div className="table-wrap">
              <table className="table">
                <thead>
                  <tr>
                    <th>Team</th>
                    {STAGES.map((s) => (
                      <th key={s.key} className="r">
                        {s.label}
                      </th>
                    ))}
                  </tr>
                </thead>
                <tbody>
                  {data.by_team.map((t) => (
                    <tr key={t.team}>
                      <td>{teamName(t.team)}</td>
                      {STAGES.map((s) => (
                        <td key={s.key} className="r">
                          {t[s.key].count ? amount(t[s.key]) : '–'}
                        </td>
                      ))}
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </>
      )}
    </section>
  )
}
