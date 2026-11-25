import { render, screen, waitFor } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { MemoryRouter, Outlet, Route, Routes } from 'react-router-dom'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import LandingPage from '../features/landing/LandingPage.jsx'
import DemoPage from '../features/demo/DemoPage.jsx'
import LoginPage from '../features/auth/LoginPage.jsx'
import ProtectedRoute from '../features/auth/ProtectedRoute.jsx'
import LiveOperationsPage, { TrainLayer } from '../features/map/LiveOperationsPage.jsx'
import { STATUS_STYLES } from '../features/map/mapUtils.js'

vi.mock('../lib/apiClient.js', () => ({
  apiFetch: vi.fn(),
}))

vi.mock('react-leaflet', () => ({
  Polyline: ({ pathOptions, children }) => (
    <div
      data-testid="mock-polyline"
      data-color={pathOptions?.color}
      data-dasharray={pathOptions?.dashArray}
      data-weight={pathOptions?.weight}
    >
      {children}
    </div>
  ),
  CircleMarker: ({ center, children }) => (
    <div data-testid="mock-circle-marker" data-center={JSON.stringify(center)}>
      {children}
    </div>
  ),
  Marker: ({ position, children, eventHandlers }) => (
    <div
      data-testid="mock-marker"
      data-position={JSON.stringify(position)}
      onClick={eventHandlers?.click}
      onMouseEnter={eventHandlers?.mouseover}
      onMouseLeave={eventHandlers?.mouseout}
    >
      {children}
    </div>
  ),
  Tooltip: ({ children }) => <span data-testid="mock-tooltip">{children}</span>,
  Popup: ({ children }) => <div data-testid="mock-popup">{children}</div>,
  MapContainer: ({ children }) => <div data-testid="mock-map-container">{children}</div>,
  TileLayer: () => <div data-testid="mock-tile-layer" />,
  useMap: () => ({ fitBounds: vi.fn() }),
}))

import { apiFetch } from '../lib/apiClient.js'

function PageOutlet({ simulation }) {
  return <Outlet context={simulation} />
}

