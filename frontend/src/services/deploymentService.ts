import { apiFetch } from './api'

export async function submitApprovalDecision(
  deploymentId: string,
  decision: 'approve' | 'reject',
): Promise<void> {
  await apiFetch(`/api/v1/deployments/${deploymentId}/approve`, {
    method: 'POST',
    body: JSON.stringify({ decision }),
  })
}

export async function getDeploymentHistory() {
  return apiFetch<{ deployments: unknown[]; total: number }>('/api/v1/deployments/history')
}
