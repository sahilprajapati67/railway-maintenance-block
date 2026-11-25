import { apiFetch } from '../lib/apiClient.js'

const API_ROOT = '/api/v1'

function queryString(params = {}) {
  const search = new URLSearchParams()
  Object.entries(params).forEach(([key, value]) => {
    if (value !== '' && value !== null && value !== undefined) {
      search.set(key, String(value))
    }
  })
  const value = search.toString()
  return value ? `?${value}` : ''
}

export const approvalService = {
  getQueue: (filters = {}) => apiFetch(
    `${API_ROOT}/approvals${queryString({
      status: filters.status ?? 'SUBMITTED',
      page: filters.page ?? 1,
      page_size: filters.pageSize ?? 20,
    })}`,
  ),
  getApproval: (approvalId) => apiFetch(`${API_ROOT}/approvals/${approvalId}`),
  getRunApprovals: (runId) => apiFetch(`${API_ROOT}/scheduling/runs/${runId}/approvals`),
  submitRun: (runId) => apiFetch(`${API_ROOT}/scheduling/runs/${runId}/submit`, {
    method: 'POST',
  }),
  decideApproval: ({ scheduleRunId, decision, comment }) => apiFetch(`${API_ROOT}/approvals`, {
    method: 'POST',
    body: JSON.stringify({
      schedule_run_id: scheduleRunId,
      decision,
      comment: comment?.trim() || undefined,
    }),
  }),
  getRunAuditLogs: (runId) => apiFetch(
    `${API_ROOT}/audit-logs${queryString({
      entity_type: 'ScheduleRun',
      entity_id: runId,
      page: 1,
      page_size: 50,
    })}`,
  ),
}
