import { NavLink } from 'react-router-dom'
import { useContext } from 'react'
import { getStoredUser } from '../../lib/authStore.js'
import ShellContext from './ShellContext.js'
import { NAV_GROUPS } from './navItems.js'

function formatSimulationTime(value) {
  if (!value) return 'Time unavailable'
  const date = new Date(value)
  if (Number.isNaN(date.getTime())) return 'Time unavailable'
  return new Intl.DateTimeFormat('en-IN', { timeZone: 'Asia/Kolkata', hour: '2-digit', minute: '2-digit', timeZoneName: 'short' }).format(date)
}

export default function Sidebar() {
  const { collapsed = false, onToggleCollapse = () => {}, mobileOpen = false, onClose = () => {}, simulation } = useContext(ShellContext) ?? {}
  const role = getStoredUser()?.role
  const groups = NAV_GROUPS.map((group) => ({
    ...group,
    items: group.items.filter((item) => item.path !== '/approvals' || ['ADMIN', 'REVIEWER', 'PLANNER', 'DEPARTMENT_COORDINATOR'].includes(role)),
  })).filter((group) => group.items.length > 0)
  const state = simulation?.simulationState
  const running = state?.status === 'RUNNING'
  const status = state?.status ?? 'Offline'

  return (
    <>
      {mobileOpen && <button type="button" className="sidebar-backdrop" aria-label="Close navigation" onClick={onClose} />}
      <aside className={`app-sidebar ${collapsed ? 'is-collapsed' : ''} ${mobileOpen ? 'is-mobile-open' : ''}`} aria-label="Application sidebar">
        <div className="sidebar-brand">
          <span className="sidebar-brand-mark" aria-hidden="true">R</span>
          {!collapsed && <span className="sidebar-brand-name">RailSync</span>}
          <button type="button" className="sidebar-collapse" onClick={onToggleCollapse} aria-label={collapsed ? 'Expand sidebar' : 'Collapse sidebar'} title={collapsed ? 'Expand sidebar' : 'Collapse sidebar'}>
            <svg viewBox="0 0 24 24" aria-hidden="true"><path d="M4 6h16M4 12h10M4 18h16" /></svg>
          </button>
          <button type="button" className="sidebar-close-mobile" onClick={onClose} aria-label="Close navigation">×</button>
        </div>

        <nav aria-label="Main navigation" className="sidebar-nav">
          {groups.map((group) => (
            <section className="sidebar-nav-group" key={group.label} aria-label={group.label}>
              {!collapsed && <h2>{group.label}</h2>}
              <ul>
                {group.items.map((item) => (
                  <li key={item.path}>
                    <NavLink to={item.path} end={item.path === '/dashboard'} onClick={onClose} title={collapsed ? item.label : undefined} aria-label={item.label} className={({ isActive }) => `sidebar-link${isActive ? ' is-active' : ''}`}>
                      <svg viewBox="0 0 24 24" aria-hidden="true"><path d={item.icon} /></svg>
                      {!collapsed && <span>{item.label}</span>}
                    </NavLink>
                  </li>
                ))}
              </ul>
            </section>
          ))}
        </nav>

        {!collapsed && (
          <section className="sidebar-simulation" aria-label="Simulation status">
            <h2>Simulation status</h2>
            <p className="sidebar-sim-state"><span className={`status-dot ${running ? 'is-success' : 'is-muted'}`} />{running ? 'Running' : status}</p>
            <dl>
              <div><dt>Scenario</dt><dd title={simulation?.scenarioNameError || undefined}>{simulation?.scenarioName ?? 'Name unavailable'}</dd></div>
              <div><dt>Simulated time</dt><dd className="tabular">{formatSimulationTime(state?.simulation_time)}</dd></div>
              <div><dt>Connection</dt><dd>{simulation?.connected ? 'Connected' : simulation?.stale ? 'Offline · stale' : 'Connecting'}</dd></div>
            </dl>
            <NavLink to="/operations" onClick={onClose}>Open Live Map <span aria-hidden="true">→</span></NavLink>
          </section>
        )}
        {collapsed && <div className="sidebar-simulation-compact" title={`Simulation status · ${running ? 'Running' : status}`} aria-label={`Simulation status, ${running ? 'Running' : status}`}><span className={`status-dot ${running ? 'is-success' : 'is-muted'}`} /></div>}
      </aside>
    </>
  )
}
