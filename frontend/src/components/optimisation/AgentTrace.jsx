import { ActionRules, TOOL_QUESTIONS, toolResult } from './ToolResult'

const STOP_WORDS = {
  model_done: 'the model said it had enough evidence',
  step_limit: 'the tool-call limit was reached',
  turn_limit: 'the model-turn limit was reached',
  timeout: 'the time limit was reached',
}

const STATUS_WORDS = {
  ok: 'ok',
  repeat: 'repeat, answered from the trace',
  refused: 'refused',
  error: 'error',
}

// Recommendations drafted before the step trace existed stored tool calls without input, step or status.
function args(input) {
  return Object.entries(input ?? {})
    .map(([k, v]) => `${k}: ${typeof v === 'string' ? v : JSON.stringify(v)}`)
    .join(', ')
}

const seconds = (ms) => (ms === undefined ? '' : ms < 1000 ? `${ms} ms` : `${(ms / 1000).toFixed(1)} s`)

function Step({ step, call }) {
  if (step.kind === 'model') {
    return (
      <li className="trace__step">
        <span className="trace__kind">Model, turn {step.turn}</span>
        <span>
          {step.asked_for.length > 0 ? `asked for ${step.asked_for.join(', ')}` : 'finished gathering evidence'}
          {step.text && <span className="muted"> · “{step.text}”</span>}
        </span>
        <span className="muted small">{seconds(step.ms)}</span>
      </li>
    )
  }
  if (step.kind === 'tool') {
    const status = step.status ?? 'ok'
    const hasOutput = call?.output !== null && call?.output !== undefined
    const result = hasOutput ? toolResult(step.tool, call.output) : null
    const question = TOOL_QUESTIONS[step.tool]
    const signature = (
      <code className="mono">
        {step.tool}({args(step.input)})
      </code>
    )
    return (
      <li className={`trace__step trace__step--${status}`}>
        <span className="trace__kind">{step.called_by === 'model' ? 'Tool, by the model' : 'Tool, by the agent'}</span>
        <span>
          {question ? <span className="strong">{question}</span> : signature}{' '}
          <span className={status === 'ok' || status === 'repeat' ? 'muted' : 'trace__bad'}>
            {STATUS_WORDS[status] ?? status}
          </span>
          {step.error && <span className="trace__bad"> · {step.error}</span>}
        </span>
        <span className="muted small">{seconds(step.ms)}</span>
        {(result || question || hasOutput) && (
          <div className="trace__result">
            {result}
            <details className="trace__output">
              <summary>Technical details</summary>
              {question && signature}
              {hasOutput && <pre className="mono">{JSON.stringify(call.output, null, 2)}</pre>}
            </details>
          </div>
        )}
      </li>
    )
  }
  if (step.kind === 'stop') {
    return (
      <li className="trace__step">
        <span className="trace__kind">Stopped</span>
        <span>{STOP_WORDS[step.reason] ?? step.reason}</span>
        <span />
      </li>
    )
  }
  return (
    <li className="trace__step">
      <span className="trace__kind">Explanation</span>
      <span>{step.skipped ?? 'written by the model from the evidence above'}</span>
      <span className="muted small">{seconds(step.ms)}</span>
    </li>
  )
}

// The agent's step trace for one recommendation (assignment 6.1 / AC-13): what the model asked for, every
// tool call with what it found, its input and status, and why the run stopped. Read from the stored evidence.
// `action` and `resourceId` come from the recommendation, for the table that shows why that action was chosen.
export function AgentTrace({ evidence, action, resourceId, open = false }) {
  const steps = evidence?.steps ?? []
  const calls = evidence?.tool_calls ?? []
  if (steps.length === 0 && calls.length === 0) {
    return <p className="muted">No step trace was stored for this recommendation.</p>
  }
  const byStep = new Map(calls.map((c) => [c.step, c]))
  const byModel = calls.filter((c) => c.called_by === 'model').length
  const failed = calls.filter((c) => c.status === 'refused' || c.status === 'error').length
  const limits = evidence?.limits
  const usage = calls.find(
    (c) => c.tool === 'get_resource_usage' && c.output?.available && c.output.resource_id === resourceId,
  )
  // Older runs stored only tool calls: show those as steps.
  const shown = steps.length > 0 ? steps : calls.map((c) => ({ kind: 'tool', ...c }))

  return (
    <details className="trace" open={open}>
      <summary>
        <span className="strong">Agent step trace</span>
        <span className="chip">{evidence?.model_turns ?? 0} model turns</span>
        <span className="chip" title="Tool calls chosen by the model">
          {calls.length} tool calls, {byModel} by the model
        </span>
        {failed > 0 && <span className="chip trace__bad">{failed} failed</span>}
      </summary>
      <ol className="trace__list">
        {shown.map((step, i) => (
          <Step
            key={`${step.kind}-${step.step ?? i}-${i}`}
            step={step}
            call={step.kind === 'tool' ? (steps.length > 0 ? byStep.get(step.step) : calls[i]) : undefined}
          />
        ))}
      </ol>
      {action && <ActionRules action={action} cpu={usage?.output.cpu_avg_pct} />}
      {(evidence?.policies?.length ?? 0) > 0 && (
        <div className="panel__title">
          <span className="strong">Policies cited</span>
          {evidence.policies.map((p) => (
            <span key={`${p.title}-${p.section}`} className="chip chip--accent">
              {p.title}, {p.section}
            </span>
          ))}
        </div>
      )}
      {limits && (
        <p className="muted" title="The action and the amount come from fixed rules; a team lead approves.">
          Limits: {limits.max_model_turns} model turns, {limits.max_tool_calls} tool calls, {limits.timeout_seconds} s
        </p>
      )}
    </details>
  )
}
