import { render, screen } from '@testing-library/react'
import { MemoryRouter } from 'react-router-dom'
import { describe, expect, it, vi } from 'vitest'
import ShellContext from '../components/layout/ShellContext.js'
import Sidebar from '../components/layout/Sidebar.jsx'

vi.mock('../lib/authStore.js', () => ({
  getStoredUser: () => ({ role: 'PLANNER' }),
}))

describe('Sidebar simulation status', () => {
  it('shows the scenario name instead of its identifier', () => {
    render(
      <ShellContext.Provider value={{
        simulation: {
          simulationState: {
            scenario_id: 'scenario-uuid-123',
            simulation_time: '2026-11-21T08:00:00Z',
          },
          scenarioName: 'November demo day',
        },
      }}>
        <MemoryRouter>
          <Sidebar />
        </MemoryRouter>
      </ShellContext.Provider>,
    )

    expect(screen.getByText('November demo day')).toBeInTheDocument()
    expect(screen.queryByText('scenario-uuid-123')).not.toBeInTheDocument()
  })
})
