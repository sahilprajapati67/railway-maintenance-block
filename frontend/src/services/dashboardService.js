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

export const dashboardService = {
  getCorridors: () => apiFetch(`${API_ROOT}/corridors?page=1&page_size=100`),
  getSummary: (corridorId) => apiFetch(
    `${API_ROOT}/dashboard/summary${queryString({ corridor_id: corridorId })}`,
  ),
  getMap: (corridorId) => apiFetch(`${API_ROOT}/corridors/${corridorId}/map`),
  getAlerts: async (corridorId) => {
    const items = []
    let page = 1
    let total = Infinity
    while (items.length < total) {
      const response = await apiFetch(
        `${API_ROOT}/dashboard/alerts${queryString({
          corridor_id: corridorId,
          status: 'OPEN',
          page,
          page_size: 100,
        })}`,
      )
      items.push(...(response.items ?? []))
      total = response.total ?? items.length
      if (!response.items?.length) break
      page += 1
    }
    return { items, total }
  },
  getActivity: () => apiFetch(`${API_ROOT}/dashboard/activity?page=1&page_size=5`),
  getOpenTasks: () => apiFetch(
    `${API_ROOT}/maintenance/tasks?page=1&page_size=100&sort=severity`,
  ),
  getPriorityResults: () => apiFetch(
    `${API_ROOT}/ai/prioritisation/results?page=1&page_size=100`,
  ),
}
