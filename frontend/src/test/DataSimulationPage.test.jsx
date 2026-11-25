import { beforeEach, describe, expect, it, vi } from 'vitest'
import { fireEvent, render, screen, waitFor } from '@testing-library/react'
import DataSimulationPage from '../features/data-simulation/DataSimulationPage.jsx'
import { apiFetch } from '../lib/apiClient.js'

vi.mock('../lib/apiClient.js', () => ({ apiFetch: vi.fn() }))

const sourcePayload = {
  datasets: [{ id: 'DEMO-CORRIDOR-01', name: 'Corridor Geometry', display_name: 'Synthetic — authored for this project', data_source_type: 'SIMULATED', provider: 'RailSync project', source_url: null, retrieval_date: null, licence: 'CC0', update_date: null, limitations: 'Synthetic geometry', classification: 'simulated', record_counts: { stations: 8 }, station_count: 8 }],
  provenance_counts: { stations: { SIMULATED: 8 } },
  connectors: ['TMS', 'SMMS', 'TDMS', 'COA', 'Timetable', 'Forecast'].map((name) => ({ name, connector_version: `${name.toLowerCase()}-sim-v1`, label: 'SIMULATED adapter' })),
  provenance_types: ['PUBLIC_REFERENCE', 'SIMULATED', 'MANUAL_DEMO', 'DERIVED'],
  map_attribution: '© OpenStreetMap contributors (ODbL) · RailSync synthetic data',
  simulation_time_scale: { base_rate_sim_seconds_per_real_second: 60, explanation: 'At 1×, 1 real minute = 1 simulated hour.' },
}
const scenarioPayload = { items: [{ id: 'scenario-1', name: 'normal_operations', seed: 42, description: 'SIMULATED normal scenario', is_active: true }] }
const simulationState = { scenario_id: 'scenario-1', status: 'PAUSED', simulation_time: '2026-11-22T00:00:00Z', speed_multiplier: 1, data_status: 'SIMULATED' }

function setup(role = 'PLANNER') {
  localStorage.setItem('railsync_user', JSON.stringify({ role }))
  apiFetch.mockImplementation(async (path) => {
    if (path === '/api/v1/data/sources') return sourcePayload
    if (path === '/api/v1/simulation/scenarios') return scenarioPayload
    if (path === '/api/v1/simulation/state') return simulationState
    return simulationState
  })
  return render(<DataSimulationPage />)
}

describe('DataSimulationPage', () => {
  beforeEach(() => { vi.clearAllMocks(); localStorage.clear(); vi.stubGlobal('confirm', vi.fn(() => true)) })

  it('shows dataset details in a drawer and labels every connector as a simulated adapter', async () => {
    setup()
    fireEvent.click(await screen.findByRole('button', { name: 'Dataset details' }))
    expect(screen.getByRole('dialog')).toHaveTextContent('Synthetic — authored for this project')
    expect(screen.getAllByText('Not recorded')).toHaveLength(3)
    expect(screen.getByRole('dialog')).toHaveTextContent('Synthetic geometry')
    for (const connector of sourcePayload.connectors) {
      expect(screen.getByText(connector.name)).toBeInTheDocument()
      expect(screen.getByText(connector.connector_version)).toBeInTheDocument()
    }
    expect(screen.getAllByText('SIMULATED adapter')).toHaveLength(6)
  })

  it('gates simulation controls and scenario activation by role', async () => {
    setup('REVIEWER')
    await screen.findByText('normal operations')
    expect(screen.getByRole('button', { name: 'Start' })).toBeDisabled()
    expect(screen.getByRole('button', { name: 'Reset' })).toBeDisabled()
    expect(screen.getByRole('button', { name: 'Active' })).toBeDisabled()
    expect(screen.getByText('Read-only access')).toBeInTheDocument()
  })

  it('requires confirmation before reset and displays server response before success', async () => {
    setup()
    fireEvent.click(await screen.findByRole('button', { name: 'Reset' }))
    expect(window.confirm).toHaveBeenCalledWith('Reset the active simulated scenario to its start time?')
    await waitFor(() => expect(apiFetch).toHaveBeenCalledWith('/api/v1/simulation/reset', { method: 'POST' }))
    expect(await screen.findByText('Server confirmed the action')).toBeInTheDocument()
    expect(screen.getByText(/Status: PAUSED/)).toBeInTheDocument()
  })

  it('does not call reset when confirmation is cancelled', async () => {
    window.confirm.mockReturnValue(false)
    setup()
    fireEvent.click(await screen.findByRole('button', { name: 'Reset' }))
    expect(window.confirm).toHaveBeenCalledTimes(1)
    expect(apiFetch).not.toHaveBeenCalledWith('/api/v1/simulation/reset', expect.anything())
  })
})
