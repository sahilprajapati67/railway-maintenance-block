import { apiFetch } from '../lib/apiClient.js'

const API_ROOT = '/api/v1'

export const settingsService = {
  getProfile: () => apiFetch(`${API_ROOT}/auth/me`),
  getSystem: () => apiFetch(`${API_ROOT}/settings/system`),
  getDepartments: () => apiFetch(`${API_ROOT}/departments?page=1&page_size=100`),
  getUsers: () => apiFetch(`${API_ROOT}/admin/users?page=1&page_size=100`),
  createUser: (payload) => apiFetch(`${API_ROOT}/admin/users`, {
    method: 'POST',
    body: JSON.stringify(payload),
  }),
  updateUserStatus: ({ userId, isActive }) => apiFetch(
    `${API_ROOT}/admin/users/${userId}/status`,
    {
      method: 'PATCH',
      body: JSON.stringify({ is_active: isActive }),
    },
  ),
}
