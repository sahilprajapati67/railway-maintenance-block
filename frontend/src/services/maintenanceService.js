import { apiFetch } from '../lib/apiClient.js'

const API_ROOT = '/api/v1'

function queryString(params) {
  const search = new URLSearchParams()
  Object.entries(params).forEach(([key, value]) => {
    if (value !== '' && value !== null && value !== undefined) {
      search.set(key, String(value))
    }
  })
  const value = search.toString()
  return value ? `?${value}` : ''
}

async function getPage(path, params = {}) {
  return apiFetch(`${API_ROOT}${path}${queryString(params)}`)
}

export const maintenanceService = {
  getTasks: (filters) => getPage('/maintenance/tasks', filters),
  getTask: (taskId) => apiFetch(`${API_ROOT}/maintenance/tasks/${taskId}`),
  getTaskHistory: (taskId) => getPage(`/maintenance/tasks/${taskId}/history`, { page: 1, page_size: 100 }),
  getDepartments: () => getPage('/departments', { page: 1, page_size: 100 }),
  getSections: () => getPage('/sections', { page: 1, page_size: 100 }),
  getAssets: (sectionId) => getPage('/maintenance/assets', {
    section_id: sectionId,
    page: 1,
    page_size: 100,
  }),
  getCurrentUser: () => apiFetch(`${API_ROOT}/auth/me`),
  createTask: (payload) => apiFetch(`${API_ROOT}/maintenance/tasks`, {
    method: 'POST',
    body: JSON.stringify(payload),
  }),
  updateTask: ({ taskId, payload }) => apiFetch(`${API_ROOT}/maintenance/tasks/${taskId}`, {
    method: 'PATCH',
    body: JSON.stringify(payload),
  }),
  changeTaskStatus: ({ taskId, status }) => apiFetch(`${API_ROOT}/maintenance/tasks/${taskId}/status`, {
    method: 'POST',
    body: JSON.stringify({ status }),
  }),
  importSmms: () => apiFetch(`${API_ROOT}/maintenance/import/smms`, { method: 'POST' }),
}
