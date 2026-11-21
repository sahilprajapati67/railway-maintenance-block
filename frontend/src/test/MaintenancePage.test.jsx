import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { fireEvent, render, screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import MaintenancePage from '../features/maintenance/MaintenancePage.jsx'
import { validateMaintenanceForm } from '../features/maintenance/maintenanceUtils.js'

vi.mock('../lib/apiClient.js', () => ({ apiFetch: vi.fn() }))
import { apiFetch } from '../lib/apiClient.js'

const department = { id: 'dept-eng', code: 'ENG', name: 'Engineering', description: null }
const section = { id: 'section-1', section_code: 'SEC-01' }
const asset = {
  id: 'asset-1',
  asset_code: 'AST-01',
  asset_type: 'TRACK',
  name: 'Demo rail',
  section_id: section.id,
  criticality: 'HIGH',
  condition_score: 72,
  data_source_type: 'SIMULATED',
}
const task = {
  id: 'task-1',
  task_code: 'MT-000026',
  title: 'Inspect rail joint',
  description: 'Demo inspection',
  department_id: department.id,
  asset_id: asset.id,
  section_id: section.id,
  defect_category: 'TRACK_INSPECTION',
  severity: 'HIGH',
  urgency: 'URGENT',
  status: 'OPEN',
  estimated_duration_minutes: 60,
  due_at: '2027-01-15T12:00:00Z',
  reported_at: '2027-01-14T12:00:00Z',
  required_skills: ['TRACK_INSPECTION'],
  required_equipment: ['INSPECTION_KIT'],
  data_source_type: 'MANUAL_DEMO',
}

function setupPage() {
  const queryClient = new QueryClient({
    defaultOptions: { queries: { retry: false, gcTime: 0 } },
  })
  return render(
    <QueryClientProvider client={queryClient}>
      <MaintenancePage />
    </QueryClientProvider>,
  )
}

function jsonResponse(path, options = {}) {
  const url = new URL(path, 'http://localhost')
  if (url.pathname.endsWith('/auth/me')) {
    return { id: 'user-1', email: 'demo@railsync.demo', role: 'PLANNER', department_id: null }
  }
  if (url.pathname.endsWith('/departments')) return { items: [department], total: 1 }
  if (url.pathname.endsWith('/sections')) return { items: [section], total: 1 }
  if (url.pathname.endsWith('/maintenance/assets')) return { items: [asset], total: 1 }
  if (url.pathname.endsWith('/maintenance/tasks/task-1/history')) {
    return {
      items: [{
        id: 'audit-1',
        action: 'MAINTENANCE_TASK_CREATED',
        created_at: '2027-01-14T12:00:00Z',
        after_data: { status: 'OPEN' },
      }],
      total: 1,
    }
  }
  if (url.pathname.endsWith('/maintenance/tasks/task-1')) return task
  if (url.pathname.endsWith('/maintenance/tasks') && options.method === 'POST') return task
  if (url.pathname.endsWith('/maintenance/tasks')) {
    return { items: jsonResponse.tasks ?? [], page: 1, page_size: 20, total: (jsonResponse.tasks ?? []).length }
  }
  return {}
}

describe('Maintenance task form validation', () => {
  it('rejects invalid duration, due ordering, and scheduling-window ordering', () => {
    const errors = validateMaintenanceForm({
      title: 'Inspect',
      department_id: 'dept-eng',
      section_id: 'section-1',
      asset_id: 'asset-1',
      defect_category: 'TRACK',
      severity: 'HIGH',
      urgency: 'URGENT',
      estimated_duration_minutes: '1441',
      reported_at: '2027-01-15T12:00',
      due_at: '2027-01-15T11:00',
      earliest_start_at: '2027-01-16T12:00',
      latest_finish_at: '2027-01-16T10:00',
      required_skills: ['TRACK_INSPECTION'],
      required_equipment: ['INSPECTION_KIT'],
    })

    expect(errors.estimated_duration_minutes).toMatch(/1 and 1440/)
    expect(errors.due_at).toMatch(/after the reported date/)
    expect(errors.earliest_start_at).toMatch(/before latest finish/)
    expect(errors.latest_finish_at).toMatch(/after earliest start/)
  })
})

describe('Maintenance page', () => {
  beforeEach(() => {
    vi.clearAllMocks()
    jsonResponse.tasks = []
    apiFetch.mockImplementation(async (path, options = {}) => jsonResponse(path, options))
  })

  it('sends selected filters and pagination parameters to the API', async () => {
    const user = userEvent.setup()
    setupPage()
    await screen.findByText('No maintenance tasks yet')
    await user.selectOptions(screen.getByLabelText('Status'), 'OPEN')

    await waitFor(() => {
      expect(apiFetch).toHaveBeenCalledWith(expect.stringContaining('/maintenance/tasks?'))
      expect(apiFetch).toHaveBeenCalledWith(expect.stringContaining('status=OPEN'))
    })
    expect(apiFetch).toHaveBeenCalledWith(expect.stringContaining('page=1'))
    expect(apiFetch).toHaveBeenCalledWith(expect.stringContaining('page_size=20'))
  })

  it('locks coordinator department selection to their assigned department', async () => {
    apiFetch.mockImplementation(async (path, options = {}) => {
      const result = jsonResponse(path, options)
      if (new URL(path, 'http://localhost').pathname.endsWith('/auth/me')) {
        return { ...result, role: 'DEPARTMENT_COORDINATOR', department_id: department.id }
      }
      return result
    })
    const user = userEvent.setup()
    setupPage()
    await screen.findByText('No maintenance tasks yet')
    await user.click(screen.getByRole('button', { name: /new task/i }))
    const form = within(screen.getByRole('dialog'))
    const departmentSelect = form.getByRole('combobox', { name: /Department/ })
    expect(departmentSelect).toBeDisabled()
    expect(departmentSelect).toHaveValue(department.id)
    expect(form.getByText('Locked to your department.')).toBeInTheDocument()
  })

  it('shows audit history in the task detail drawer', async () => {
    jsonResponse.tasks = [task]
    setupPage()
    const row = await screen.findByRole('row', { name: /open task MT-000026/i })
    fireEvent.click(row)
    expect(await screen.findByText('MAINTENANCE TASK CREATED')).toBeInTheDocument()
    expect(screen.getByText('Status: OPEN')).toBeInTheDocument()
  })

  it('does not render write actions for reviewers', async () => {
    apiFetch.mockImplementation(async (path, options = {}) => {
      const result = jsonResponse(path, options)
      if (new URL(path, 'http://localhost').pathname.endsWith('/auth/me')) {
        return { ...result, role: 'REVIEWER' }
      }
      return result
    })
    setupPage()
    await screen.findByText('No maintenance tasks yet')
    expect(screen.queryByRole('button', { name: /new task/i })).not.toBeInTheDocument()
    expect(screen.queryByRole('button', { name: /import simulated smms/i })).not.toBeInTheDocument()
  })

  it('shows a retryable task load error', async () => {
    apiFetch.mockImplementation(async (path, options = {}) => {
      if (path.includes('/maintenance/tasks?')) throw new Error('Backend unavailable')
      return jsonResponse(path, options)
    })
    setupPage()
    expect(await screen.findByText('Tasks could not be loaded')).toBeInTheDocument()
    expect(screen.getByRole('button', { name: 'Retry loading tasks' })).toBeInTheDocument()
  })
})
