import type { Recommendation } from '../../api'

// Words for a recommendation's status and action, shared by the anomaly panel, workspace and approvals.
export const STATUS_WORD = {
  pending: 'Waiting for the team lead',
  approved: 'Approved, not yet carried out',
  rejected: 'Rejected',
  executed: 'Carried out (simulated)',
}

export function actionText(r: Recommendation): string {
  if (r.action === 'stop') return 'Stop the idle resource'
  if (r.action === 'resize') return `Resize from ${r.current_size} to ${r.target_size}`
  return 'Investigate the spike'
}
