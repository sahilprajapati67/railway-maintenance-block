import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { render, screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import ConflictsPage from '../features/conflicts/ConflictsPage.jsx'
import SchedulingTools from '../features/scheduling/SchedulingTools.jsx'

vi.mock('../lib/apiClient.js', () => ({ apiFetch: vi.fn() }))
import { apiFetch } from '../lib/apiClient.js'

const runId = 'run-1'
const otherRunId = 'run-2'
const taskId = 'task-1'
const conflictCategories = [
  'Train occupancy overlap',
  'Track section overlap',
  'Crew/resource over-allocation',
  'Duration/window mismatch',
  'Missing route/traffic data',
  'Incompatible departmental task pairing',
  'Objective trade-off',
]
const validRun = {
  schedule_run_id: runId,
  name: 'Valid simulated schedule',
  status: 'OPTIMAL',
  validation_status: 'VALID',
  validation: { is_valid: true },
  review_status: 'NONE',
  solver_name: 'ORTOOLS_CP_SAT',
  configuration: { planning_horizon: 'DAY' },
}
const timeline = {
  schedule_run_id: runId,
  planning_start_at: '2026-01-10T00:00:00Z',
  planning_end_at: '2026-01-11T00:00:00Z',
  planning_horizon: 'DAY',
  snapshot_created_at: '2026-01-10T00:00:00Z',
  sections: [{ id: 'section-1', code: 'SEC-01', name: 'Demo section', display_order: 0 }],
  candidate_windows: [{
    window_id: 'window-1',
    section_id: 'section-1',
    starts_at: '2026-01-10T02:00:00Z',
    ends_at: '2026-01-10T10:00:00Z',
  }],
  occupancies: [{
    train_run_id: 'train-1',
    train_number: 'SIM-12001',
    section_id: 'section-1',
    raw_starts_at: '2026-01-10T03:00:00Z',
    raw_ends_at: '2026-01-10T03:30:00Z',
    buffered_starts_at: '2026-01-10T02:55:00Z',
    buffered_ends_at: '2026-01-10T03:35:00Z',
    high_impact: false,
  }],
  data_status: 'SIMULATED',
}
const assignment = {
  id: 'assignment-1',
  task_id: taskId,
  task_code: 'TSK-001',
  title: 'Inspect rail segment',
  section_id: 'section-1',
  starts_at: '2026-01-10T04:00:00Z',
  ends_at: '2026-01-10T05:00:00Z',
  assigned_resource_ids: ['resource-1'],
}
const comparison = {
  baseline_run_id: runId,
  other_run_id: otherRunId,
  baseline_status: 'OPTIMAL',
  other_status: 'FEASIBLE',
  newly_scheduled_task_ids: ['task-new'],
  newly_unassigned_task_ids: ['task-lost'],
  moved_tasks: [{
    task_id: taskId,
    old_start: '2026-01-10T04:00:00Z',
    new_start: '2026-01-10T06:00:00Z',
    old_section_id: 'section-1',
    new_section_id: 'section-2',
  }],
  resource_changes: [{
    task_id: taskId,
    old_resource_ids: ['resource-1'],
    new_resource_ids: ['resource-2'],
  }],
  conflict_count_delta: 1,
  objective_delta: -12,
  different_seed: true,
  different_weights: true,
  different_horizon: false,
  data_status: 'SIMULATED',
}
const metrics = {
  scheduled_count: 3,
  unassigned_count: 1,
  priority_weighted_coverage: 0.75,
  distinct_blocks: 2,
  hard_violations: 0,
  conflict_count: 1,
  train_disruption_proxy_minutes: 15,
  asset_availability_pct: 91.25,
  solve_time_ms: 125,
}

function renderWithQuery(element) {
  const queryClient = new QueryClient({
    defaultOptions: { queries: { retry: false, gcTime: 0 }, mutations: { retry: false } },
  })
  return render(<QueryClientProvider client={queryClient}>{element}</QueryClientProvider>)
}

function conflictItems() {
  return conflictCategories.map((category, index) => ({
    id: `conflict-${index}`,
    schedule_run_id: runId,
    conflict_type: 'UNASSIGNED_TASK',
    reason_code: 'UNKNOWN',
    category,
    severity: 'WARNING',
    task_ids: [taskId],
    train_run_ids: ['train-1'],
    section_id: 'section-1',
    starts_at: '2026-01-10T04:00:00Z',
    ends_at: '2026-01-10T05:00:00Z',
    description: `Explanation for ${category}`,
    suggested_resolution: 'Review the affected simulated interval.',
    status: 'OPEN',
    status_comment: null,
  }))
}

function conflictResponse(path) {
  const url = new URL(path, 'http://localhost')
  const pathname = url.pathname
  if (pathname.endsWith('/auth/me')) return { id: 'planner-1', role: 'PLANNER' }
  if (pathname.endsWith('/scheduling/runs') && !pathname.includes(runId)) {
    return {
      items: [{ ...validRun }],
      page: 1,
      page_size: 100,
      total: 1,
    }
  }
  if (pathname.endsWith(`/scheduling/runs/${runId}/timeline`)) return timeline
  if (pathname.endsWith(`/scheduling/runs/${runId}/conflicts`)) {
    return { items: conflictItems(), page: 1, page_size: 100, total: conflictCategories.length }
  }
  if (pathname.endsWith(`/scheduling/runs/${runId}`)) return validRun
  return {}
}

function toolsResponse(path) {
  const url = new URL(path, 'http://localhost')
  const pathname = url.pathname
  if (pathname.endsWith(`/scheduling/runs/${runId}/timeline`)) return timeline
  if (pathname.endsWith(`/scheduling/runs/${runId}/assignments`)) {
    return { items: [assignment], page: 1, page_size: 100, total: 1 }
  }
  if (pathname.endsWith(`/scheduling/runs/${runId}/unassigned`)) {
    return {
      items: [{ task_ids: ['task-lost'], reason_code: 'OPTIMISER_TRADEOFF' }],
      page: 1,
      page_size: 100,
      total: 1,
    }
  }
  if (pathname.endsWith(`/scheduling/runs/${runId}/compare/${otherRunId}`)) return comparison
  if (pathname.endsWith(`/scheduling/runs/${runId}/metrics`)) {
    return { schedule_run_id: runId, metrics, data_status: 'SIMULATED' }
  }
  if (pathname.endsWith(`/scheduling/runs/${otherRunId}/metrics`)) {
    return { schedule_run_id: otherRunId, metrics: { ...metrics, scheduled_count: 4 }, data_status: 'SIMULATED' }
  }
  if (pathname.endsWith(`/scheduling/runs/${runId}`)) return validRun
  if (pathname.endsWith(`/scheduling/runs/${otherRunId}`)) {
    return { ...validRun, schedule_run_id: otherRunId, name: 'What-if proposal', status: 'FEASIBLE' }
  }
  return {}
}

function renderSchedulingTools(overrides = {}) {
  const defaults = {
    runs: [
      { ...validRun },
      { ...validRun, schedule_run_id: otherRunId, name: 'What-if proposal', status: 'FEASIBLE' },
    ],
    activeRunId: otherRunId,
    references: {
      trainRuns: [{ id: 'train-1', train_number: 'SIM-12001', simulated_delay_minutes: 0 }],
      tasks: [
        { id: taskId, task_code: 'TSK-001', title: 'Inspect rail segment' },
        { id: 'task-lost', task_code: 'TSK-002', title: 'Maintain switch' },
        { id: 'task-new', task_code: 'TSK-003', title: 'Check signal' },
      ],
      resources: [{ id: 'resource-1', resource_code: 'CREW-01' }],
      sections: timeline.sections,
    },
    baselineRunId: runId,
    onBaselineRunChange: vi.fn(),
    comparisonRunId: otherRunId,
    onComparisonRunChange: vi.fn(),
    onRunCreated: vi.fn(),
    mayWrite: true,
    showBaselineOutline: false,
    onShowBaselineOutlineChange: vi.fn(),
  }
  return renderWithQuery(<SchedulingTools {...defaults} {...overrides} />)
}

describe('Phase 7B scheduling and conflicts tools', () => {
  beforeEach(() => {
    vi.clearAllMocks()
    apiFetch.mockImplementation(async (path) => conflictResponse(path))
  })

  it('renders every conflict category and labels suggestions as heuristic', async () => {
    renderWithQuery(<ConflictsPage />)
    for (const category of conflictCategories) {
      expect(await screen.findByText(category, { selector: 'td' })).toBeInTheDocument()
    }
    expect(screen.getAllByText('Heuristic suggestion — not authoritative')).toHaveLength(conflictCategories.length)
    expect(screen.getAllByText('WARNING').length).toBeGreaterThan(0)
    expect(screen.getAllByText('OPEN').length).toBeGreaterThan(0)
  })

  it('sends category, severity and status filters to the conflicts endpoint', async () => {
    const user = userEvent.setup()
    renderWithQuery(<ConflictsPage />)
    await screen.findByText('Train occupancy overlap', { selector: 'td' })
    await user.selectOptions(screen.getByLabelText('Category'), 'Train occupancy overlap')
    await user.selectOptions(screen.getByLabelText('Severity'), 'WARNING')
    await user.selectOptions(screen.getByLabelText('Status'), 'DISMISSED')

    await waitFor(() => {
      const request = apiFetch.mock.calls
        .map(([path]) => new URL(path, 'http://localhost'))
        .find((url) => url.pathname.endsWith(`/scheduling/runs/${runId}/conflicts`)
          && url.searchParams.get('category') === 'Train occupancy overlap'
          && url.searchParams.get('severity') === 'WARNING'
          && url.searchParams.get('status') === 'DISMISSED')
      expect(request).toBeDefined()
    })
  })

  it('keeps conflict triage controls hidden for reviewers', async () => {
    apiFetch.mockImplementation(async (path) => {
      if (new URL(path, 'http://localhost').pathname.endsWith('/auth/me')) {
        return { id: 'reviewer-1', role: 'REVIEWER' }
      }
      return conflictResponse(path)
    })
    const user = userEvent.setup()
    renderWithQuery(<ConflictsPage />)
    await user.click(await screen.findAllByRole('button', { name: 'Details' }).then((buttons) => buttons[0]))
    const dialog = await screen.findByRole('dialog', { name: 'Conflict details' })
    expect(within(dialog).queryByRole('heading', { name: 'Update triage status' })).not.toBeInTheDocument()
    expect(within(dialog).getByText('SIMULATED')).toBeInTheDocument()
  })

  it('only reports a conflict status change after the PATCH response', async () => {
    let updatedStatus = 'OPEN'
    apiFetch.mockImplementation(async (path, options = {}) => {
      const { pathname } = new URL(path, 'http://localhost')
      if (pathname === '/api/v1/scheduling/conflicts/conflict-0' && options.method === 'PATCH') {
        updatedStatus = JSON.parse(options.body).status
        return { id: 'conflict-0', status: updatedStatus }
      }
      if (pathname.endsWith(`/scheduling/runs/${runId}/conflicts`)) {
        const items = conflictItems().map((item) => (
          item.id === 'conflict-0' ? { ...item, status: updatedStatus } : item
        ))
        return { items, page: 1, page_size: 100, total: items.length }
      }
      return conflictResponse(path)
    })
    const user = userEvent.setup()
    renderWithQuery(<ConflictsPage />)
    await user.click((await screen.findAllByRole('button', { name: 'Details' }))[0])
    const dialog = await screen.findByRole('dialog', { name: 'Conflict details' })
    await user.selectOptions(within(dialog).getByLabelText('Status'), 'RESOLVED')
    await user.click(within(dialog).getByRole('button', { name: 'Save status' }))
    expect(await within(dialog).findByText('Conflict triage status updated.')).toBeInTheDocument()
    await waitFor(() => {
      const request = apiFetch.mock.calls.find(([path, options]) => (
        path === '/api/v1/scheduling/conflicts/conflict-0' && options?.method === 'PATCH'
      ))
      expect(JSON.parse(request[1].body)).toEqual({ status: 'RESOLVED', comment: '' })
    })
  })

  it('prevents submission of a what-if with no changes', async () => {
    apiFetch.mockImplementation(async (path) => toolsResponse(path))
    renderSchedulingTools()
    const submit = await screen.findByRole('button', { name: 'Run what-if' })
    expect(submit).toBeDisabled()
    expect(apiFetch.mock.calls.some(([path, options]) => (
      path.endsWith('/what-if') && options?.method === 'POST'
    ))).toBe(false)
  })

  it('shows server 422 field messages on the matching what-if change', async () => {
    apiFetch.mockImplementation(async (path, options = {}) => {
      if (path.endsWith(`/scheduling/runs/${runId}/what-if`) && options.method === 'POST') {
        throw Object.assign(new Error('Request validation failed'), {
          status: 422,
          details: [{
            loc: ['body', 'changes', 0, 'delta_minutes'],
            msg: 'Delay adjustment is outside the permitted range.',
          }],
        })
      }
      return toolsResponse(path)
    })
    const user = userEvent.setup()
    renderSchedulingTools()
    await screen.findByText(/Changes use the baseline snapshot/)
    await user.click(screen.getByRole('button', { name: 'Add change' }))
    await user.click(screen.getByRole('button', { name: 'Run what-if' }))
    expect(await screen.findByText('Delay adjustment is outside the permitted range.')).toBeInTheDocument()
  })

  it('renders moved and newly scheduled or unassigned task comparison details', async () => {
    apiFetch.mockImplementation(async (path) => toolsResponse(path))
    renderSchedulingTools()
    const comparisonPanel = screen.getByRole('region', { name: 'Run comparison' })
    expect(await within(comparisonPanel).findByText('Inputs differ: seed, weights.')).toBeInTheDocument()
    expect(within(comparisonPanel).getAllByText('TSK-001').length).toBeGreaterThan(0)
    expect(within(comparisonPanel).getByText('TSK-003')).toBeInTheDocument()
    expect(within(comparisonPanel).getByText('TSK-002')).toBeInTheDocument()
    expect(within(comparisonPanel).getByText('Old resources: resource-1')).toBeInTheDocument()
  })

  it('shows the naive baseline label and side-by-side measured metrics without improvement percentages', async () => {
    apiFetch.mockImplementation(async (path) => toolsResponse(path))
    const baseline = {
      ...validRun,
      solver_name: 'MANUAL_BASELINE_GREEDY',
      name: 'First fit',
    }
    apiFetch.mockImplementation(async (path) => {
      if (new URL(path, 'http://localhost').pathname.endsWith(`/scheduling/runs/${runId}`)) {
        return baseline
      }
      return toolsResponse(path)
    })
    renderSchedulingTools({
      runs: [
        baseline,
        { ...validRun, schedule_run_id: otherRunId, name: 'What-if proposal', status: 'FEASIBLE' },
      ],
      baselineRunId: runId,
    })
    const metricsPanel = screen.getByRole('region', { name: 'Run metrics' })
    expect(await within(metricsPanel).findByText("Naive baseline — first-fit heuristic, not a real planner's schedule")).toBeInTheDocument()
    expect(within(metricsPanel).getByText('What-if proposal')).toBeInTheDocument()
    expect(within(metricsPanel).getAllByText('91.25%')).toHaveLength(2)
    expect(within(metricsPanel).queryByText(/improvement/i)).not.toBeInTheDocument()
  })
})
