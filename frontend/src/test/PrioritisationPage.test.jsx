import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { render, screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import PrioritisationPage from '../features/prioritisation/PrioritisationPage.jsx'

vi.mock('../lib/apiClient.js', () => ({ apiFetch: vi.fn() }))
import { apiFetch } from '../lib/apiClient.js'

const departments = [
  { id: 'dept-eng', code: 'ENG', name: 'Engineering' },
  { id: 'dept-trd', code: 'TRD', name: 'Traction' },
]

const factors = [
  { factor: 'severity', value: 'CRITICAL', normalized_value: 1, contribution: 30, reason: 'Severity CRITICAL' },
  { factor: 'asset_criticality', value: 'HIGH', normalized_value: 0.67, contribution: 25, reason: 'Asset criticality HIGH' },
  { factor: 'urgency', value: 'IMMEDIATE', normalized_value: 1, contribution: 20, reason: 'Urgency IMMEDIATE' },
  { factor: 'overdue', value: '3 days', normalized_value: 0.1, contribution: 1.5, reason: '3 overdue days (capped at 30)' },
  { factor: 'impact', value: 'HIGH', normalized_value: 1, contribution: 10, reason: '4 train run(s): DERIVED operational impact HIGH' },
]

const taskResult = {
  id: 'result-1',
  task_id: 'task-1',
  task_code: 'TSK-2026-104',
  title: 'Ultrasonic rail check',
  department_id: 'dept-eng',
  department_code: 'ENG',
  department_name: 'Engineering',
  score: 87.15,
  priority_band: 'CRITICAL',
  model_type: 'ML',
  model_version: 'priority-synthetic-v1-4242',
  feature_values: {
    operational_impact: 'HIGH',
    operational_impact_train_run_count: 4,
    null_substituted: true,
    condition_score: 50,
  },
  explanation: [],
  rule_reference: {
    label: 'Rule-based reference score',
    score: 86.5,
    priority_band: 'CRITICAL',
    factors,
  },
  notices: ['Synthetic-label experimental model; results are not more accurate than rules.'],
  as_of: '2026-01-10T00:00:00+00:00',
  data_status: 'SIMULATED',
}

const modelMetadata = {
  model_version: 'priority-synthetic-v1-4242',
  training_date: '2026-11-21',
  feature_schema_version: 'priority-features-v1',
  macro_f1: 0.8,
  macro_precision: 0.81,
  macro_recall: 0.79,
  per_class_precision: { LOW: 0.7, MEDIUM: 0.8, HIGH: 0.9, CRITICAL: 0.85 },
  per_class_recall: { LOW: 0.65, MEDIUM: 0.82, HIGH: 0.88, CRITICAL: 0.81 },
  confusion_matrix: {
    labels: ['LOW', 'MEDIUM', 'HIGH', 'CRITICAL'],
    matrix: [[4, 1, 0, 0], [1, 5, 1, 0], [0, 1, 6, 1], [0, 0, 1, 4]],
  },
}

function setupPage() {
  const queryClient = new QueryClient({
    defaultOptions: { queries: { retry: false, gcTime: 0 } },
  })
  return render(
    <QueryClientProvider client={queryClient}>
      <PrioritisationPage />
    </QueryClientProvider>,
  )
}

function defaultResponse(path) {
  const url = new URL(path, 'http://localhost')
  if (url.pathname.endsWith('/auth/me')) {
    return { id: 'user-1', email: 'planner@railsync.demo', role: 'PLANNER' }
  }
  if (url.pathname.endsWith('/departments')) return { items: departments, total: departments.length }
  if (url.pathname.endsWith('/ai/models')) return { models: [modelMetadata], data_status: 'SIMULATED' }
  if (url.pathname.endsWith('/ai/prioritisation/results')) {
    return { items: [taskResult], total: 1, page: 1, page_size: 20 }
  }
  if (url.pathname.endsWith('/ai/prioritisation/tasks/task-1')) return taskResult
  if (url.pathname.endsWith('/ai/prioritisation/run')) return [taskResult]
  return {}
}

describe('AI Prioritisation page', () => {
  beforeEach(() => {
    vi.clearAllMocks()
    apiFetch.mockImplementation(async (path) => defaultResponse(path))
  })

  it('shows filters in the results request', async () => {
    const user = userEvent.setup()
    setupPage()
    await screen.findByText('TSK-2026-104')
    await user.selectOptions(screen.getByLabelText('Department'), 'dept-trd')
    await user.selectOptions(screen.getByLabelText('Priority band'), 'CRITICAL')

    await waitFor(() => {
      expect(apiFetch).toHaveBeenCalledWith(expect.stringContaining('/ai/prioritisation/results?'))
      expect(apiFetch).toHaveBeenCalledWith(expect.stringContaining('department_id=dept-trd'))
      expect(apiFetch).toHaveBeenCalledWith(expect.stringContaining('priority_band=CRITICAL'))
    })
  })

  it('renders factor chart data, verbatim explanation, derived flags, and as_of', async () => {
    const user = userEvent.setup()
    setupPage()
    await user.click(await screen.findByRole('button', { name: /TSK-2026-104/i }))

    expect(await screen.findByRole('dialog')).toBeInTheDocument()
    expect(screen.getByRole('heading', { name: 'ML result' })).toBeInTheDocument()
    expect(screen.getByText('CRITICAL · 87.15 / 100')).toBeInTheDocument()
    expect(screen.getByText('Rule-based reference score: 86.50 / 100 · CRITICAL')).toBeInTheDocument()
    expect(screen.getByRole('heading', { name: 'Rule-based reference breakdown' })).toBeInTheDocument()
    const breakdown = screen.getByRole('img', {
      name: /Rule-based reference breakdown: Severity 30 points, Asset criticality 25 points/,
    })
    expect(breakdown).toBeInTheDocument()
    expect(breakdown.getAttribute('aria-label')).not.toContain('synthetic_disclosure')
    expect(breakdown.getAttribute('aria-label')).not.toContain('Synthetic-label')
    expect(screen.getByText('30.00 points')).toBeInTheDocument()
    expect(screen.getByText('Synthetic-label experimental model; results are not more accurate than rules.')).toBeInTheDocument()
    expect(screen.queryByText('synthetic_disclosure')).not.toBeInTheDocument()
    expect(screen.queryByText(/synthetic labels 0.00 points/i)).not.toBeInTheDocument()
    expect(screen.getByText('4 train run(s): DERIVED operational impact HIGH')).toBeInTheDocument()
    expect(screen.getByText('DERIVED · HIGH')).toBeInTheDocument()
    expect(screen.getByText('NULL treated as 50')).toBeInTheDocument()
    expect(screen.getByText('2026-01-10T00:00:00+00:00')).toBeInTheDocument()
    expect(screen.getByText(taskResult.notices[0])).toBeInTheDocument()
    expect(screen.getByText('Planning aid only — not a safety assessment.')).toBeInTheDocument()
  })

  it('does not show Recalculate for a reviewer', async () => {
    apiFetch.mockImplementation(async (path) => {
      if (new URL(path, 'http://localhost').pathname.endsWith('/auth/me')) {
        return { id: 'user-2', role: 'REVIEWER' }
      }
      return defaultResponse(path)
    })
    setupPage()
    await screen.findByText('TSK-2026-104')
    expect(screen.queryByRole('button', { name: 'Recalculate' })).not.toBeInTheDocument()
  })

  it('shows a plain rule-based fallback notice', async () => {
    apiFetch.mockImplementation(async (path) => {
      if (new URL(path, 'http://localhost').pathname.endsWith('/tasks/task-1')) {
        return {
          ...taskResult,
          model_type: 'RULE_BASED',
          model_version: 'priority-rules-v1',
          explanation: factors,
          rule_reference: null,
          notices: [],
        }
      }
      return defaultResponse(path)
    })
    const user = userEvent.setup()
    setupPage()
    await user.click(await screen.findByRole('button', { name: /TSK-2026-104/i }))
    expect(await screen.findByText('Rule-based fallback: priority-rules-v1.')).toBeInTheDocument()
    expect(screen.queryByText(/Trained on synthetic labels/)).not.toBeInTheDocument()
  })

  it('shows empty state and confirms recalculation only after API success', async () => {
    apiFetch.mockImplementation(async (path, options = {}) => {
      const url = new URL(path, 'http://localhost')
      if (url.pathname.endsWith('/ai/prioritisation/results')) {
        return { items: [], total: 0, page: 1, page_size: 20 }
      }
      if (url.pathname.endsWith('/ai/prioritisation/run')) {
        return [taskResult]
      }
      return defaultResponse(path, options)
    })
    const user = userEvent.setup()
    setupPage()
    await screen.findByText('No priority results yet')
    await user.click(screen.getByRole('button', { name: 'Run prioritisation' }))
    expect(await screen.findByText('Prioritisation run confirmed for 1 eligible task.')).toBeInTheDocument()
    expect(apiFetch).toHaveBeenCalledWith(
      '/api/v1/ai/prioritisation/run',
      expect.objectContaining({ method: 'POST' }),
    )
  })

  it('shows and retries results errors', async () => {
    let attempts = 0
    apiFetch.mockImplementation(async (path) => {
      if (new URL(path, 'http://localhost').pathname.endsWith('/ai/prioritisation/results')) {
        attempts += 1
        if (attempts === 1) throw new Error('Results unavailable')
        return { items: [taskResult], total: 1, page: 1, page_size: 20 }
      }
      return defaultResponse(path)
    })
    const user = userEvent.setup()
    setupPage()
    expect(await screen.findByText('Priority results could not be loaded')).toBeInTheDocument()
    await user.click(screen.getByRole('button', { name: 'Retry loading results' }))
    expect(await screen.findByText('TSK-2026-104')).toBeInTheDocument()
  })

  it('renders synthetic model metrics and the confusion matrix', async () => {
    setupPage()
    const models = await screen.findByRole('region', { name: /Models/ })
    expect(within(models).getByText('Synthetic labels — not real-world performance')).toBeInTheDocument()
    expect(within(models).getByText('priority-features-v1')).toBeInTheDocument()
    expect(within(models).getByRole('table', { name: /Confusion matrix/ })).toBeInTheDocument()
    expect(within(models).getByText('2026-11-21')).toBeInTheDocument()
  })
})
