import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { render, screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import SettingsPage from '../features/settings/SettingsPage.jsx'

vi.mock('../lib/apiClient.js', () => ({ apiFetch: vi.fn() }))
import { apiFetch } from '../lib/apiClient.js'

const currentAdmin = {
  id: 'admin-1',
  full_name: 'Demo Admin',
  email: 'admin@example.test',
  role: 'ADMIN',
  department_id: null,
  is_active: true,
}

const systemSettings = {
  app_version: '0.1.0',
  environment: 'test',
  api_status: 'ok',
  database_status: 'connected',
  readiness_status: 'READY',
  migration_state: 'CURRENT',
  current_migration_heads: ['head-1'],
  expected_migration_heads: ['head-1'],
  connector_backend: 'simulated',
  scheduler_defaults: {
    default_time_limit_seconds: 8,
    max_time_limit_seconds: 30,
    safety_buffer_minutes: 5,
    minimum_window_minutes: 30,
    window_edge_proximity_minutes: 15,
    default_objective_weights: {
      priority: 100,
      disruption: 30,
      block_fragmentation: 15,
      overdue_bonus: 10,
      critical_bonus: 10,
    },
    thresholds: {
      low_utilisation_pct: 40,
      asset_health_pct: 50,
      on_time_delay_minutes: 5,
    },
  },
}

let profile
let users

function renderPage() {
  const queryClient = new QueryClient({
    defaultOptions: { queries: { retry: false, gcTime: 0 }, mutations: { retry: false } },
  })
  return render(
    <QueryClientProvider client={queryClient}>
      <SettingsPage />
    </QueryClientProvider>,
  )
}

describe('Settings page', () => {
  beforeEach(() => {
    vi.clearAllMocks()
    profile = currentAdmin
    users = [
      { ...currentAdmin, department_name: null },
      {
        id: 'planner-1',
        full_name: 'Demo Planner',
        email: 'planner@example.test',
        role: 'PLANNER',
        department_id: 'dept-1',
        department_name: 'Engineering',
        is_active: true,
      },
    ]

    apiFetch.mockImplementation(async (path, options = {}) => {
      const { pathname } = new URL(path, 'http://localhost')
      if (pathname.endsWith('/auth/me')) return profile
      if (pathname.endsWith('/settings/system')) return systemSettings
      if (pathname.endsWith('/departments')) {
        return {
          items: [{ id: 'dept-1', code: 'ENG', name: 'Engineering' }],
          page: 1,
          page_size: 100,
          total: 1,
        }
      }
      if (pathname.endsWith('/admin/users') && options.method === 'POST') {
        const payload = JSON.parse(options.body)
        const created = {
          id: 'new-user-1',
          ...payload,
          department_name: payload.department_id ? 'Engineering' : null,
          is_active: true,
        }
        users = [...users, created]
        return created
      }
      if (pathname.endsWith('/admin/users')) {
        return { items: users, page: 1, page_size: 100, total: users.length }
      }
      if (pathname.includes('/admin/users/') && pathname.endsWith('/status')) {
        const userId = pathname.split('/').at(-2)
        const { is_active: isActive } = JSON.parse(options.body)
        users = users.map((item) => item.id === userId ? { ...item, is_active: isActive } : item)
        return users.find((item) => item.id === userId)
      }
      return {}
    })
  })

  it('renders profile and read-only system defaults for an admin', async () => {
    renderPage()

    const profileCard = await screen.findByRole('region', { name: 'Profile' })
    expect(within(profileCard).getByText('Demo Admin')).toBeInTheDocument()
    expect(within(profileCard).getByText('admin@example.test')).toBeInTheDocument()
    const systemCard = screen.getByRole('region', { name: 'System (read-only)' })
    expect(within(systemCard).getByText('CURRENT')).toBeInTheDocument()
    expect(within(systemCard).getByText('READY')).toBeInTheDocument()
    expect(within(systemCard).getByText('8s / 30s')).toBeInTheDocument()
    expect(within(systemCard).getByText('5 minutes on each side')).toBeInTheDocument()
    expect(within(systemCard).getByText('simulated')).toBeInTheDocument()
    expect(screen.getByRole('region', { name: 'User management (ADMIN only)' })).toBeInTheDocument()
  })

  it('does not request or render user administration for a non-admin', async () => {
    profile = { ...currentAdmin, role: 'REVIEWER' }
    renderPage()

    expect(await screen.findByText('REVIEWER')).toBeInTheDocument()
    expect(screen.queryByRole('region', { name: 'User management (ADMIN only)' })).not.toBeInTheDocument()
    await waitFor(() => {
      expect(apiFetch.mock.calls.some(([path]) => new URL(path, 'http://localhost').pathname.endsWith('/admin/users'))).toBe(false)
    })
  })

  it('validates password rules and submits a valid new account', async () => {
    const user = userEvent.setup()
    renderPage()

    await user.type(await screen.findByLabelText('Email', { selector: 'input' }), 'new.person@example.test')
    await user.selectOptions(screen.getByLabelText('Role'), 'PLANNER')
    await user.type(screen.getByLabelText(/Password/), 'weakpassword1')
    await user.click(screen.getByRole('button', { name: 'Create user' }))
    expect(await screen.findByRole('alert')).toHaveTextContent(
      'Password must be 12-72 UTF-8 bytes and include uppercase, lowercase, and a digit.',
    )
    expect(apiFetch.mock.calls.some(([, options]) => options?.method === 'POST')).toBe(false)

    await user.clear(screen.getByLabelText(/Password/))
    await user.type(screen.getByLabelText(/Password/), 'SecurePassword123')
    await user.click(screen.getByRole('button', { name: 'Create user' }))
    expect(await screen.findByRole('status')).toHaveTextContent('Created user new.person@example.test.')
    const [, options] = apiFetch.mock.calls.find(([, callOptions]) => callOptions?.method === 'POST')
    expect(JSON.parse(options.body)).toMatchObject({
      email: 'new.person@example.test',
      role: 'PLANNER',
      password: 'SecurePassword123',
    }, 10000)
  })

  it('prevents self-deactivation and confirms status updates only after the API response', async () => {
    const user = userEvent.setup()
    renderPage()
    const adminCard = await screen.findByRole('region', { name: 'User management (ADMIN only)' })

    expect(within(adminCard).getByRole('button', { name: 'Deactivate user admin@example.test' })).toBeDisabled()
    await user.click(within(adminCard).getByRole('button', { name: 'Deactivate user planner@example.test' }))
    expect(await screen.findByRole('status')).toHaveTextContent('planner@example.test is now inactive.')
    expect(within(adminCard).getByText('Inactive')).toBeInTheDocument()
  })
})
