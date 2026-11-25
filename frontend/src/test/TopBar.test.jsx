import { render, screen } from '@testing-library/react'
import { MemoryRouter } from 'react-router-dom'
import { describe, expect, it, vi } from 'vitest'
import TopBar from '../components/layout/TopBar.jsx'

vi.mock('../hooks/useHealth.js', () => ({
  useHealth: () => ({ data: { version: '0.1.0' }, isError: false }),
}))
vi.mock('../features/alerts/AlertsPanel.jsx', () => ({ default: () => null }))
vi.mock('../lib/authStore.js', () => ({
  clearAuth: vi.fn(),
  getStoredUser: () => ({ role: 'PLANNER', full_name: 'Demo Planner' }),
}))

describe('TopBar', () => {
  it('renders simulated time in Kolkata with its timezone name', () => {
    render(
      <MemoryRouter>
        <TopBar
          simulation={{
            simulationState: {
              status: 'PAUSED',
              simulation_time: '2026-11-22T00:00:00Z',
            },
            stale: false,
            connected: true,
            alertCount: 0,
            alertEvents: [],
            setAlertCount: vi.fn(),
          }}
        />
      </MemoryRouter>,
    )

    expect(screen.getByText(/22 Nov 2026.*05:30.*IST/)).toBeInTheDocument()
  })
})
