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

export const prioritisationService = {
  getResults: (filters) => apiFetch(
    `${API_ROOT}/ai/prioritisation/results${queryString(filters)}`,
  ),
  getTaskResult: (taskId) => apiFetch(
    `${API_ROOT}/ai/prioritisation/tasks/${taskId}`,
  ),
  getModels: () => apiFetch(`${API_ROOT}/ai/models`),
  getDepartments: () => apiFetch(`${API_ROOT}/departments?page=1&page_size=100`),
  run: () => apiFetch(`${API_ROOT}/ai/prioritisation/run`, {
    method: 'POST',
    body: JSON.stringify({}),
  }),
}
