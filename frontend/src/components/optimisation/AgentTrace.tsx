import type { AgentStep, RecommendationEvidence, ToolCall } from '../../api'

const STOP_WORDS: Record<string, string> = {
  model_done: 'the model said it had enough evidence',
  step_limit: 'the tool-call limit was reached',
  turn_limit: 'the model-turn limit was reached',
  timeout: 'the time limit was reached',
}

const STATUS_WORDS: Record<ToolCall['status'], string> = {
  ok: 'ok',
  repeat: 'repeat, answered from the trace',
  refused: 'refused',
  error: 'error',
}

// Recommendations drafted before the step trace existed stored tool calls without input, step or status.
function args(input?: Record<string, unknown> | null): string {
  return Object.entries(input ?? {}).map(([k, v]) => `${k}: ${typeof v === 'string' ? v : JSON.stringify(v)}`).join(', ')
}

const seconds = (ms?: number) => (ms === undefined ? '' : ms < 1000 ? `${ms} ms` : `${(ms / 1000).toFixed(1)} s`)

function Step({ step, call }: { step: AgentStep; call?: ToolCall }) {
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
    return (
      <li className={`trace__step trace__step--${status}`}>
        <span className="trace__kind">{step.called_by === 'model' ? 'Tool, by the model' : 'Tool, by the agent'}</span>
        <span>
          <code className="mono">{step.tool}({args(step.input)})</code>{' '}
          <span className={status === 'ok' || status === 'repeat' ? 'muted' : 'trace__bad'}>
            {STATUS_WORDS[status] ?? status}
          </span>
          {step.error && <span className="trace__bad"> · {step.error}</span>}
          {call && call.output !== null && call.output !== undefined && (
            <details className="trace__output">
              <summary>Output</summary>
              <pre className="mono">{JSON.stringify(call.output, null, 2)}</pre>
            </details>
          )}
        </span>
        <span className="muted small">{seconds(step.ms)}</span>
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
// tool call with its input, status and output, and why the run stopped. Read from the stored evidence.
export function AgentTrace({ evidence, open = false }: { evidence?: RecommendationEvidence; open?: boolean }) {
  const steps = evidence?.steps ?? []
  const calls = evidence?.tool_calls ?? []
  if (steps.length === 0 && calls.length === 0) {
    return <p className="muted small">No step trace was stored for this recommendation.</p>
  }
  const byStep = new Map(calls.map((c) => [c.step, c]))
  const byModel = calls.filter((c) => c.called_by === 'model').length
  const failed = calls.filter((c) => c.status === 'refused' || c.status === 'error').length
  const limits = evidence?.limits
  // Older runs stored only tool calls: show those as steps.
  const shown: AgentStep[] = steps.length > 0 ? steps : calls.map((c) => ({ kind: 'tool' as const, ...c }))

  return (
    <details className="trace" open={open}>
      <summary>
        <span className="strong">Agent step trace</span>{' '}
        <span className="muted">
          {evidence?.model_turns ?? 0} model turns · {calls.length} tool calls ({byModel} chosen by the model)
          {failed > 0 && ` · ${failed} failed`}
        </span>
      </summary>
      <ol className="trace__list">
        {shown.map((step, i) => (
          <Step key={`${step.kind}-${step.step ?? i}-${i}`} step={step}
            call={step.kind === 'tool' ? (steps.length > 0 ? byStep.get(step.step) : calls[i]) : undefined} />
        ))}
      </ol>
      {limits && (
        <p className="muted small">
          Limits: {limits.max_model_turns} model turns, {limits.max_tool_calls} tool calls, {limits.timeout_seconds} s.
          The action and the amount come from fixed rules; the agent can only draft, a team lead approves.
        </p>
      )}
      {(evidence?.policies?.length ?? 0) > 0 && (
        <p className="small">
          <span className="strong">Policies cited:</span>{' '}
          {evidence!.policies!.map((p) => `${p.title}, ${p.section}`).join('; ')}
        </p>
      )}
    </details>
  )
}
