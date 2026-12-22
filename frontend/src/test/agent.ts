// A stored agent run (evidence of a recommendation), as the backend writes it (ai/agent.py).
import type { Recommendation, RecommendationEvidence } from '../api'

export const EVIDENCE: RecommendationEvidence = {
  model_turns: 2,
  stopped_by: 'model_done',
  limits: { max_model_turns: 5, max_tool_calls: 8, timeout_seconds: 150 },
  policies: [{ doc_id: 'idle-resources', title: 'Idle Resource Policy', section: 'Stopping' }],
  tool_calls: [
    { step: 2, tool: 'get_anomaly', called_by: 'model', input: { id: 'anom-1' }, output: { team: 'payments' }, status: 'ok', error: null, ms: 12 },
    { step: 3, tool: 'get_resource_usage', called_by: 'model', input: { resource: 'vm-9' }, output: null, status: 'refused', error: "not one of this anomaly's cost drivers", ms: 1 },
    { step: 6, tool: 'search_policy', called_by: 'agent', input: { query: 'idle' }, output: [{ doc_id: 'idle-resources' }], status: 'ok', error: null, ms: 40 },
  ],
  steps: [
    { kind: 'model', step: 1, turn: 1, asked_for: ['get_anomaly', 'get_resource_usage'], text: '', ms: 3100 },
    { kind: 'tool', step: 2, tool: 'get_anomaly', called_by: 'model', input: { id: 'anom-1' }, status: 'ok', error: null, ms: 12 },
    { kind: 'tool', step: 3, tool: 'get_resource_usage', called_by: 'model', input: { resource: 'vm-9' }, status: 'refused', error: "not one of this anomaly's cost drivers", ms: 1 },
    { kind: 'model', step: 4, turn: 2, asked_for: [], text: 'Enough evidence.', ms: 900 },
    { kind: 'stop', step: 5, reason: 'model_done' },
    { kind: 'tool', step: 6, tool: 'search_policy', called_by: 'agent', input: { query: 'idle' }, status: 'ok', error: null, ms: 40 },
    { kind: 'explain', step: 7, ms: 2000 },
  ],
}

export const PENDING_REC: Recommendation = {
  id: 7, anomaly_id: 'anom-1', team: 'payments', resource_id: 'vm-1', action: 'stop', current_size: 'm5.large',
  target_size: null, estimated_savings: 300, savings_period: 'month', savings_basis: 'Idle (average CPU 2.0%).',
  explanation: 'The VM was idle.', status: 'pending', created_by: 'Fin Ops', decided_by: null, decision_note: null,
  executed_by: null, can_decide: true, can_execute: false, evidence: EVIDENCE,
}