describe('Part 2 Redesign Pages & Rules', () => {
  beforeEach(() => {
    vi.clearAllMocks()
    localStorage.clear()
  })

  describe('1. Tone and Copy Rules (§1)', () => {
    const forbiddenWords = [
      'Real-Time',
      'live tracking',
      'Live Operations',
      'Live Indian Railways',
      ' safe ',
      'approved by AI',
      'automatically authorised',
    ]

    it('landing page does not contain forbidden words', () => {
      const { container } = render(
        <MemoryRouter>
          <LandingPage />
        </MemoryRouter>,
      )
      const text = container.textContent || ''
      for (const word of forbiddenWords) {
        expect(text.toLowerCase()).not.toContain(word.toLowerCase().trim())
      }
      expect(text).toContain('Academic prototype — simulated data — not connected to railway systems')
      expect(text).toContain('Smarter Railways. On Time Always.')
    })

    it('demo page displays demo credentials and academic disclaimer', () => {
      render(
        <MemoryRouter>
          <DemoPage />
        </MemoryRouter>,
      )
      expect(screen.getByText('railsync_demo_2026')).toBeInTheDocument()
      expect(screen.getByText(/Academic prototype — simulated data/)).toBeInTheDocument()
    })
  })

  describe('2. Landing Page Navigation and Links', () => {
    it('renders landing header, CTA links to login and demo', () => {
      render(
        <MemoryRouter>
          <LandingPage />
        </MemoryRouter>,
      )
      expect(screen.getByRole('link', { name: 'Get Started' })).toHaveAttribute('href', '/login')
      expect(screen.getByRole('link', { name: 'Watch Demo' })).toHaveAttribute('href', '/demo')
      expect(screen.getByRole('link', { name: 'Sign In' })).toHaveAttribute('href', '/login')
      expect(screen.getByRole('navigation', { name: 'Main navigation' })).toBeInTheDocument()
      expect(screen.getByText('Simulated Train Tracking')).toBeInTheDocument()
      expect(screen.getByText('AI-assisted Prioritisation')).toBeInTheDocument()
      expect(screen.getByText('Optimised Block Scheduling')).toBeInTheDocument()
      expect(screen.getByText('Human Review & Approval')).toBeInTheDocument()
    })
  })

  describe('3. Login Interactions and Rate Limiting Message', () => {
    it('validates email and password on client', async () => {
      const user = userEvent.setup()
      render(
        <MemoryRouter>
          <LoginPage />
        </MemoryRouter>,
      )

      const emailInput = screen.getByLabelText('Email')
      await user.clear(emailInput)
      await user.click(screen.getByRole('button', { name: 'Sign in' }))

      expect(screen.getByText('Email is required')).toBeInTheDocument()
      expect(screen.getByText('Password is required')).toBeInTheDocument()
    })

    it('displays server error on 429 rate limit or authentication failure', async () => {
      const user = userEvent.setup()
      apiFetch.mockRejectedValueOnce(new Error('Too many login attempts. Please wait 1 minute.'))

      render(
        <MemoryRouter>
          <LoginPage />
        </MemoryRouter>,
      )

      await user.type(screen.getByLabelText('Password'), 'wrongpass')
      await user.click(screen.getByRole('button', { name: 'Sign in' }))

      expect(await screen.findByRole('alert')).toHaveTextContent('Too many login attempts. Please wait 1 minute.')
    })

    it('redirects unauthenticated user in ProtectedRoute to /login', () => {
      render(
        <MemoryRouter initialEntries={['/dashboard']}>
          <ProtectedRoute>
            <div>Protected Content</div>
          </ProtectedRoute>
        </MemoryRouter>,
      )
      expect(screen.queryByText('Protected Content')).not.toBeInTheDocument()
    })
  })

  describe('4. Live Map Page Titles and Legend', () => {
    it('page title says Live Map, never Live Operations', async () => {
      apiFetch.mockResolvedValue({ items: [], total: 0 })
      render(
        <MemoryRouter>
          <LiveOperationsPage />
        </MemoryRouter>,
      )
      expect(screen.getByRole('heading', { level: 1, name: 'Live Map' })).toBeInTheDocument()
      expect(screen.queryByRole('heading', { level: 1, name: 'Live Operations' })).not.toBeInTheDocument()
    })

    it('legend lists every track status with corresponding style', () => {
      render(
        <MemoryRouter>
          <LiveOperationsPage />
        </MemoryRouter>,
      )
      const legend = screen.getByLabelText('Map legend')
      expect(legend).toHaveTextContent('Normal')
      expect(legend).toHaveTextContent('Occupied')
      expect(legend).toHaveTextContent('Planned maintenance')
      expect(legend).toHaveTextContent('Active maintenance')
      expect(legend).toHaveTextContent('Restricted')
      expect(legend).toHaveTextContent('Station')
      expect(legend).toHaveTextContent('Train')
      expect(legend).toHaveTextContent('Worksite')
      expect(legend).toHaveTextContent('Planned block')
    })

    it('status to color and pattern mapping matches §4', () => {
      expect(STATUS_STYLES.NORMAL.color).toBe('#16A34A')
      expect(STATUS_STYLES.NORMAL.dashArray).toBeNull()

      expect(STATUS_STYLES.OCCUPIED.color).toBe('#2563EB')
      expect(STATUS_STYLES.OCCUPIED.dashArray).toBeNull()

      expect(STATUS_STYLES.PLANNED_MAINTENANCE.color).toBe('#D97706')
      expect(STATUS_STYLES.PLANNED_MAINTENANCE.dashArray).toBe('8, 6')

      expect(STATUS_STYLES.ACTIVE_MAINTENANCE.color).toBe('#EA580C')
      expect(STATUS_STYLES.ACTIVE_MAINTENANCE.dashArray).toBe('10, 5')

      expect(STATUS_STYLES.RESTRICTED.color).toBe('#DC2626')
      expect(STATUS_STYLES.RESTRICTED.dashArray).toBe('2, 7')
    })

    it('renders callout only when train is selected or hovered', async () => {
      const user = userEvent.setup()
      const runs = [{ id: 'run-1', route_id: 'route-1', train: { train_number: '12004' } }]
      const routes = [{ id: 'route-1', geometry: { coordinates: [[77.1, 28.5], [77.2, 28.6]] } }]
      const snapshots = [{ train_run_id: 'run-1', speed_kmph: 80, progress_m: 50 }]

      const { rerender } = render(
        <TrainLayer
          snapshots={snapshots}
          runs={runs}
          routes={routes}
          selectedId={null}
          onSelect={vi.fn()}
          showTrains={true}
        />,
      )

      // When unselected and unhovered, callout tooltip is not visible
      expect(screen.queryByTestId('mock-tooltip')).not.toBeInTheDocument()

      // Hover over marker
      const marker = screen.getByTestId('mock-marker')
      await user.hover(marker)
      expect(await screen.findByTestId('mock-tooltip')).toHaveTextContent('12004')

      await user.unhover(marker)
      await waitFor(() => {
        expect(screen.queryByTestId('mock-tooltip')).not.toBeInTheDocument()
      })

      // When selectedId matches, tooltip is visible permanently
      rerender(
        <TrainLayer
          snapshots={snapshots}
          runs={runs}
          routes={routes}
          selectedId="run-1"
          onSelect={vi.fn()}
          showTrains={true}
        />,
      )
      expect(screen.getByTestId('mock-tooltip')).toHaveTextContent('12004')
    })

    it('draws returned track features and seeks to the latest proposal when no block overlaps', async () => {
      const user = userEvent.setup()
      const corridorId = 'corridor-1'
      const proposalStart = '2026-11-21T00:00:00Z'
      const seek = vi.fn()
      localStorage.setItem('railsync_user', JSON.stringify({ role: 'PLANNER' }))
      apiFetch.mockImplementation(async (path) => {
        const { pathname } = new URL(path, 'http://localhost')
        if (pathname === '/api/v1/corridors') {
          return { items: [{ id: corridorId, code: 'C-01', name: 'Demo corridor' }], total: 1 }
        }
        if (pathname.endsWith('/map')) {
          return {
            geojson: {
              type: 'FeatureCollection',
              features: [{
                type: 'Feature',
                geometry: { type: 'LineString', coordinates: [[77, 22], [78, 23]] },
                properties: { feature_type: 'track_section', section_code: 'SEC-01' },
              }],
            },
          }
        }
        if (pathname.endsWith('/train-runs') || pathname.endsWith('/trains')) {
          return { items: [], total: 0 }
        }
        if (pathname.endsWith('/dashboard/summary')) return { date: '2026-11-21' }
        if (pathname.endsWith('/scheduling/runs')) {
          return {
            items: [{
              schedule_run_id: 'proposal-1',
              status: 'OPTIMAL',
              validation_status: 'VALID',
            }],
            total: 1,
          }
        }
        if (pathname.endsWith('/timeline')) {
          return {
            planning_start_at: proposalStart,
            planning_end_at: '2026-11-22T00:00:00Z',
            sections: [{ id: 'section-1', code: 'SEC-01' }],
            candidate_windows: [],
          }
        }
        if (pathname.endsWith('/status')) {
          return {
            sections: [{ section_id: 'section-1', active_block_ids: [] }],
            maintenance_worksites: [],
          }
        }
        return {}
      })
      const simulation = {
        simulationState: { simulation_time: '2026-11-21T02:00:00Z' },
        connected: true,
        seek,
      }

      const { container } = render(
        <MemoryRouter initialEntries={['/']}>
          <Routes>
            <Route element={<PageOutlet simulation={simulation} />}>
              <Route path="/" element={<LiveOperationsPage />} />
            </Route>
          </Routes>
        </MemoryRouter>,
      )

      const jumpButton = await screen.findByRole('button', { name: 'Jump to proposal start' })
      expect(container.querySelectorAll('[data-testid="mock-polyline"]')).toHaveLength(1)
      expect(screen.getByText(/No maintenance block overlaps the simulated time/)).toBeInTheDocument()
      await user.click(jumpButton)
      expect(seek).toHaveBeenCalledWith(proposalStart)
    })
  })
})
