import { readFileSync } from 'node:fs'
import { resolve } from 'node:path'
import process from 'node:process'
import { render, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { MemoryRouter, Route, Routes } from 'react-router-dom'
import { beforeEach, expect, it, vi } from 'vitest'
import Shell from '../components/layout/Shell.jsx'
import StatusPill from '../components/ui/StatusPill.jsx'
import SimulationBanner from '../components/layout/SimulationBanner.jsx'
import { router } from '../app/router.jsx'

vi.mock('../features/map/useSimulation.js', () => ({ default: () => ({ simulationState: null, connected: false, stale: false, alertCount: 0, alertEvents: [], setAlertCount: vi.fn() }) }))
vi.mock('../hooks/useHealth.js', () => ({ useHealth: () => ({ isError: false, data: { version: 'test' } }) }))
vi.mock('../features/alerts/AlertsPanel.jsx', () => ({ default: () => null }))

const tokens = [
  'color-bg', 'color-surface', 'color-surface-alt', 'color-border', 'color-text', 'color-text-muted', 'color-on-primary', 'color-focus',
  'color-primary', 'color-primary-hover', 'color-primary-soft', 'color-success', 'color-success-soft', 'color-warning', 'color-warning-soft',
  'color-danger', 'color-danger-soft', 'color-info', 'color-info-soft', 'color-ai', 'color-ai-soft',
  'color-dept-eng', 'color-dept-eng-soft', 'color-dept-trd', 'color-dept-trd-soft', 'color-dept-snt', 'color-dept-snt-soft',
  'color-banner-bg', 'color-banner-text', 'color-banner-border', 'color-hero-from', 'color-hero-to', 'color-hero-accent',
  'map-normal', 'map-occupied', 'map-planned', 'map-active', 'map-blocked', 'map-now', 'map-station-fill', 'map-station-stroke',
  'chart-1', 'chart-2', 'chart-3', 'chart-4', 'chart-5', 'chart-6',
  'radius-card', 'radius-control', 'radius-pill', 'shadow-card', 'shadow-pop', 'font-sans',
]

function renderShell(path = '/dashboard') {
  return render(
    <MemoryRouter initialEntries={[path]}>
      <Routes>
        <Route element={<Shell />}>
          <Route path="/dashboard" element={<p>Dashboard route</p>} />
        </Route>
      </Routes>
    </MemoryRouter>,
  )
}

beforeEach(() => {
  localStorage.clear()
  localStorage.setItem('railsync_user', JSON.stringify({ name: 'Demo User', role: 'ADMIN' }))
})

it('defines every section 3 token in tokens.css', () => {
  const tokensCss = readFileSync(resolve(process.cwd(), 'src/styles/tokens.css'), 'utf8')
  for (const token of tokens) expect(tokensCss).toContain(`--${token}:`)
})

it('contains routes for public landing, demo, login and authenticated dashboard', () => {
  const paths = router.routes.map((route) => route.path).filter(Boolean)
  expect(paths).toContain('/')
  expect(paths).toContain('/login')
  expect(paths).toContain('/demo')
  const authRoute = router.routes.find((route) => !route.path && route.children)
  expect(authRoute?.children?.some((route) => route.path === 'dashboard')).toBe(true)
})

it('renders both sidebar groups and marks the active route', () => {
  renderShell()
  expect(screen.getByRole('region', { name: 'Primary' })).toBeInTheDocument()
  expect(screen.getByRole('region', { name: 'Planning & governance' })).toBeInTheDocument()
  expect(screen.getByRole('link', { name: 'Dashboard' })).toHaveAttribute('aria-current', 'page')
})

it('collapses the sidebar to an icon rail with link tooltips', async () => {
  const user = userEvent.setup()
  renderShell()
  await user.click(screen.getByRole('button', { name: 'Collapse sidebar' }))
  expect(document.querySelector('.app-sidebar')).toHaveClass('is-collapsed')
  expect(screen.getByRole('link', { name: 'Dashboard' })).toHaveAttribute('title', 'Dashboard')
})

it('opens the mobile drawer, closes with Escape, and returns focus to its trigger', async () => {
  const user = userEvent.setup()
  renderShell()
  const trigger = screen.getByRole('button', { name: 'Open navigation' })
  await user.click(trigger)
  expect(document.querySelector('.app-sidebar')).toHaveClass('is-mobile-open')
  await user.keyboard('{Escape}')
  expect(document.querySelector('.app-sidebar')).not.toHaveClass('is-mobile-open')
  expect(trigger).toHaveFocus()
})

it('hides the quick task action for a reviewer', () => {
  localStorage.setItem('railsync_user', JSON.stringify({ name: 'Reviewer', role: 'REVIEWER' }))
  renderShell()
  expect(screen.queryByRole('button', { name: 'Create maintenance task' })).not.toBeInTheDocument()
})

it('shows the simulation banner and StatusPill text', () => {
  render(<><SimulationBanner /><StatusPill status="CUSTOM_STATE">CUSTOM_STATE</StatusPill></>)
  expect(screen.getByRole('banner', { name: 'Simulation disclaimer' })).toHaveTextContent('DEMO SIMULATION — NOT LIVE RAILWAY DATA')
  expect(screen.getByText('CUSTOM_STATE')).toBeInTheDocument()
})
