import { useHealth } from '../../hooks/useHealth.js'
import { useNavigate } from 'react-router-dom'
import { clearAuth, getStoredUser } from '../../lib/authStore.js'

/**
 * TopBar — global header with RailSync branding, corridor selector (placeholder),
 * simulation status, and user menu stub.
 * (04_UI_UX_DESIGN_SPEC §2)
 */
export default function TopBar() {
  const { data: healthData, isError } = useHealth()
  const navigate = useNavigate()
  const user = getStoredUser()

  function logout() {
    clearAuth()
    navigate('/login', { replace: true })
  }

  return (
    <header className="app-topbar
      flex items-center gap-4 h-14 px-6
      bg-rs-sidebar border-b border-rs-border
      shrink-0
    ">
      {/* Corridor selector placeholder */}
      <div className="topbar-corridor flex items-center gap-2 text-rs-muted text-sm">
        <svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 16 16" fill="currentColor" className="w-4 h-4" aria-hidden="true">
          <path fillRule="evenodd" d="M8 1.75a.75.75 0 01.692.462l1.41 3.393 3.664.293a.75.75 0 01.428 1.317l-2.791 2.39.853 3.575a.75.75 0 01-1.12.814L7.998 11.92l-3.135 1.874a.75.75 0 01-1.12-.814l.852-3.574-2.79-2.39a.75.75 0 01.427-1.318l3.663-.293 1.41-3.393A.75.75 0 018 1.75z" clipRule="evenodd" />
        </svg>
        <span className="topbar-division-label text-rs-muted">Central Demo Division</span>
        <span className="topbar-separator text-rs-border">·</span>
        <span className="topbar-sim-pill text-xs bg-rs-elevated px-1.5 py-0.5 rounded text-rs-amber font-mono">
          SIMULATED
        </span>
      </div>

      {/* Spacer */}
      <div className="flex-1" />

      {/* API status indicator */}
      <div
        className="topbar-api-status flex items-center gap-1.5 text-xs"
        aria-label={isError ? 'API offline' : 'API connected'}
        title={isError ? 'API offline' : `API v${healthData?.version ?? '...'}`}
      >
        <span className={`w-2 h-2 rounded-full ${isError ? 'bg-rs-red' : 'bg-rs-green'}`} />
        <span className={isError ? 'text-rs-red' : 'text-rs-muted'}>
          {isError ? 'Offline' : 'API'}
        </span>
      </div>

      {/* Simulation clock placeholder */}
      <div className="topbar-clock text-rs-muted text-xs font-mono tabular" aria-label="Simulation time">
        SIM: --:--
      </div>

      {/* Notification stub */}
      <button
        className="topbar-notifications text-rs-muted hover:text-rs-text transition-colors p-1.5 rounded"
        aria-label="Notifications (not yet implemented)"
        disabled
      >
        <svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 20 20" fill="currentColor" className="w-5 h-5" aria-hidden="true">
          <path fillRule="evenodd" d="M4 8a6 6 0 1112 0c0 1.887.454 3.665 1.257 5.234a.75.75 0 01-.515 1.076 32.903 32.903 0 01-3.256.508 3.5 3.5 0 01-6.972 0 32.91 32.91 0 01-3.256-.508.75.75 0 01-.515-1.076A11.448 11.448 0 004 8zm6 7c-.655 0-1.305-.02-1.95-.057a2 2 0 003.9 0c-.645.038-1.295.057-1.95.057z" clipRule="evenodd" />
        </svg>
      </button>

      {/* User menu stub */}
      <button
        onClick={logout}
        className="topbar-user
          flex items-center gap-2 rounded-md px-2 py-1.5
          text-rs-muted hover:text-rs-text hover:bg-rs-elevated
          transition-colors text-xs
        "
        aria-label="Logout"
      >
        <div className="w-7 h-7 rounded-full bg-rs-elevated border border-rs-border flex items-center justify-center">
          <svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 20 20" fill="currentColor" className="w-4 h-4 text-rs-muted" aria-hidden="true">
            <path d="M10 8a3 3 0 100-6 3 3 0 000 6zM3.465 14.493a1.23 1.23 0 00.41 1.412A9.957 9.957 0 0010 18c2.31 0 4.438-.784 6.131-2.1.43-.333.604-.903.408-1.41a7.002 7.002 0 00-13.074.003z" />
          </svg>
        </div>
        <span className="topbar-role">{user?.role ?? 'Demo User'}</span>
      </button>
    </header>
  )
}
