import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { render, screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import ReportsPage from '../features/reports/ReportsPage.jsx'

vi.mock('../lib/apiClient.js', () => ({ apiFetch: vi.fn() }))
import { apiFetch } from '../lib/apiClient.js'

const TOKEN = 'test-token-abc'

const fullSummary = {
  tasks_by_department_and_priority: [
    { department: 'ENG', priority_band: 'HIGH', count: 5 },
    { department: 'TRD', priority_band: 'CRITICAL', count: 3 },
    { department: 'SNT', priority_band: 'LOW', count: 2 },
  ],
  completed_task_count: 4,
  overdue_task_count: 2,
  block_utilisation_by_section: {
    'sec-1': { occupied_minutes: 30, block_minutes: 60, utilisation_pct: 50 },
    'sec-2': { occupied_minutes: 15, block_minutes: 60, utilisation_pct: 25 },
  },
  scheduled_count: 10,
  unassigned_count: 1,
  conflicts_by_category: { BLOCK_CONFLICT: 2, RESOURCE_SHORTAGE: 1 },
  train_disruption_proxy_pair: {
    baseline_run_id: 'base-1',
    baseline_minutes: 20,
    optimised_run_id: 'opt-1',
    optimised_minutes: 15,
  },
  asset_availability_pct: 78.5,
  asset_health_pct: 80,
  asset_health_threshold: 50,
  asset_health_null_substitutions: [],
  simulation_date: '2026-01-10T00:00:00+00:00',
  data_status: 'DERIVED',
}

const emptySummary = {
  tasks_by_department_and_priority: [],
  completed_task_count: 0,
  overdue_task_count: 0,
  block_utilisation_by_section: {},
  scheduled_count: 0,
  unassigned_count: 0,
  conflicts_by_category: {},
  train_disruption_proxy_pair: null,
  asset_availability_pct: null,
  asset_health_pct: 0,
  asset_health_threshold: 50,
  asset_health_null_substitutions: [],
  simulation_date: null,
  data_status: 'DERIVED',
}

const runsResponse = {
  items: [
    { schedule_run_id: 'run-1', name: 'Morning plan', status: 'OPTIMAL', validation_status: 'VALID', solver_name: 'CP-SAT' },
    { schedule_run_id: 'run-2', name: 'naive baseline', status: 'FEASIBLE', validation_status: 'VALID', solver_name: 'MANUAL_BASELINE_GREEDY' },
    { schedule_run_id: 'run-3', name: 'Earlier naive baseline', status: 'FEASIBLE', validation_status: 'VALID', solver_name: 'MANUAL_BASELINE_GREEDY' },
    { schedule_run_id: 'run-4', name: 'Earlier optimiser', status: 'FEASIBLE', validation_status: 'VALID', solver_name: 'CP-SAT' },
  ],
  page: 1,
  page_size: 100,
  total: 2,
}

const metricsByRun = {
  'run-1': {
    scheduled_count: 9,
    unassigned_count: 2,
    priority_weighted_coverage: 0.9,
    distinct_blocks: 6,
    hard_violations: 0,
    conflict_count: 1,
    train_disruption_proxy_minutes: 15,
    asset_availability_pct: 82.5,
    solve_time_ms: 2400,
  },
  'run-2': {
    scheduled_count: 7,
    unassigned_count: 4,
    priority_weighted_coverage: 0.7,
    distinct_blocks: 5,
    hard_violations: 1,
    conflict_count: 3,
    train_disruption_proxy_minutes: 20,
    asset_availability_pct: 78.5,
    solve_time_ms: 1800,
  },
  'run-3': {
    scheduled_count: 8,
    unassigned_count: 3,
    priority_weighted_coverage: 0.8,
    distinct_blocks: 5,
    hard_violations: 0,
    conflict_count: 2,
    train_disruption_proxy_minutes: 10,
    asset_availability_pct: 80,
    solve_time_ms: 1900,
  },
  'run-4': {
    scheduled_count: 8,
    unassigned_count: 3,
    priority_weighted_coverage: 0.8,
    distinct_blocks: 6,
    hard_violations: 0,
    conflict_count: 1,
    train_disruption_proxy_minutes: 18,
    asset_availability_pct: 81,
    solve_time_ms: 2500,
  },
}

function mockApi(summary = fullSummary, overrides = {}) {
  apiFetch.mockImplementation(async (path) => {
    const { pathname } = new URL(path, 'http://localhost')
    if (pathname.endsWith('/reports/summary')) return summary
    if (pathname.endsWith('/scheduling/runs')) return runsResponse
    if (pathname.endsWith('/metrics')) {
      const runId = pathname.split('/').at(-2)
      return { metrics: metricsByRun[runId], data_status: 'SIMULATED' }
    }
    return overrides[pathname] ?? {}
  })
}

function renderPage() {
  const queryClient = new QueryClient({
    defaultOptions: { queries: { retry: false, gcTime: 0 }, mutations: { retry: false } },
  })
  return render(
    <QueryClientProvider client={queryClient}>
      <ReportsPage />
    </QueryClientProvider>,
  )
}

function csvFetchResponse() {
  return {
    ok: true,
    status: 200,
    headers: { get: () => 'attachment; filename="schedule-run-1.csv"' },
    blob: async () => new Blob([
      'task_code,disclaimer\nTSK-1,"SIMULATED — demo schedule, requires authorised operational review"\n',
    ], { type: 'text/csv' }),
    json: async () => ({}),
  }
}

describe('Reports & Analytics page', () => {
  beforeEach(() => {
    vi.clearAllMocks()
    localStorage.setItem('railsync_access_token', TOKEN)
    mockApi()
  })

  afterEach(() => {
    localStorage.clear()
    vi.unstubAllGlobals()
  })

  it('renders every chart from API data with table alternatives', async () => {
    renderPage()
    await screen.findByText('Reports & Analytics')

    expect(await screen.findByRole('img', { name: /Tasks by department and priority band/ })).toBeInTheDocument()
    expect(screen.getByRole('img', { name: /Tasks by priority band/ })).toBeInTheDocument()
    expect(screen.getByRole('img', { name: /Completed vs overdue tasks: 4 completed, 2 overdue/ })).toBeInTheDocument()
    expect(screen.getByRole('img', { name: /Block utilisation by section/ })).toBeInTheDocument()
    expect(screen.getByRole('img', { name: /Scheduled vs unassigned tasks: 10 scheduled, 1 unassigned/ })).toBeInTheDocument()
    expect(screen.getByRole('img', { name: /Conflicts by category, 3 conflicts/ })).toBeInTheDocument()
    expect(screen.getByRole('img', { name: /Asset availability 78.5% and asset health 80%/ })).toBeInTheDocument()
    expect(screen.getByRole('img', { name: /Train disruption proxy, first-fit heuristic baseline 20 minutes and optimiser 15 minutes/ })).toBeInTheDocument()
    expect(screen.getByRole('combobox', { name: 'First-fit heuristic baseline' })).toBeInTheDocument()
    expect(screen.getByRole('cell', { name: 'Asset availability' })).toBeInTheDocument()
    expect(screen.queryByText(/D-\d{2}/)).not.toBeInTheDocument()
    expect(screen.queryByText('DEMO SIMULATION — NOT LIVE RAILWAY DATA')).not.toBeInTheDocument()

    // Every chart provides a table alternative.
    const tables = screen.getAllByRole('table')
    expect(tables.length).toBeGreaterThanOrEqual(8)
    // Axis meaning is surfaced through captions and aria-labels (non-colour).
    expect(screen.getByText('Tasks by department and priority band — data table')).toBeInTheDocument()
    expect(screen.getByText('Asset availability — data table')).toBeInTheDocument()
  })

  it('renders the asset availability formula in the chart label', async () => {
    renderPage()
    await screen.findByRole('img', { name: /Asset availability 78.5%/ })
    expect(screen.getByRole('img', { name: /clamp\(100/ })).toBeInTheDocument()
    expect(screen.getByText(/Availability KPI with health snapshot/)).toHaveAttribute(
      'title',
      expect.stringContaining('clamp(100'),
    )
  })

  it('downloads the selected run CSV with the bearer token attached', async () => {
    const fetchMock = vi.fn(async () => csvFetchResponse())
    vi.stubGlobal('fetch', fetchMock)
    const user = userEvent.setup()
    renderPage()

    const downloadButton = await screen.findByRole('button', { name: 'Download CSV' })
    await user.click(downloadButton)

    await waitFor(() => {
      expect(fetchMock).toHaveBeenCalledTimes(1)
    })
    const [url, options] = fetchMock.mock.calls[0]
    expect(String(url)).toContain('/reports/schedule/run-1.csv')
    expect(options.headers.Authorization).toBe(`Bearer ${TOKEN}`)
  })

  it('shows the server error when the CSV export is refused', async () => {
    const fetchMock = vi.fn(async () => ({
      ok: false,
      status: 403,
      headers: { get: () => '' },
      json: async () => ({ error: { code: 'FORBIDDEN', message: 'Reviewer cannot export this run' } }),
    }))
    vi.stubGlobal('fetch', fetchMock)
    const user = userEvent.setup()
    renderPage()

    const downloadButton = await screen.findByRole('button', { name: 'Download CSV' })
    await user.click(downloadButton)

    expect(await screen.findByText('Reviewer cannot export this run')).toBeInTheDocument()
  })

  it('shows all selected-run metrics as measured values without improvement percentages', async () => {
    renderPage()
    await screen.findByRole('img', { name: /Train disruption proxy, first-fit heuristic baseline 20 minutes and optimiser 15 minutes/ })
    const comparison = screen.getByRole('region', { name: 'Baseline vs optimiser (measured run pair)' })
    expect(await within(comparison).findByText(/The first-fit heuristic recorded 20 minutes; the optimiser recorded 15 minutes/)).toBeInTheDocument()
    const table = within(comparison).getByRole('table', {
      name: 'Baseline vs optimiser — selected run pair, measured metrics',
    })
    expect(within(table).getAllByRole('row')).toHaveLength(10)
    expect(within(table).getByRole('row', { name: /Scheduled tasks 7 9/ })).toBeInTheDocument()
    expect(within(table).getByRole('row', { name: /Unassigned tasks 4 2/ })).toBeInTheDocument()
    expect(within(table).getByRole('row', { name: /Priority-weighted coverage 0.7 0.9/ })).toBeInTheDocument()
    expect(within(table).getByRole('row', { name: /Blocks 5 6/ })).toBeInTheDocument()
    expect(within(table).getByRole('row', { name: /Hard violations 1 0/ })).toBeInTheDocument()
    expect(within(table).getByRole('row', { name: /Conflicts 3 1/ })).toBeInTheDocument()
    expect(within(table).getByRole('row', { name: /Train disruption proxy \(minutes\) 20 15/ })).toBeInTheDocument()
    expect(within(table).getByRole('row', { name: /Asset availability \(%\) 78\.5% 82\.5%/ })).toBeInTheDocument()
    expect(within(table).getByRole('row', { name: /Solver time \(ms\) 1,800 2,400/ })).toBeInTheDocument()
    expect(within(comparison).queryByText(/improvement|improved by \d+%/i)).not.toBeInTheDocument()
  })

  it('compares a selected run pair and states plainly when the baseline is lower', async () => {
    const user = userEvent.setup()
    renderPage()
    await screen.findByRole('img', { name: /Train disruption proxy/ })
    await user.selectOptions(screen.getByRole('combobox', { name: 'First-fit heuristic baseline' }), 'run-3')
    await user.selectOptions(screen.getByRole('combobox', { name: 'Optimiser run' }), 'run-4')
    const comparison = screen.getByRole('region', { name: 'Baseline vs optimiser (measured run pair)' })
    expect(await within(comparison).findByText(/The first-fit heuristic was lower for this run pair/)).toBeInTheDocument()
    expect(within(comparison).getByText('10', { selector: 'td' })).toBeInTheDocument()
    expect(within(comparison).getByText('18', { selector: 'td' })).toBeInTheDocument()
  })

  it('shows empty states when the summary carries no data', async () => {
    apiFetch.mockImplementation(async (path) => {
      const { pathname } = new URL(path, 'http://localhost')
      if (pathname.endsWith('/reports/summary')) return emptySummary
      if (pathname.endsWith('/scheduling/runs')) return { items: [], page: 1, page_size: 100, total: 0 }
      return {}
    })
    renderPage()
    expect(await screen.findAllByText('No prioritised tasks are available.')).toHaveLength(2)
    expect(screen.getByText('No completed or overdue tasks to compare.')).toBeInTheDocument()
    expect(screen.getByText('No block utilisation data for the latest valid run.')).toBeInTheDocument()
    expect(screen.getByText('No conflicts recorded for the latest valid run.')).toBeInTheDocument()
    expect(screen.getByText(/Create a naive baseline \(first-fit heuristic\) and a valid optimiser run/)).toBeInTheDocument()
    expect(screen.getByText('No schedule runs are available to export.')).toBeInTheDocument()
  })

  it('shows an error state with a retry when the summary fails', async () => {
    apiFetch.mockImplementation(async (path) => {
      const { pathname } = new URL(path, 'http://localhost')
      if (pathname.endsWith('/reports/summary')) throw new Error('Reports unavailable')
      if (pathname.endsWith('/scheduling/runs')) return runsResponse
      return {}
    })
    const user = userEvent.setup()
    renderPage()
    expect(await screen.findByText('Report summary could not be loaded')).toBeInTheDocument()

    apiFetch.mockImplementation(async (path) => {
      const { pathname } = new URL(path, 'http://localhost')
      if (pathname.endsWith('/reports/summary')) return fullSummary
      if (pathname.endsWith('/scheduling/runs')) return runsResponse
      return {}
    })
    await user.click(screen.getByRole('button', { name: 'Retry loading report' }))
    expect(await screen.findByRole('img', { name: /Tasks by department and priority band/ })).toBeInTheDocument()
  })
})
