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

export const schedulingService = {
  getCorridors: () => apiFetch(`${API_ROOT}/corridors?page=1&page_size=100`),
  getSections: (corridorId) => apiFetch(
    `${API_ROOT}/sections${queryString({ corridor_id: corridorId, page: 1, page_size: 100 })}`,
  ),
  getDepartments: () => apiFetch(`${API_ROOT}/departments?page=1&page_size=100`),
  getResources: () => apiFetch(`${API_ROOT}/resources?page=1&page_size=100`),
  getTrainRuns: (corridorId) => apiFetch(
    `${API_ROOT}/train-runs${queryString({ corridor_id: corridorId, page: 1, page_size: 100 })}`,
  ),
  getTasks: () => apiFetch(`${API_ROOT}/maintenance/tasks?page=1&page_size=100&sort=due_at`),
  getPriorityResults: () => apiFetch(`${API_ROOT}/ai/prioritisation/results?page=1&page_size=100`),
  getRuns: (corridorId) => apiFetch(
    `${API_ROOT}/scheduling/runs${queryString({ corridor_id: corridorId, page: 1, page_size: 100 })}`,
  ),
  getRun: (runId) => apiFetch(`${API_ROOT}/scheduling/runs/${runId}`),
  getTimeline: (runId) => apiFetch(`${API_ROOT}/scheduling/runs/${runId}/timeline`),
  getAssignments: (runId) => apiFetch(
    `${API_ROOT}/scheduling/runs/${runId}/assignments?page=1&page_size=100`,
  ),
  getUnassigned: (runId) => apiFetch(
    `${API_ROOT}/scheduling/runs/${runId}/unassigned?page=1&page_size=100`,
  ),
  getConflicts: (runId, filters = {}) => apiFetch(
    `${API_ROOT}/scheduling/runs/${runId}/conflicts${queryString({
      page: 1,
      page_size: 100,
      ...filters,
    })}`,
  ),
  createRun: (payload) => apiFetch(`${API_ROOT}/scheduling/runs`, {
    method: 'POST',
    body: JSON.stringify(payload),
  }),
  createBaseline: (payload) => apiFetch(`${API_ROOT}/scheduling/runs/baseline`, {
    method: 'POST',
    body: JSON.stringify(payload),
  }),
  createWhatIf: ({ runId, payload }) => apiFetch(
    `${API_ROOT}/scheduling/runs/${runId}/what-if`,
    {
      method: 'POST',
      body: JSON.stringify(payload),
    },
  ),
  compareRuns: ({ baselineRunId, otherRunId }) => apiFetch(
    `${API_ROOT}/scheduling/runs/${baselineRunId}/compare/${otherRunId}`,
  ),
  getMetrics: (runId) => apiFetch(`${API_ROOT}/scheduling/runs/${runId}/metrics`),
  updateConflictStatus: ({ conflictId, payload }) => apiFetch(
    `${API_ROOT}/scheduling/conflicts/${conflictId}`,
    {
      method: 'PATCH',
      body: JSON.stringify(payload),
    },
  ),
  validateRun: (runId) => apiFetch(`${API_ROOT}/scheduling/runs/${runId}/validate`, {
    method: 'POST',
  }),
  saveDraft: (runId) => apiFetch(`${API_ROOT}/scheduling/runs/${runId}/save-draft`, {
    method: 'POST',
  }),
  submitRun: (runId) => apiFetch(`${API_ROOT}/scheduling/runs/${runId}/submit`, {
    method: 'POST',
  }),
  getCorridorLiveStatus: (corridorId, at, runId) => apiFetch(
    `${API_ROOT}/corridors/${corridorId}/status${queryString({
      at: at instanceof Date ? at.toISOString() : at,
      run_id: runId,
    })}`,
  ),
}
