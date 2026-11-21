/**
 * Central API client.
 *
 * Reads the backend base URL from VITE_API_BASE_URL env var.
 * Falls back to '' (empty string) so the Vite dev-server proxy at /api
 * handles the request transparently.
 *
 * Usage:
 *   import { apiFetch } from '../lib/apiClient'
 *   const data = await apiFetch('/api/v1/health')
 */

const BASE_URL = import.meta.env.VITE_API_BASE_URL ?? ''
import { clearAuth, getStoredToken } from './authStore.js'

/**
 * Wrapper around fetch that:
 * - Prepends BASE_URL.
 * - Sets Content-Type: application/json by default.
 * - Throws ApiError on non-2xx responses.
 * - Returns parsed JSON on success.
 *
 * @param {string} path   - Absolute path, e.g. '/api/v1/health'
 * @param {RequestInit} options - Standard fetch options
 * @returns {Promise<any>}
 */
export async function apiFetch(path, options = {}) {
  const url = `${BASE_URL}${path}`
  const token = getStoredToken()

  const response = await fetch(url, {
    ...options,
    headers: {
      'Content-Type': 'application/json',
      ...(token ? { Authorization: `Bearer ${token}` } : {}),
      ...options.headers,
    },
  })

  if (!response.ok) {
    if (response.status === 401) {
      clearAuth()
      window.dispatchEvent(new CustomEvent('railsync:unauthorized'))
    }
    let errorBody = {}
    try {
      errorBody = await response.json()
    } catch {
      // Response body is not JSON — use defaults below.
    }
    const validationDetails = Array.isArray(errorBody?.detail)
      ? errorBody.detail
      : []
    const err = errorBody?.error
      ?? (Array.isArray(errorBody?.detail) ? {} : errorBody?.detail)
      ?? {}
    throw new ApiError(
      response.status,
      err.code ?? 'UNKNOWN_ERROR',
      err.message ?? (validationDetails.length ? 'Request validation failed' : `HTTP ${response.status}`),
      err.details ?? validationDetails,
    )
  }

  // 204 No Content
  if (response.status === 204) return null

  return response.json()
}

/**
 * Structured error thrown by apiFetch on non-2xx responses.
 */
export class ApiError extends Error {
  /**
   * @param {number} status    - HTTP status code
   * @param {string} code      - Application error code from API spec §1
   * @param {string} message   - Human-readable message
   * @param {any[]}  details   - Validation details array
   */
  constructor(status, code, message, details = []) {
    super(message)
    this.name = 'ApiError'
    this.status = status
    this.code = code
    this.details = details
  }
}
