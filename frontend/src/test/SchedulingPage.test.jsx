import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { render, screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import SchedulingPage from '../features/scheduling/SchedulingPage.jsx'

vi.mock('../lib/apiClient.js', () => ({ apiFetch: vi.fn() }))
import { apiFetch } from '../lib/apiClient.js'

const corridorId = 'corridor-1'
const runId = 'run-1'
const taskId = 'task-1'
const sectionId = 'section-1'
const departmentId = 'department-eng'

const run = {
  schedule_run_id: runId,
  name: 'SIMULATED DAY proposal',
  status: 'OPTIMAL',
  solver_status: 'OPTIMAL',
  solve_time_ms: 125,
  total_time_ms: 240,
  scheduled_task_count: 1,
  unassigned_task_count: 1,
  validation_status: 'VALID',
  validation: { is_valid: true, hard_constraint_violations: 0 },
  review_status: 'NONE',
  data_status: 'SIMULATED',
  demo_disclaimer: 'Proposed demo schedule — requires authorised operational review.',
  created_at: '2026-01-10T00:00:00Z',
  configuration: { planning_horizon: 'DAY' },
}

const task = {
  id: taskId,
  task_code: 'TSK-2026-104',
  title: 'Ultrasonic rail check',
  department_id: departmentId,
  severity: 'HIGH',
  compatible_group_key: 'ENG-TRACK',
}

function setupPage() {
  const queryClient = new QueryClient({
    defaultOptions: { queries: { retry: false, gcTime: 0 }, mutations: { retry: false } },
  })
  return render(
    <QueryClientProvider client={queryClient}>
      <SchedulingPage />
    </QueryClientProvider>,
  )
}

function defaultResponse(path) {
  const url = new URL(path, 'http://localhost')
  const { pathname } = url
  if (pathname.endsWith('/auth/me')) return { id: 'planner-1', role: 'PLANNER' }
  if (pathname.endsWith('/corridors')) {
    return { items: [{ id: corridorId, code: 'C-01', name: 'Demo corridor' }], total: 1 }
  }
  if (pathname.endsWith('/dashboard/summary')) return { date: '2026-01-21' }
  if (pathname.endsWith('/sections')) {
    return { items: [{ id: sectionId, section_code: 'SEC-01', corridor_id: corridorId }], total: 1 }
  }
  if (pathname.endsWith('/departments')) {
    return { items: [{ id: departmentId, code: 'ENG', name: 'Engineering' }], total: 1 }
  }
  if (pathname.endsWith('/resources')) {
    return { items: [{ id: 'resource-1', resource_code: 'CREW-01' }], total: 1 }
  }
  if (pathname.endsWith('/maintenance/tasks')) return { items: [task], total: 1 }
  if (pathname.endsWith('/ai/prioritisation/results')) {
    return {
      items: [{
        id: 'priority-1',
        task_id: taskId,
        score: 82,
        priority_band: 'HIGH',
      }],
      total: 1,
    }
  }
  if (pathname.endsWith('/scheduling/runs') && !pathname.includes(runId)) {
    return { items: [{ ...run }], page: 1, page_size: 100, total: 1 }
  }
  if (pathname.endsWith(`/scheduling/runs/${runId}/timeline`)) {
    return {
      schedule_run_id: runId,
      planning_start_at: '2026-01-10T00:00:00Z',
      planning_end_at: '2026-01-11T00:00:00Z',
      planning_horizon: 'DAY',
      snapshot_created_at: '2026-01-10T00:00:00Z',
      sections: [{
        id: sectionId,
        code: 'SEC-01',
        name: 'Demopur — Synthabad',
        display_order: 0,
      }],
      candidate_windows: [{
        window_id: 'window-1',
        section_id: sectionId,
        starts_at: '2026-01-10T02:00:00Z',
        ends_at: '2026-01-10T10:00:00Z',
      }],
      occupancies: [{
        train_run_id: 'train-1',
        train_number: 'DEMO-12001',
        section_id: sectionId,
        raw_starts_at: '2026-01-10T03:00:00Z',
        raw_ends_at: '2026-01-10T03:30:00Z',
        buffered_starts_at: '2026-01-10T02:55:00Z',
        buffered_ends_at: '2026-01-10T03:35:00Z',
        high_impact: true,
      }],
      priorities: { [taskId]: { score: 82, priority_band: 'HIGH' } },
      data_status: 'SIMULATED',
      high_impact_definition: 'SIMULATED EXPRESS/GOODS proxy',
      provenance: { candidate_windows: 'DERIVED', occupancies: 'SIMULATED/DERIVED' },
    }
  }
  if (pathname.endsWith(`/scheduling/runs/${runId}/assignments`)) {
    return {
      items: [{
        id: 'assignment-1',
        task_id: taskId,
        task_code: task.task_code,
        title: task.title,
        section_id: sectionId,
        starts_at: '2026-01-10T04:00:00Z',
        ends_at: '2026-01-10T05:00:00Z',
        assigned_resource_ids: ['resource-1'],
      }],
      total: 1,
    }
  }
  if (pathname.endsWith(`/scheduling/runs/${runId}/unassigned`)) {
    return {
      items: [{
        id: 'conflict-1',
        conflict_type: 'UNASSIGNED_TASK',
        reason_code: 'OPTIMISER_TRADEOFF',
        task_ids: ['task-2'],
        description: 'Unassigned based on the objective.',
      }],
      total: 1,
    }
  }
  if (pathname.endsWith(`/scheduling/runs/${runId}/conflicts`)) {
    return { items: [], total: 0 }
  }
  if (pathname.endsWith(`/scheduling/runs/${runId}`)) return { ...run }
  return {}
}

describe('Block Scheduling page', () => {
  beforeEach(() => {
    vi.clearAllMocks()
    apiFetch.mockImplementation(async (path) => defaultResponse(path))
  })

  it('defaults the planning date to the active scenario service date', async () => {
    setupPage()
    await waitFor(() => {
      expect(screen.getByLabelText('Planning date')).toHaveValue('2026-01-21')
    })
  })

  it.each([
    ['OPTIMAL', 'VALID', true],
    ['FEASIBLE', 'VALID', true],
    ['FAILED', 'INVALID', false],
  ])('renders %s result state and only valid schedules show assignments', async (status, validationStatus, isValid) => {
    apiFetch.mockImplementation(async (path) => {
      const response = defaultResponse(path)
      if (new URL(path, 'http://localhost').pathname.endsWith(`/scheduling/runs/${runId}`)) {
        return {
          ...run,
          status,
          solver_status: status,
          validation_status: validationStatus,
          validation: { is_valid: isValid, hard_constraint_violations: isValid ? 0 : 1 },
        }
      }
      return response
    })
    setupPage()
    const summary = await screen.findByRole(
      'region',
      { name: 'Schedule run result' },
      { timeout: 5000 },
    )
    const statusChip = within(summary).getByText(status, { selector: '.sched-status-chip' })
    expect(statusChip).toBeInTheDocument()
    if (status === 'FEASIBLE') {
      expect(statusChip).toHaveAttribute('title', 'Valid schedule found; optimality not proven')
    }
    expect(screen.getAllByText('SIMULATED', { selector: '.sched-simulated-badge' }).length).toBeGreaterThanOrEqual(2)
    expect(screen.getByText('Proposed demo schedule — requires authorised operational review.')).toBeInTheDocument()
    if (isValid) {
      expect(await screen.findByRole('button', { name: /Inspect TSK-2026-104/ })).toBeInTheDocument()
    } else {
      expect(screen.getByRole('heading', { name: 'No valid schedule' })).toBeInTheDocument()
      expect(screen.queryByRole('button', { name: /Inspect TSK-2026-104/ })).not.toBeInTheDocument()
    }
  })

  it('explains unassigned reason codes without claiming one exact cause', async () => {
    setupPage()
    const unassigned = await screen.findByRole('region', { name: 'Unassigned tasks' })
    expect(await within(unassigned).findByText('OPTIMISER TRADEOFF')).toBeInTheDocument()
    expect(within(unassigned).getByText(/objective trade-off, not a single hard blocker/)).toBeInTheDocument()
    expect(within(unassigned).getByText(/Individually feasible/)).toBeInTheDocument()
    expect(within(unassigned).getByText('task-2')).toBeInTheDocument()
  })

  it('opens the assignment inspector with Asia/Kolkata times and resources', async () => {
    const user = userEvent.setup()
    setupPage()
    await user.click(await screen.findByRole('button', { name: /Inspect TSK-2026-104/ }))
    const inspector = await screen.findByRole('dialog', { name: 'TSK-2026-104' })
    expect(within(inspector).getByText('10 Jan 2026, 09:30')).toBeInTheDocument()
    expect(within(inspector).getByText('10 Jan 2026, 10:30')).toBeInTheDocument()
    expect(within(inspector).getByText('CREW-01')).toBeInTheDocument()
    expect(within(inspector).getByText('ENG-TRACK')).toBeInTheDocument()
  })

  it('hides all write controls for a reviewer', async () => {
    apiFetch.mockImplementation(async (path) => {
      if (new URL(path, 'http://localhost').pathname.endsWith('/auth/me')) {
        return { id: 'reviewer-1', role: 'REVIEWER' }
      }
      return defaultResponse(path)
    })
    setupPage()
    expect(await screen.findByText('Reviewer access · read-only')).toBeInTheDocument()
    expect(screen.queryByRole('button', { name: 'Generate schedule' })).not.toBeInTheDocument()
    expect(screen.queryByRole('button', { name: 'Validate' })).not.toBeInTheDocument()
    expect(screen.queryByRole('button', { name: 'Save draft' })).not.toBeInTheDocument()
  })

  it.each([
    ['', undefined],
    ['0', 0],
  ])('preserves blank versus explicit zero bonus values in requests', async (bonusInput, expectedBonus) => {
    const user = userEvent.setup()
    setupPage()
    await screen.findByRole('region', { name: 'Schedule run result' }, { timeout: 5000 })
    await user.click(screen.getByRole('button', { name: 'Optimisation settings' }))
    const drawer = screen.getByRole('dialog', { name: 'Optimisation settings' })
    expect(within(drawer).getByLabelText(/Solver time limit/)).toHaveValue(15)
    expect(within(drawer).getByText(/up to 30 seconds/i)).toBeInTheDocument()
    await user.clear(within(drawer).getByLabelText('Overdue bonus'))
    if (bonusInput !== '') {
      await user.type(within(drawer).getByLabelText('Overdue bonus'), bonusInput)
    }
    expect(within(drawer).getByText(/Blank uses the default \(10\)/)).toBeInTheDocument()
    await user.click(within(drawer).getByRole('button', { name: 'Done' }))
    await user.click(screen.getByRole('button', { name: 'Generate schedule' }))

    await waitFor(() => {
      expect(apiFetch).toHaveBeenCalledWith(
        '/api/v1/scheduling/runs',
        expect.objectContaining({ method: 'POST' }),
      )
    })
    const request = apiFetch.mock.calls.find(([path, options]) => (
      path === '/api/v1/scheduling/runs' && options?.method === 'POST'
    ))
    const body = JSON.parse(request[1].body)
    expect(body.time_limit_seconds).toBe(15)
    if (expectedBonus === undefined) {
      expect(body.objective_weights).not.toHaveProperty('overdue_bonus')
    } else {
      expect(body.objective_weights.overdue_bonus).toBe(expectedBonus)
    }
    expect(body.objective_weights).not.toHaveProperty('critical_bonus')
  })

  it('opens settings and shows per-field 422 messages after schedule generation fails', async () => {
    apiFetch.mockImplementation(async (path, options = {}) => {
      if (path === '/api/v1/scheduling/runs' && options.method === 'POST') {
        throw Object.assign(new Error('Request validation failed'), {
          details: [{
            loc: ['body', 'objective_weights', 'overdue_bonus'],
            msg: 'Value error, overdue_bonus cannot exceed the priority weight',
          }],
        })
      }
      return defaultResponse(path)
    })
    const user = userEvent.setup()
    setupPage()
    await screen.findByRole('region', { name: 'Schedule run result' })
    await user.click(screen.getByRole('button', { name: 'Generate schedule' }))
    const drawer = await screen.findByRole('dialog', { name: 'Optimisation settings' })
    expect(within(drawer).getByText('overdue_bonus cannot exceed the priority weight')).toBeInTheDocument()
    expect(screen.getByText('Schedule generation failed')).toBeInTheDocument()
  })

  it('creates a naive baseline through the API and keeps it selectable in history', async () => {
    const baselineId = 'baseline-run-1'
    const baseline = {
      ...run,
      schedule_run_id: baselineId,
      name: 'First fit output',
      solver_name: 'MANUAL_BASELINE_GREEDY',
      status: 'FEASIBLE',
    }
    let baselineCreated = false
    apiFetch.mockImplementation(async (path, options = {}) => {
      const { pathname } = new URL(path, 'http://localhost')
      if (pathname === '/api/v1/scheduling/runs/baseline' && options.method === 'POST') {
        baselineCreated = true
        return { schedule_run_id: baselineId }
      }
      if (pathname.endsWith('/scheduling/runs') && !pathname.includes(runId)) {
        return {
          items: baselineCreated ? [{ ...run }, baseline] : [{ ...run }],
          page: 1,
          page_size: 100,
          total: baselineCreated ? 2 : 1,
        }
      }
      if (pathname.endsWith(`/scheduling/runs/${baselineId}/timeline`)) {
        return { ...defaultResponse(`/api/v1/scheduling/runs/${runId}/timeline`), schedule_run_id: baselineId }
      }
      if (pathname.includes(`/scheduling/runs/${runId}/compare/`)) {
        return {
          ...defaultResponse(`/api/v1/scheduling/runs/${runId}/compare/${baselineId}`),
          newly_scheduled_task_ids: [],
          newly_unassigned_task_ids: [],
          moved_tasks: [],
          resource_changes: [],
          conflict_count_delta: 0,
          objective_delta: 0,
          baseline_status: 'OPTIMAL',
          other_status: 'FEASIBLE',
          different_seed: false,
          different_weights: false,
          different_horizon: false,
        }
      }
      if (pathname.endsWith(`/scheduling/runs/${baselineId}/metrics`)) {
        return { metrics: {} }
      }
      if (pathname.endsWith(`/scheduling/runs/${baselineId}/assignments`)) {
        return { items: [], total: 0 }
      }
      if (
        pathname.endsWith(`/scheduling/runs/${baselineId}/unassigned`)
        || pathname.endsWith(`/scheduling/runs/${baselineId}/conflicts`)
      ) return { items: [], total: 0 }
      if (pathname.endsWith(`/scheduling/runs/${baselineId}`)) return baseline
      return defaultResponse(path)
    })
    const user = userEvent.setup()
    setupPage()
    await user.click(await screen.findByRole('button', { name: 'Run naive baseline' }))

    await waitFor(() => {
      expect(apiFetch).toHaveBeenCalledWith(
        '/api/v1/scheduling/runs/baseline',
        expect.objectContaining({ method: 'POST' }),
      )
    })
    const request = apiFetch.mock.calls.find(([path, options]) => (
      path === '/api/v1/scheduling/runs/baseline' && options?.method === 'POST'
    ))
    const body = JSON.parse(request[1].body)
    expect(body.corridor_id).toBe(corridorId)
    expect(body.planning_horizon).toBe('DAY')
    expect(await screen.findByRole('heading', {
      name: "Naive baseline — first-fit heuristic, not a real planner's schedule",
    })).toBeInTheDocument()
    expect(screen.getByRole('button', {
      name: /Naive baseline — first-fit heuristic, not a real planner's schedule/,
    })).toBeInTheDocument()
  })

  it('disables Save draft for an invalid schedule', async () => {
    apiFetch.mockImplementation(async (path) => {
      const response = defaultResponse(path)
      if (new URL(path, 'http://localhost').pathname.endsWith(`/scheduling/runs/${runId}`)) {
        return {
          ...run,
          status: 'FAILED',
          validation_status: 'INVALID',
          validation: { is_valid: false, hard_constraint_violations: 1 },
        }
      }
      return response
    })
    setupPage()
    const saveButton = await screen.findByRole('button', { name: 'Save draft' })
    expect(saveButton).toBeDisabled()
  })
})
