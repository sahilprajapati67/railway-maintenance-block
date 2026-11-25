import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { render, screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { MemoryRouter } from 'react-router-dom'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import ShellContext from '../components/layout/ShellContext.js'
import DashboardPage from '../features/dashboard/DashboardPage.jsx'

vi.mock('../lib/apiClient.js', () => ({ apiFetch: vi.fn() }))
vi.mock('../features/map/LiveOperationsPage.jsx', () => ({
  StaticMapLayers: () => <div data-testid="shared-live-operations-map-layers" />,
}))
vi.mock('react-leaflet', () => ({
  MapContainer: ({ children, className }) => <div className={className}>{children}</div>,
  TileLayer: () => null,
  useMap: () => ({ fitBounds: vi.fn() }),
}))

import { apiFetch } from '../lib/apiClient.js'

const corridorId = 'corridor-1'
const runId = 'valid-run-1'

const summary = {
  corridor_id: corridorId,
  date: '2026-11-22',
  trains_in_corridor: 14,
  open_tasks: 23,
  critical_tasks: 4,
  latest_valid_run_id: runId,
  latest_valid_run_status: 'FEASIBLE',
  scheduled_count: 18,
  unassigned_count: 5,
  utilisation_pct: 72.5,
  open_conflicts: 3,
  open_alerts: 2,
  on_time_performance_pct: 91.25,
  on_time_threshold_minutes: 5,
  data_status: {
    trains: 'SIMULATED',
    tasks: 'SIMULATED',
    schedule_metrics: 'DERIVED',
    conflicts: 'DERIVED',
    alerts: 'SIMULATED',
  },
}

function defaultResponse(path) {
  const { pathname, searchParams } = new URL(path, 'http://localhost')
  if (pathname.endsWith('/corridors')) {
    return { items: [{ id: corridorId, code: 'C-01', name: 'Demo corridor' }], total: 1 }
  }
  if (pathname.endsWith('/dashboard/summary')) return summary
  if (pathname.endsWith('/dashboard/alerts')) {
    expect(searchParams.get('status')).toBe('OPEN')
    expect(searchParams.get('page_size')).toBe('100')
    return {
      items: [{
        id: 'alert-1',
        schedule_run_id: 'superseded-run',
        category: 'RESOURCE_SHORTAGE',
        severity: 'WARNING',
        message: 'SIMULATED resource constraints left a task unassigned.',
        data_status: 'DERIVED',
      }],
      total: 1,
    }
  }
  if (pathname.endsWith('/dashboard/activity')) {
    return {
      items: [{
        id: 'activity-1',
        text: 'schedule run created — ScheduleRun',
        created_at: '2026-11-22T10:00:00Z',
      }],
      total: 1,
    }
  }
  if (pathname.endsWith(`/scheduling/runs/${runId}/timeline`)) {
    return {
      schedule_run_id: runId,
      sections: [{ id: 'section-1', code: 'SEC-01', name: 'Demo section' }],
      data_status: 'SIMULATED',
    }
  }
  if (pathname.endsWith(`/scheduling/runs/${runId}/assignments`)) {
    return {
      items: [{
        id: 'assignment-1',
        task_code: 'TSK-2026-101',
        title: 'Track inspection',
        section_id: 'section-1',
        starts_at: '2026-11-22T08:00:00Z',
        ends_at: '2026-11-22T09:00:00Z',
      }],
      total: 1,
      data_status: 'MIXED',
    }
  }
  if (pathname.endsWith(`/corridors/${corridorId}/map`)) {
    return {
      name: 'Demo corridor',
      data_status: 'SIMULATED',
      attribution: ['SIMULATED map data'],
      geojson: {
        type: 'FeatureCollection',
        features: [{
          type: 'Feature',
          geometry: { type: 'Point', coordinates: [77.4, 23.2] },
          properties: { feature_type: 'station', station_code: 'STA-01' },
        }],
      },
    }
  }
  return {}
}

function setupPage(simulation = null) {
  const queryClient = new QueryClient({
    defaultOptions: { queries: { retry: false, gcTime: 0 } },
  })
  return render(
    <MemoryRouter>
      <QueryClientProvider client={queryClient}>
        <ShellContext.Provider value={{ simulation }}>
          <DashboardPage />
        </ShellContext.Provider>
      </QueryClientProvider>
    </MemoryRouter>,
  )
}

describe('Overview dashboard', () => {
  beforeEach(() => {
    vi.clearAllMocks()
    apiFetch.mockImplementation(async (path) => defaultResponse(path))
  })

  it('renders KPI values, source badges, threshold tooltip and links from API data', async () => {
    setupPage()
    const kpis = await screen.findByRole('region', { name: 'Dashboard KPIs' })
    expect(await within(kpis).findByText('14')).toBeInTheDocument()
    expect(within(kpis).getByText('23')).toBeInTheDocument()
    expect(within(kpis).getByText('4')).toBeInTheDocument()
    expect(within(kpis).getByText('FEASIBLE')).toBeInTheDocument()
    expect(within(kpis).getByText('Open conflicts in latest valid run')).toBeInTheDocument()
    expect(within(kpis).getByText('18 / 5')).toBeInTheDocument()
    expect(within(kpis).getByText('72.5%')).toBeInTheDocument()
    expect(within(kpis).getByText('91.25%')).toBeInTheDocument()
    expect(within(kpis).getAllByLabelText('Data status: SIMULATED').length).toBeGreaterThan(0)
    expect(within(kpis).getByText('On-time performance')).toHaveAttribute(
      'title',
      'Share of RUNNING SIMULATED train runs with delay ≤ 5 minutes.',
    )
    expect(screen.queryByText('DEMO SIMULATION — NOT LIVE RAILWAY DATA')).not.toBeInTheDocument()
    expect(await screen.findByText(/1 open alert records across this corridor; 1 is from superseded runs/)).toBeInTheDocument()
    expect(screen.getByText(/RESOURCE SHORTAGE 1/)).toBeInTheDocument()
    expect(await screen.findByText('schedule run created — ScheduleRun')).toBeInTheDocument()
    expect(await screen.findByText(/TSK-2026-101 · Track inspection/)).toBeInTheDocument()
    expect(screen.getByTestId('shared-live-operations-map-layers')).toBeInTheDocument()
    expect(screen.getAllByRole('link', { name: 'Open full map' }).length).toBeGreaterThan(0)
    expect(await screen.findByRole('region', { name: 'Open alerts' })).toBeInTheDocument()
  })

  it('shows actionable empty states when no valid run or scored open tasks exist', async () => {
    apiFetch.mockImplementation(async (path) => {
      const { pathname } = new URL(path, 'http://localhost')
      if (pathname.endsWith('/dashboard/summary')) {
        return { ...summary, latest_valid_run_id: null, latest_valid_run_status: null }
      }
      if (pathname.endsWith('/maintenance/tasks')) return { items: [], total: 0 }
      if (pathname.endsWith('/ai/prioritisation/results')) return { items: [], total: 0 }
      if (pathname.endsWith('/dashboard/activity')) return { items: [], total: 0 }
      return defaultResponse(path)
    })
    setupPage()
    const windows = await screen.findByRole('region', { name: 'Next maintenance windows' })
    expect(await within(windows).findByText('No open tasks have a current priority score.')).toBeInTheDocument()
    expect(within(windows).getByRole('link', { name: 'Open AI prioritisation' })).toHaveAttribute(
      'href',
      '/prioritisation',
    )
    const activity = await screen.findByRole('region', { name: 'Recent activity' })
    expect(within(activity).getByText('No recent audit activity is available.')).toBeInTheDocument()
    expect(within(activity).getByRole('link', { name: 'Review maintenance tasks' })).toHaveAttribute(
      'href',
      '/maintenance',
    )
    expect(within(screen.getByRole('region', { name: 'Open alerts' })).getByText(
      'SIMULATED resource constraints left a task unassigned.',
    )).toBeInTheDocument()
  })

  it('shows an error and retry control when the summary endpoint fails', async () => {
    apiFetch.mockImplementation(async (path) => {
      if (new URL(path, 'http://localhost').pathname.endsWith('/dashboard/summary')) {
        throw new Error('Summary unavailable')
      }
      return defaultResponse(path)
    })
    setupPage()
    const kpis = await screen.findByRole('region', { name: 'Dashboard KPIs' })
    expect(await within(kpis).findByRole('alert')).toHaveTextContent('Summary unavailable')
    expect(within(kpis).getByRole('button', { name: 'Retry' })).toBeInTheDocument()
  })

  it('shows the outside-demo-day notice and resets through the simulation action', async () => {
    const user = userEvent.setup()
    const reset = vi.fn()
    setupPage({
      simulationState: { simulation_time: '2026-12-28T12:00:00Z' },
      userRole: 'PLANNER',
      reset,
    })
    expect(await screen.findByText(
      'Simulated clock (28 Dec 2026) is outside the demo day (22 Nov 2026). Reset to the scenario start.',
    )).toBeInTheDocument()
    await user.click(screen.getByRole('button', { name: 'Reset' }))
    expect(reset).toHaveBeenCalledOnce()
  })

  it('explains an unavailable on-time KPI when no simulated trains are running', async () => {
    apiFetch.mockImplementation(async (path) => {
      if (new URL(path, 'http://localhost').pathname.endsWith('/dashboard/summary')) {
        return { ...summary, on_time_performance_pct: null }
      }
      return defaultResponse(path)
    })
    setupPage()
    const kpis = await screen.findByRole('region', { name: 'Dashboard KPIs' })
    expect(await within(kpis).findByText('-')).toBeInTheDocument()
    expect(await within(kpis).findByText('On-time performance')).toHaveAttribute(
      'title',
      'No train runs in progress at the simulated time.',
    )
  })

  it.each([
    ['/api/v1/dashboard/alerts', 'Open alerts'],
    ['/api/v1/dashboard/activity', 'Recent activity'],
    [`/api/v1/corridors/${corridorId}/map`, 'Corridor map'],
  ])('shows a retryable error for %s', async (failedPath, panelName) => {
    apiFetch.mockImplementation(async (path) => {
      if (new URL(path, 'http://localhost').pathname === failedPath) {
        throw new Error('Endpoint unavailable')
      }
      return defaultResponse(path)
    })
    setupPage()
    const panel = await screen.findByRole('region', { name: panelName })
    expect(await within(panel).findByRole('alert')).toHaveTextContent('Endpoint unavailable')
    expect(within(panel).getByRole('button', { name: 'Retry' })).toBeInTheDocument()
  })
})
