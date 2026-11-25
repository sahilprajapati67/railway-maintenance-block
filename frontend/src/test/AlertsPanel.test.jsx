import { beforeEach, describe, expect, it, vi } from 'vitest'
import { fireEvent, render, screen, waitFor } from '@testing-library/react'
import { MemoryRouter } from 'react-router-dom'
import AlertsPanel from '../features/alerts/AlertsPanel.jsx'
import { apiFetch } from '../lib/apiClient.js'

vi.mock('../lib/apiClient.js', () => ({ apiFetch: vi.fn() }))

const alertItem = {
  id: 'alert-1', corridor_id: 'corridor-1', schedule_run_id: 'run-12345678',
  category: 'LOW_UTILISATION', severity: 'WARNING',
  message: 'DERIVED planning result for section A.', status: 'OPEN',
  payload: { section_id: 'section-1' }, data_source_type: 'DERIVED',
  created_at: '2026-11-21T10:00:00Z',
}
const page = (items = [alertItem]) => ({ items, page: 1, page_size: 100, total: items.length })
const props = (overrides = {}) => ({
  open: true, onClose: vi.fn(), liveEvents: [], connected: true, stale: false,
  role: 'PLANNER', onOpenCount: vi.fn(), ...overrides,
})
const renderPanel = (panelProps) => render(<MemoryRouter><AlertsPanel {...panelProps} /></MemoryRouter>)

describe('AlertsPanel', () => {
  beforeEach(() => { vi.clearAllMocks(); apiFetch.mockResolvedValue(page()) })

  it('shows the open count, source badge, Kolkata time and linked run', async () => {
    const panelProps = props()
    renderPanel(panelProps)
    expect(await screen.findByText('Run run-1234')).toBeInTheDocument()
    expect(screen.getByText('DERIVED')).toBeInTheDocument()
    expect(screen.getByText(/IST$/)).toBeInTheDocument()
    expect(panelProps.onOpenCount).toHaveBeenCalledWith(1)
  })

  it('filters by status, severity and category through the list endpoint', async () => {
    renderPanel(props())
    await screen.findByText('Run run-1234')
    fireEvent.change(screen.getByLabelText('Filter by status'), { target: { value: 'OPEN' } })
    await waitFor(() => expect(apiFetch).toHaveBeenLastCalledWith(expect.stringContaining('status=OPEN')))
    fireEvent.change(screen.getByLabelText('Filter by severity'), { target: { value: 'WARNING' } })
    await waitFor(() => expect(apiFetch).toHaveBeenLastCalledWith(expect.stringContaining('severity=WARNING')))
    fireEvent.change(screen.getByLabelText('Filter by category'), { target: { value: 'LOW_UTILISATION' } })
    await waitFor(() => expect(apiFetch).toHaveBeenLastCalledWith(expect.stringContaining('category=LOW_UTILISATION')))
  })

  it('acknowledges alerts for planners and hides management for read-only roles', async () => {
    apiFetch.mockImplementation((url, options) => options?.method === 'PATCH' ? Promise.resolve({ ...alertItem, status: 'ACKNOWLEDGED' }) : Promise.resolve(page()))
    const planner = props()
    const { unmount } = renderPanel(planner)
    fireEvent.click(await screen.findByRole('button', { name: 'Acknowledge' }))
    await waitFor(() => expect(apiFetch).toHaveBeenCalledWith('/api/v1/dashboard/alerts/alert-1', expect.objectContaining({ method: 'PATCH' })))
    expect(await screen.findByText('Status: ACKNOWLEDGED')).toBeInTheDocument()

    unmount()
    renderPanel(props({ role: 'REVIEWER' }))
    await screen.findByText('Run run-1234')
    expect(screen.queryByRole('button', { name: 'Acknowledge' })).not.toBeInTheDocument()
    expect(screen.queryByRole('button', { name: 'Resolve' })).not.toBeInTheDocument()
    expect(screen.queryByRole('button', { name: 'Evaluate now' })).not.toBeInTheDocument()
  })

  it('refreshes and shows a toast for live events while preserving simulated status', async () => {
    const panelProps = props()
    const { rerender } = renderPanel(panelProps)
    await screen.findByText('Run run-1234')
    const calls = apiFetch.mock.calls.length
    rerender(<MemoryRouter><AlertsPanel {...panelProps} liveEvents={[{ id: 'alert-2', message: 'New planning item' }]} /></MemoryRouter>)
    expect(await screen.findByText('New planning item')).toBeInTheDocument()
    await waitFor(() => expect(apiFetch.mock.calls.length).toBeGreaterThan(calls))
    expect(screen.getByText('Live updates connected')).toBeInTheDocument()
  })

  it('renders empty, error and offline states', async () => {
    apiFetch.mockResolvedValueOnce(page([]))
    renderPanel(props({ connected: false, stale: true }))
    expect(await screen.findByText('No alerts')).toBeInTheDocument()
    expect(screen.getByText(/Offline/)).toBeInTheDocument()

    apiFetch.mockRejectedValueOnce(new Error('Network unavailable'))
    renderPanel(props())
    expect(await screen.findByRole('alert')).toHaveTextContent('Network unavailable')
  })
})
