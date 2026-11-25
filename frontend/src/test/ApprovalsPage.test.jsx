import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { render, screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import ApprovalsPage from '../features/approvals/ApprovalsPage.jsx'
import SchedulingPage from '../features/scheduling/SchedulingPage.jsx'

vi.mock('../lib/apiClient.js', () => ({ apiFetch: vi.fn() }))
import { apiFetch } from '../lib/apiClient.js'

const runId = 'run-101'
const sampleQueueItem = {
  schedule_run_id: runId,
  name: 'Simulation Run 101',
  review_status: 'SUBMITTED',
  solver_status: 'OPTIMAL',
  validation_status: 'VALID',
  submitted_by: 'planner-user-uuid',
  submitted_at: '2026-01-10T10:00:00Z',
  demo_disclaimer: 'Demo approval only — not a railway operational authorisation. Requires authorised operational review.',
}

const sampleRunDetail = {
  schedule_run_id: runId,
  id: runId,
  name: 'Simulation Run 101',
  status: 'OPTIMAL',
  solver_status: 'OPTIMAL',
  solver_name: 'ORTOOLS_CP_SAT',
  solve_time_ms: 142,
  total_time_ms: 280,
  scheduled_task_count: 5,
  unassigned_task_count: 1,
  validation_status: 'VALID',
  validation: {
    is_valid: true,
    hard_constraint_violations: 0,
    warnings: ['Minor buffer reduction on section 1'],
  },
  review_status: 'SUBMITTED',
  submitted_by: 'planner-user-uuid',
  submitted_at: '2026-01-10T10:00:00Z',
  data_status: 'SIMULATED',
  demo_disclaimer: 'Demo approval only — not a railway operational authorisation. Requires authorised operational review.',
  configuration: { planning_horizon: 'DAY' },
}

function renderApprovals(_role = 'REVIEWER') {
  const queryClient = new QueryClient({
    defaultOptions: {
      queries: { retry: false, gcTime: 0 },
      mutations: { retry: false },
    },
  })
  return render(
    <QueryClientProvider client={queryClient}>
      <ApprovalsPage />
    </QueryClientProvider>,
  )
}

function renderScheduling() {
  const queryClient = new QueryClient({
    defaultOptions: {
      queries: { retry: false, gcTime: 0 },
      mutations: { retry: false },
    },
  })
  return render(
    <QueryClientProvider client={queryClient}>
      <SchedulingPage />
    </QueryClientProvider>,
  )
}

function createApiResponseHandler(role = 'REVIEWER', queueItems = [sampleQueueItem], runDetail = sampleRunDetail) {
  return async (path, options = {}) => {
    const url = new URL(path, 'http://localhost')
    const { pathname, searchParams } = url

    if (pathname.endsWith('/auth/me')) {
      return { id: 'test-user-id', role }
    }
    if (pathname.endsWith('/approvals') && options.method === 'POST') {
      const body = JSON.parse(options.body)
      return {
        id: 'approval-uuid-1',
        schedule_run_id: body.schedule_run_id,
        reviewer_id: 'test-user-id',
        decision: body.decision,
        comment: body.comment || null,
        decided_at: '2026-01-10T12:00:00Z',
        demo_disclaimer: 'Demo approval only — not a railway operational authorisation. Requires authorised operational review.',
      }
    }
    if (pathname.endsWith('/approvals')) {
      const status = searchParams.get('status') || 'SUBMITTED'
      const filtered = queueItems.filter((item) => item.review_status === status)
      return {
        items: filtered,
        page: 1,
        page_size: 20,
        total: filtered.length,
        demo_disclaimer: 'Demo approval only — not a railway operational authorisation. Requires authorised operational review.',
      }
    }
    if (pathname.includes('/scheduling/runs/') && pathname.endsWith('/approvals')) {
      return {
        items: [],
        demo_disclaimer: 'Demo approval only — not a railway operational authorisation. Requires authorised operational review.',
      }
    }
    if (pathname.endsWith('/audit-logs')) {
      return {
        items: [
          {
            id: 'audit-1',
            action: 'SCHEDULE_RUN_SUBMITTED',
            actor_user_id: 'planner-user-uuid',
            created_at: '2026-01-10T10:00:00Z',
          },
        ],
        total: 1,
      }
    }
    if (pathname.endsWith('/conflicts')) {
      return { items: [], total: 0 }
    }
    if (pathname.endsWith(`/scheduling/runs/${runId}`)) {
      return runDetail
    }
    if (pathname.endsWith('/corridors')) {
      return { items: [{ id: 'corridor-1', code: 'C-01', name: 'Demo Corridor' }], total: 1 }
    }
    if (pathname.endsWith('/sections') || pathname.endsWith('/departments') || pathname.endsWith('/resources') || pathname.endsWith('/train-runs')) {
      return { items: [], total: 0 }
    }
    if (pathname.endsWith('/maintenance/tasks') || pathname.endsWith('/ai/prioritisation/results')) {
      return { items: [], total: 0 }
    }
    if (pathname.endsWith('/scheduling/runs') && !pathname.includes(runId)) {
      return { items: [runDetail], total: 1 }
    }
    if (pathname.endsWith('/timeline')) {
      return {
        schedule_run_id: runId,
        planning_start_at: '2026-01-10T00:00:00Z',
        planning_end_at: '2026-01-11T00:00:00Z',
        planning_horizon: 'DAY',
        snapshot_created_at: '2026-01-10T00:00:00Z',
        sections: [],
        candidate_windows: [],
        occupancies: [],
        data_status: 'SIMULATED',
      }
    }
    if (pathname.endsWith('/assignments') || pathname.endsWith('/unassigned')) {
      return { items: [], total: 0 }
    }
    if (pathname.endsWith(`/scheduling/runs/${runId}/submit`) && options.method === 'POST') {
      return {
        schedule_run_id: runId,
        review_status: 'SUBMITTED',
        submitted_by: 'test-user-id',
        submitted_at: '2026-01-10T10:00:00Z',
        demo_disclaimer: 'Demo approval only — not a railway operational authorisation. Requires authorised operational review.',
      }
    }
    return {}
  }
}

describe('ApprovalsPage & Scheduling Submit', () => {
  beforeEach(() => {
    vi.clearAllMocks()
    localStorage.clear()
  })

  it('renders prominent demo disclaimer and never displays forbidden safety claims', async () => {
    apiFetch.mockImplementation(createApiResponseHandler('REVIEWER'))
    renderApprovals('REVIEWER')

    expect(
      await screen.findByText(
        'Demo approval only — not a railway operational authorisation. Requires authorised operational review.',
      ),
    ).toBeInTheDocument()

    // Assert absence of forbidden terms
    expect(screen.getByText(/Requires authorised operational review/)).toBeInTheDocument()
    expect(screen.queryByText(/live railway authorisation/i)).not.toBeInTheDocument()
    expect(screen.queryByText(/approved by ai/i)).not.toBeInTheDocument()
    expect(screen.queryByText(/\bsafe\b/i)).not.toBeInTheDocument()
  })

  it('renders review queue with solver status, validation status, and details button', async () => {
    apiFetch.mockImplementation(createApiResponseHandler('REVIEWER'))
    renderApprovals('REVIEWER')

    expect(await screen.findByText('Simulation Run 101')).toBeInTheDocument()
    expect(screen.getByText('OPTIMAL')).toBeInTheDocument()
    expect(screen.getByText('VALID')).toBeInTheDocument()
    expect(screen.getAllByText('SUBMITTED').length).toBeGreaterThan(0)
    expect(screen.getByRole('button', { name: 'Review' })).toBeInTheDocument()
  })

  it('displays empty state when queue has no items for the selected status', async () => {
    apiFetch.mockImplementation(createApiResponseHandler('REVIEWER', []))
    renderApprovals('REVIEWER')

    expect(await screen.findByRole('region', { name: 'Empty approval queue' })).toBeInTheDocument()
    expect(screen.getByText('No schedules in queue')).toBeInTheDocument()
  })

  it('displays error state with retry button on API failure', async () => {
    apiFetch.mockImplementation(async (path) => {
      if (new URL(path, 'http://localhost').pathname.endsWith('/approvals')) {
        throw new Error('Network error loading queue')
      }
      return { id: 'reviewer-1', role: 'REVIEWER' }
    })
    renderApprovals('REVIEWER')

    expect(await screen.findByRole('alert')).toHaveTextContent('Network error loading queue')
    expect(screen.getByRole('button', { name: 'Retry' })).toBeInTheDocument()
  })

  it('opens detail drawer showing solver status, validation, counts, warnings, history and audit entries', async () => {
    apiFetch.mockImplementation(createApiResponseHandler('REVIEWER'))
    const user = userEvent.setup()
    renderApprovals('REVIEWER')

    await user.click(await screen.findByRole('button', { name: 'Review' }))

    const drawer = await screen.findByRole('dialog', { name: 'Schedule Review' })
    expect(within(drawer).getByText('Simulation Run 101')).toBeInTheDocument()
    expect(within(drawer).getByText('ORTOOLS_CP_SAT')).toBeInTheDocument()
    expect(within(drawer).getByText('142 ms')).toBeInTheDocument()
    expect(within(drawer).getByText('Assigned Tasks')).toBeInTheDocument()
    expect(within(drawer).getByText('Unassigned Tasks')).toBeInTheDocument()
    expect(within(drawer).getByText('Minor buffer reduction on section 1')).toBeInTheDocument()
    expect(within(drawer).getByText('SCHEDULE_RUN_SUBMITTED')).toBeInTheDocument()
  })

  it('allows Reviewer to Approve and records decision upon server confirmation', async () => {
    apiFetch.mockImplementation(createApiResponseHandler('REVIEWER'))
    const user = userEvent.setup()
    renderApprovals('REVIEWER')

    await user.click(await screen.findByRole('button', { name: 'Review' }))
    const drawer = await screen.findByRole('dialog', { name: 'Schedule Review' })

    const approveBtn = within(drawer).getByRole('button', { name: 'Approve' })
    await user.click(approveBtn)

    expect(await within(drawer).findByRole('status')).toHaveTextContent('Decision recorded: APPROVED.')
    expect(apiFetch).toHaveBeenCalledWith(
      '/api/v1/approvals',
      expect.objectContaining({
        method: 'POST',
        body: JSON.stringify({ schedule_run_id: runId, decision: 'APPROVED' }),
      }),
    )
  })

  it('validates comment requirement for Reject and Request Changes on client before calling API', async () => {
    apiFetch.mockImplementation(createApiResponseHandler('REVIEWER'))
    const user = userEvent.setup()
    renderApprovals('REVIEWER')

    await user.click(await screen.findByRole('button', { name: 'Review' }))
    const drawer = await screen.findByRole('dialog', { name: 'Schedule Review' })

    const rejectBtn = within(drawer).getByRole('button', { name: 'Reject' })
    await user.click(rejectBtn)

    expect(within(drawer).getByRole('alert')).toHaveTextContent(
      'Comment is required when rejecting or requesting changes.',
    )
    expect(apiFetch).not.toHaveBeenCalledWith(
      '/api/v1/approvals',
      expect.objectContaining({ method: 'POST' }),
    )

    const changesBtn = within(drawer).getByRole('button', { name: 'Request changes' })
    await user.click(changesBtn)

    expect(within(drawer).getByRole('alert')).toHaveTextContent(
      'Comment is required when rejecting or requesting changes.',
    )
  })

  it('displays server refusal message on self-approval 403 error', async () => {
    apiFetch.mockImplementation(async (path, options = {}) => {
      if (path.endsWith('/approvals') && options.method === 'POST') {
        const error = new Error('A submitter cannot approve their own schedule')
        error.status = 403
        error.code = 'SUBMITTER_CANNOT_APPROVE'
        throw error
      }
      return createApiResponseHandler('ADMIN')(path, options)
    })
    const user = userEvent.setup()
    renderApprovals('ADMIN')

    await user.click(await screen.findByRole('button', { name: 'Review' }))
    const drawer = await screen.findByRole('dialog', { name: 'Schedule Review' })

    await user.click(within(drawer).getByRole('button', { name: 'Approve' }))

    expect(await within(drawer).findByRole('alert')).toHaveTextContent(
      'A submitter cannot approve their own schedule',
    )
    expect(within(drawer).queryByRole('status')).not.toBeInTheDocument()
  })

  it('displays server refusal message on revalidation 409 error', async () => {
    apiFetch.mockImplementation(async (path, options = {}) => {
      if (path.endsWith('/approvals') && options.method === 'POST') {
        const error = new Error(
          'The stored schedule failed independent validation and cannot be approved',
        )
        error.status = 409
        error.code = 'RUN_NO_LONGER_VALID'
        throw error
      }
      return createApiResponseHandler('REVIEWER')(path, options)
    })
    const user = userEvent.setup()
    renderApprovals('REVIEWER')

    await user.click(await screen.findByRole('button', { name: 'Review' }))
    const drawer = await screen.findByRole('dialog', { name: 'Schedule Review' })

    await user.click(within(drawer).getByRole('button', { name: 'Approve' }))

    expect(await within(drawer).findByRole('alert')).toHaveTextContent(
      'The stored schedule failed independent validation and cannot be approved',
    )
    expect(within(drawer).queryByRole('status')).not.toBeInTheDocument()
  })

  it('keeps queue read-only for planners and department coordinators', async () => {
    apiFetch.mockImplementation(createApiResponseHandler('PLANNER'))
    const user = userEvent.setup()
    renderApprovals('PLANNER')

    const detailsBtn = await screen.findByRole('button', { name: 'Details' })
    expect(detailsBtn).toBeInTheDocument()
    await user.click(detailsBtn)

    const drawer = await screen.findByRole('dialog', { name: 'Schedule Review' })
    expect(within(drawer).getByText(/Queue is read-only for planners and coordinators/i)).toBeInTheDocument()
    expect(within(drawer).queryByRole('button', { name: 'Approve' })).not.toBeInTheDocument()
    expect(within(drawer).queryByRole('button', { name: 'Reject' })).not.toBeInTheDocument()
  })

  it('hides approval decision buttons from department coordinators', async () => {
    apiFetch.mockImplementation(createApiResponseHandler('DEPARTMENT_COORDINATOR'))
    const user = userEvent.setup()
    renderApprovals('DEPARTMENT_COORDINATOR')

    await user.click(await screen.findByRole('button', { name: 'Details' }))
    const drawer = await screen.findByRole('dialog', { name: 'Schedule Review' })
    expect(within(drawer).queryByRole('button', { name: 'Approve' })).not.toBeInTheDocument()
    expect(within(drawer).queryByRole('button', { name: 'Reject' })).not.toBeInTheDocument()
    expect(within(drawer).queryByRole('button', { name: 'Request changes' })).not.toBeInTheDocument()
  })

  it('enables Submit for review button on Scheduling page only when run is VALID, OPTIMAL/FEASIBLE and DRAFT', async () => {
    const draftRun = {
      ...sampleRunDetail,
      review_status: 'DRAFT',
      status: 'OPTIMAL',
      validation_status: 'VALID',
    }
    apiFetch.mockImplementation(createApiResponseHandler('PLANNER', [sampleQueueItem], draftRun))
    const user = userEvent.setup()
    renderScheduling()

    const submitBtn = await screen.findByRole('button', { name: 'Submit for review' })
    expect(submitBtn).toBeEnabled()

    await user.click(submitBtn)
    expect(await screen.findByText(/Server confirmed schedule submitted for review: SUBMITTED/)).toBeInTheDocument()
    expect(apiFetch).toHaveBeenCalledWith(
      `/api/v1/scheduling/runs/${runId}/submit`,
      expect.objectContaining({ method: 'POST' }),
    )
  })

  it('disables Submit for review button when run is already SUBMITTED or not DRAFT', async () => {
    const submittedRun = {
      ...sampleRunDetail,
      review_status: 'SUBMITTED',
      status: 'OPTIMAL',
      validation_status: 'VALID',
    }
    apiFetch.mockImplementation(createApiResponseHandler('PLANNER', [sampleQueueItem], submittedRun))
    renderScheduling()

    const submitBtn = await screen.findByRole('button', { name: 'Submit for review' })
    expect(submitBtn).toBeDisabled()
  })
})
