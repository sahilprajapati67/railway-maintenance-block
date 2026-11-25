import { act, render, screen } from '@testing-library/react'
import { renderHook } from '@testing-library/react'
import { describe, expect, it, vi, beforeEach } from 'vitest'

import { Inspector } from '../features/map/LiveOperationsPage.jsx'
import useSimulation from '../features/map/useSimulation.js'
import {
  bearingFromSegment,
  cumulativeSegmentLengths,
  positionAtDistance,
} from '../lib/geometry.js'

vi.mock('../lib/apiClient.js', () => ({
  apiFetch: vi.fn(),
}))

vi.mock('../lib/authStore.js', () => ({
  getStoredToken: vi.fn(() => 'test-token'),
  getStoredUser: vi.fn(() => null),
}))

import { apiFetch } from '../lib/apiClient.js'

class MockWebSocket {
  static instances = []
  constructor(url) {
    this.url = url
    MockWebSocket.instances.push(this)
  }
  close() {
    if (this.onclose) this.onclose()
  }
  send() {}
}

describe('Live Operations geometry', () => {
  it('interpolates every point on the polyline and derives bearing', () => {
    const coordinates = [
      [77.4000, 23.2500],
      [77.6200, 23.1800],
      [77.8500, 23.0800],
      [78.1000, 22.9500],
    ]
    const cumulative = cumulativeSegmentLengths(coordinates)
    for (let progress = 0; progress <= cumulative.at(-1); progress += 500) {
      const point = positionAtDistance(coordinates, progress)
      expect(point.longitude).toBeGreaterThanOrEqual(77.399)
      expect(point.longitude).toBeLessThanOrEqual(78.101)
      expect(point.latitude).toBeGreaterThanOrEqual(22.949)
      expect(point.latitude).toBeLessThanOrEqual(23.251)
    }
    expect(bearingFromSegment([77, 23], [78, 23])).toBeGreaterThanOrEqual(89)
  })
})

describe('Train inspector', () => {
  it('opens selected-train fields and always shows SIMULATED provenance', () => {
    render(
      <Inspector
        selected={{
          train_run_id: '12345678-1234',
          speed_kmph: 72,
          next_station_id: null,
          simulated_delay_minutes: 4,
          progress_m: 12500,
          simulation_time: '2026-11-21T08:00:00Z',
        }}
        run={{
          train: {
            train_number: 'DEMO-12001',
            train_name: 'Demo Express',
            train_type: 'EXPRESS',
          },
        }}
        route={{ stops: [{ station_id: 'origin' }, { station_id: 'destination' }] }}
        onClose={() => {}}
      />,
    )
    expect(screen.getByRole('heading', { name: 'DEMO-12001' })).toBeInTheDocument()
    expect(screen.getAllByText('SIMULATED').length).toBeGreaterThan(0)
  })
})

describe('Simulation controls and WebSocket state', () => {
  beforeEach(() => {
    vi.clearAllMocks()
    MockWebSocket.instances = []
    globalThis.WebSocket = MockWebSocket
    apiFetch.mockImplementation(async (path, options = {}) => {
      if (path === '/api/v1/simulation/state') {
        return { scenario_id: 'scenario-1', status: 'PAUSED', simulation_time: '2026-11-21T08:00:00Z', speed_multiplier: 1, data_status: 'SIMULATED' }
      }
      if (options.method) {
        return { status: 'RUNNING', simulation_time: '2026-11-21T08:00:00Z', speed_multiplier: 1, data_status: 'SIMULATED' }
      }
      return {}
    })
  })

  it('calls the right endpoints for control actions', async () => {
    const { result } = renderHook(() => useSimulation())
    await act(async () => {
      await result.current.start()
      await result.current.pause()
      await result.current.reset()
      await result.current.setSpeed(2)
      await result.current.seek('2026-11-21T09:00:00Z')
    })

    expect(apiFetch).toHaveBeenCalledWith('/api/v1/simulation/start', { method: 'POST' })
    expect(apiFetch).toHaveBeenCalledWith('/api/v1/simulation/pause', { method: 'POST' })
    expect(apiFetch).toHaveBeenCalledWith('/api/v1/simulation/reset', { method: 'POST' })
    expect(apiFetch).toHaveBeenCalledWith('/api/v1/simulation/speed', expect.objectContaining({ method: 'PATCH' }))
    expect(apiFetch).toHaveBeenCalledWith('/api/v1/simulation/seek', expect.objectContaining({ method: 'POST' }))
  })

  it('shows stale state on WebSocket close', async () => {
    const { result } = renderHook(() => useSimulation())
    const socket = MockWebSocket.instances[0]
    await act(async () => {
      socket.onopen?.()
      socket.onclose?.()
    })
    expect(result.current.connected).toBe(false)
    expect(result.current.stale).toBe(true)
  })
})
