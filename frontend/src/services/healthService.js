import { apiFetch } from '../lib/apiClient.js'

/**
 * Health and readiness service.
 * Used by useHealth hook and the backend connection indicator in TopBar.
 */
export const healthService = {
  /** GET /api/v1/health — liveness check, no DB required. */
  getHealth: () => apiFetch('/api/v1/health'),

  /** GET /api/v1/ready — readiness check, verifies DB connectivity. */
  getReady: () => apiFetch('/api/v1/ready'),
}
