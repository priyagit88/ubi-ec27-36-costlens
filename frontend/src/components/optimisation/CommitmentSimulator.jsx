import { useEffect, useState } from 'react'
import { CartesianGrid, Line, LineChart, ReferenceDot, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts'
import { ApiError, fetchCommitmentSimulation } from '../../api'
import { money, moneyCompact, percent, providerName, shortDate } from '../../format'
import { AXIS_TICK, INK, SINGLE_SERIES, TOOLTIP_STYLE } from '../charts/chartTheme'
import { ChartCard, DataTable } from '../charts/ChartCard'
import { ErrorBox, Loading } from '../PageStates'

const TERMS = [
  { label: '1 year', discount: 28 },
  { label: '3 years', discount: 45 },
]

// FR-S01: "what if we committed to part of our compute spend?" The server replays recent daily compute
// cost with a commitment in place. Labelled as an estimate everywhere: real plans are hourly and priced
// per provider, region and term.
export function CommitmentSimulator({ providers }) {
  const [coverage, setCoverage] = useState(0.8)
  const [discount, setDiscount] = useState(28)
  const [provider, setProvider] = useState('')
  const [result, setResult] = useState(null)
  const [error, setError] = useState(null)
  const [loading, setLoading] = useState(true)

  useEffect(() => {
    let current = true
    // A short pause so dragging the slider sends one request, not dozens.
    const timer = setTimeout(() => {
      setLoading(true)
      fetchCommitmentSimulation({ coverage, discount_pct: discount, window_days: 30, provider: provider || undefined })
        .then((r) => {
          if (current) {
            setResult(r)
            setError(null)
          }
        })
        .catch((err) => current && setError(err instanceof ApiError ? err.message : "Can't reach the API"))
        .finally(() => current && setLoading(false))
    }, 250)
    return () => {
      current = false
      clearTimeout(timer)
    }
  }, [coverage, discount, provider])

  const table = result && (
    <DataTable
      headers={['Commitment (share of average day)', 'Monthly saving', 'Used']}
      rows={result.curve.map((p) => [percent(p.coverage), money(p.monthly_savings), percent(p.utilisation)])}
    />
  )

  return (
    <section className="panel" aria-label="Commitment discount simulation">
      <div className="panel__head">
        <div className="panel__title">
          <h2>Commitment discount simulation</h2>
          <p className="muted small">Estimate, not a quote. Compute spend of the last 30 days.</p>
        </div>
      </div>
      <div className="sim">
        <div className="stack">
          <label className="field">
            <span>
              Commit to <span className="strong">{percent(coverage)}</span> of the average day's compute spend
            </span>
            <input
              type="range"
              min={0}
              max={1.5}
              step={0.05}
              value={coverage}
              onChange={(e) => setCoverage(Number(e.target.value))}
              aria-valuetext={percent(coverage)}
            />
          </label>
          <div className="field">
            <span>Term (sets the discount)</span>
            <div className="segmented" role="group" aria-label="Term">
              {TERMS.map((t) => (
                <button
                  key={t.label}
                  type="button"
                  aria-pressed={discount === t.discount}
                  onClick={() => setDiscount(t.discount)}
                >
                  {t.label}, {t.discount}%
                </button>
              ))}
            </div>
          </div>
          <label className="field">
            Provider
            <select className="input" value={provider} onChange={(e) => setProvider(e.target.value)}>
              <option value="">All providers</option>
              {providers.map((p) => (
                <option key={p} value={p}>
                  {providerName(p)}
                </option>
              ))}
            </select>
          </label>
          {result && result.days > 0 && (
            <button type="button" className="btn" onClick={() => setCoverage(result.recommended_coverage)}>
              Use the best level ({percent(result.recommended_coverage)})
            </button>
          )}
        </div>

        <div className="stack">
          {error && <ErrorBox title="Couldn't run the simulation" message={error} />}
          {!result && loading && !error && <Loading label="Replaying compute spend…" />}
          {result && result.days === 0 && (
            <p className="muted">No compute spend for this selection, so there is nothing to commit to.</p>
          )}
          {result && result.days > 0 && (
            <div className={loading ? 'stale' : undefined}>
              <dl className="facts">
                <div className="fact">
                  <dt>Estimated saving</dt>
                  <dd className="fact__value">{money(result.monthly_savings)}</dd>
                  <dd className="fact__note">a month, {percent(result.savings_pct)} of compute</dd>
                </div>
                <div className="fact">
                  <dt>Commitment</dt>
                  <dd className="fact__value">{money(result.monthly_commitment)}</dd>
                  <dd className="fact__note">a month, paid used or not</dd>
                </div>
                <div className="fact">
                  <dt>Commitment used</dt>
                  <dd className="fact__value">{percent(result.utilisation)}</dd>
                  <dd className="fact__note">the rest is wasted</dd>
                </div>
              </dl>
              <ChartCard
                title="Monthly saving by commitment level"
                subtitle={`${shortDate(result.window_start)} to ${shortDate(result.window_end)}, ${result.discount_pct}% discount`}
                table={table}
              >
                <div className="chart--small">
                  <ResponsiveContainer width="100%" height="100%">
                    <LineChart data={result.curve} margin={{ top: 16, right: 16, bottom: 0, left: 0 }}>
                      <CartesianGrid stroke={INK.grid} vertical={false} />
                      <XAxis dataKey="coverage" tickFormatter={percent} tick={AXIS_TICK} stroke={INK.axis} />
                      <YAxis tickFormatter={moneyCompact} tick={AXIS_TICK} stroke={INK.axis} width={56} />
                      <Tooltip
                        formatter={(v) => [money(Number(v)), 'Monthly saving']}
                        labelFormatter={(c) => `Commit ${percent(Number(c))}`}
                        contentStyle={TOOLTIP_STYLE}
                        cursor={{ stroke: INK.axis }}
                      />
                      <Line
                        dataKey="monthly_savings"
                        stroke={SINGLE_SERIES}
                        strokeWidth={2}
                        dot={false}
                        isAnimationActive={false}
                        activeDot={{ r: 5, stroke: INK.surface, strokeWidth: 2 }}
                      />
                      <ReferenceDot
                        x={Math.round(coverage * 20) / 20}
                        y={result.monthly_savings}
                        r={6}
                        fill={INK.primary}
                        stroke={INK.surface}
                        strokeWidth={2}
                        label={{ value: 'Your choice', position: 'top', fill: INK.primary, fontSize: 11 }}
                      />
                    </LineChart>
                  </ResponsiveContainer>
                </div>
              </ChartCard>
              <p className="muted small">{result.note}</p>
            </div>
          )}
        </div>
      </div>
    </section>
  )
}
