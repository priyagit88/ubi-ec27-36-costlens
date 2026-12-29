import { moneyCents } from '../../format'

// What each agent tool found, in plain words and tables instead of JSON (decisions.md D-063).
// Used by AgentTrace, which keeps the raw call and output one click away for auditing.

export const TOOL_QUESTIONS = {
  get_anomaly: 'What happened, and which resource caused it?',
  get_resource_usage: 'How busy is that resource?',
  search_policy: 'What do our company policies say?',
  estimate_savings: 'How much money is involved?',
}

const ACTION_WORDS = { stop: 'Stop', resize: 'Resize', investigate: 'Investigate' }

// Azure ids end in "/name", AWS ids in ":name" or "/name"; the full id stays in the tooltip.
export const shortName = (id) => String(id ?? '').split(/[/:]/).filter(Boolean).pop() ?? ''

const change = (value) => `${value < 0 ? '−' : '+'}${moneyCents(Math.abs(value))}`

function Drivers({ output }) {
  const drivers = output.cost_drivers
  const [top] = drivers // the server sorts them, largest increase first
  // Every name starts with the same "team-environment-": left out in the table, so it fits a narrow panel.
  const prefix = `${output.team}-${output.environment}-`
  const label = (id) => (shortName(id).startsWith(prefix) ? shortName(id).slice(prefix.length) : shortName(id))
  return (
    <>
      <p>
        The day cost <strong>{moneyCents(output.actual_cost_usd)}</strong>, and{' '}
        <strong>{moneyCents(output.expected_cost_usd)}</strong> was expected.
        {top?.increase > 0 && (
          <>
            {' '}
            The biggest increase came from <strong>{shortName(top.resource_id)}</strong>.
          </>
        )}
      </p>
      {drivers.length > 0 && (
        <div className="table-wrap">
          <table className="table table--narrow">
            <thead>
              <tr>
                <th>Resource</th>
                <th className="r">Normal</th>
                <th className="r">That day</th>
                <th className="r">Change</th>
              </tr>
            </thead>
            <tbody>
              {drivers.map((d, i) => (
                <tr key={d.resource_id} className={i === 0 && d.increase > 0 ? 'row--selected' : undefined}>
                  <td className="trace__name" title={d.resource_id}>
                    {label(d.resource_id)}
                  </td>
                  <td className="r">{moneyCents(d.normal_daily_cost)}</td>
                  <td className="r">{moneyCents(d.spike_day_cost)}</td>
                  <td className="r strong">{change(d.increase)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </>
  )
}

function Usage({ output }) {
  if (!output.available) return <p>No usage data is recorded for {shortName(output.resource_id)}.</p>
  const rows = [
    ['Average CPU', `${output.cpu_avg_pct}%`, 'How busy the processor was on average'],
    ['Peak CPU', `${output.cpu_p95_max_pct}%`, 'How busy it was at its busiest'],
    ['Average memory', `${output.memory_avg_pct}%`, 'How much memory was in use'],
    ['Size', output.size ?? 'Unknown', 'The type of machine'],
  ]
  return (
    <>
      <p>
        <strong title={output.resource_id}>{shortName(output.resource_id)}</strong>, over the {output.days} days up to
        the spike:
      </p>
      <div className="table-wrap">
        <table className="table table--narrow">
          <thead>
            <tr>
              <th>Measure</th>
              <th className="r">Value</th>
              <th>Meaning</th>
            </tr>
          </thead>
          <tbody>
            {rows.map(([name, value, meaning]) => (
              <tr key={name}>
                <td>{name}</td>
                <td className="r strong">{value}</td>
                <td className="muted">{meaning}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </>
  )
}

function Policies({ output }) {
  if (output.length === 0) return <p>No matching policy was found.</p>
  return output.map((p) => (
    <div key={`${p.doc_id}-${p.section}`} className="trace__policy">
      <p className="strong">
        {p.title}, {p.section}
      </p>
      <p>{p.text}</p>
    </div>
  ))
}

function Savings({ output }) {
  return (
    <>
      <p>
        {ACTION_WORDS[output.action] ?? output.action}: <strong>{moneyCents(output.estimated_savings)}</strong>{' '}
        {output.savings_period === 'month' ? 'a month' : 'one time'}
        {!output.justified && <span className="trace__bad">, not supported by the usage data</span>}
      </p>
      <p className="muted">Reason: {output.reason}.</p>
    </>
  )
}

// Returns null for anything it doesn't recognise (older runs, shortened outputs): the caller then shows the
// raw data instead of hiding it.
export function toolResult(tool, output) {
  if (!output || output.truncated) return null
  if (tool === 'get_anomaly' && Array.isArray(output.cost_drivers)) return <Drivers output={output} />
  if (tool === 'get_resource_usage' && 'available' in output) return <Usage output={output} />
  if (tool === 'search_policy' && Array.isArray(output) && output.every((p) => p.text)) {
    return <Policies output={output} />
  }
  if (tool === 'estimate_savings' && 'estimated_savings' in output) return <Savings output={output} />
  return null
}

// Why this action: the fixed rules of ai/recommend.py next to the measured CPU. The chosen row is the action the
// server stored; nothing is decided here.
const RULES = [
  { action: 'stop', when: 'Below 5%', then: 'Idle: stop it' },
  { action: 'resize', when: '5% to 25%', then: 'Too big: use a smaller size' },
  { action: 'investigate', when: 'Anything else, or no smaller size or usage data', then: 'Investigate the spike' },
]

export function ActionRules({ action, cpu }) {
  return (
    <section className="trace__rules" aria-label="How the action was chosen">
      <p className="strong">How the action was chosen</p>
      <p className="muted">
        By fixed rules, not by the AI.{' '}
        {cpu === undefined ? 'No CPU data was available.' : `This resource's average CPU: ${cpu}%.`}
      </p>
      <div className="table-wrap">
        <table className="table table--narrow">
          <thead>
            <tr>
              <th>Average CPU</th>
              <th>Rule</th>
              <th>Chosen</th>
            </tr>
          </thead>
          <tbody>
            {RULES.map((r) => (
              <tr key={r.action} className={r.action === action ? 'row--selected' : undefined}>
                <td>{r.when}</td>
                <td>{r.then}</td>
                <td className={r.action === action ? 'strong' : 'muted'}>{r.action === action ? 'Yes' : 'No'}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </section>
  )
}
