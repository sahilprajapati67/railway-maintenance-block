import { apiFetch } from '../lib/apiClient.js'
import { getStoredToken } from '../lib/authStore.js'

const BASE_URL = import.meta.env.VITE_API_BASE_URL ?? ''
const API_ROOT = '/api/v1'

export const reportsService = {
  getSummary: () => apiFetch(`${API_ROOT}/reports/summary`),
  getRuns: () => apiFetch(`${API_ROOT}/scheduling/runs?page=1&page_size=100`),
  getRunMetrics: (runId) => apiFetch(`${API_ROOT}/scheduling/runs/${runId}/metrics`),
}

/**
 * Authenticated schedule CSV download.
 *
 * Uses a raw fetch (not apiFetch) so the response can be read as a blob for a
 * file download. Sends the bearer token and surfaces the server error body when
 * the export is refused.
 *
 * @param {string} runId - schedule run UUID
 * @returns {Promise<{ blob: Blob, filename: string }>}
 */
export async function downloadScheduleCsv(runId) {
  const token = getStoredToken()
  const response = await fetch(`${BASE_URL}${API_ROOT}/reports/schedule/${runId}.csv`, {
    headers: token ? { Authorization: `Bearer ${token}` } : {},
  })

  if (!response.ok) {
    let errorBody = {}
    try {
      errorBody = await response.json()
    } catch {
      // CSV error body is not JSON — fall back to status text below.
    }
    const err = errorBody?.error
      ?? (Array.isArray(errorBody?.detail) ? {} : errorBody?.detail)
      ?? {}
    const message = err.message
      ?? (Array.isArray(errorBody?.detail) && errorBody.detail.length
        ? 'Request validation failed'
        : undefined)
      ?? `HTTP ${response.status}`
    const error = new Error(message)
    error.status = response.status
    error.code = err.code ?? 'UNKNOWN_ERROR'
    error.details = err.details ?? (Array.isArray(errorBody?.detail) ? errorBody.detail : [])
    throw error
  }

  const disposition = response.headers.get('Content-Disposition') ?? ''
  const match = disposition.match(/filename="?([^"]+)"?/i)
  const filename = match?.[1] ?? `schedule-${runId}.csv`
  const blob = await response.blob()
  return { blob, filename }
}