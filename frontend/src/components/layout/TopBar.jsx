import { useHealth } from '../../hooks/useHealth.js'
import { useNavigate } from 'react-router-dom'
import { clearAuth, getStoredUser } from '../../lib/authStore.js'
import { useContext, useEffect, useRef, useState } from 'react'
import AlertsPanel from '../../features/alerts/AlertsPanel.jsx'
import ShellContext from './ShellContext.js'

function formatSimulationTime(value) {
  if (!value) return 'Time unavailable'
  const date = new Date(value)
  if (Number.isNaN(date.getTime())) return 'Time unavailable'
  return new Intl.DateTimeFormat('en-IN', {
    timeZone: 'Asia/Kolkata',
    day: '2-digit',
    month: 'short',
    year: 'numeric',
    hour: '2-digit',
    minute: '2-digit',
    hour12: false,
    timeZoneName: 'short',
  }).format(date)
}

export default function TopBar({ simulation }) {
  const { onMenuClick = () => {}, menuButtonRef, mobileOpen = false } = useContext(ShellContext) ?? {}
  const { data: healthData, isError } = useHealth()
  const navigate = useNavigate()
  const user = getStoredUser()
  const [alertsOpen, setAlertsOpen] = useState(false)
  const [userMenuOpen, setUserMenuOpen] = useState(false)
  const userMenuRef = useRef(null)
  const userMenuButtonRef = useRef(null)
  const alertsButtonRef = useRef(null)
  const state = simulation?.simulationState
  const statusText = isError || simulation?.stale ? 'Offline' : state?.status === 'RUNNING' ? 'Running' : state?.status === 'PAUSED' ? 'Paused' : 'Offline'
  const mayCreateTasks = ['PLANNER', 'ADMIN'].includes(user?.role)

  useEffect(() => {
    if (!userMenuOpen) return undefined
    function onKeyDown(event) {
      if (event.key !== 'Escape') return
      setUserMenuOpen(false)
      userMenuButtonRef.current?.focus()
    }
    document.addEventListener('keydown', onKeyDown)
    return () => document.removeEventListener('keydown', onKeyDown)
  }, [userMenuOpen])

  useEffect(() => {
    if (!alertsOpen) return undefined
    function onKeyDown(event) {
      if (event.key !== 'Escape') return
      setAlertsOpen(false)
      alertsButtonRef.current?.focus()
    }
    document.addEventListener('keydown', onKeyDown)
    return () => document.removeEventListener('keydown', onKeyDown)
  }, [alertsOpen])

  function logout() {
    clearAuth()
    navigate('/', { replace: true })
    setUserMenuOpen(false)
  }

  function closeAlerts() {
    setAlertsOpen(false)
    alertsButtonRef.current?.focus()
  }

  return (
    <header className="app-topbar">
      <button ref={menuButtonRef} type="button" className="topbar-menu-button" onClick={onMenuClick} aria-label="Open navigation" aria-expanded={mobileOpen}>
        <svg viewBox="0 0 24 24" aria-hidden="true"><path d="M4 6h16M4 12h16M4 18h16" /></svg>
      </button>
      <div className="topbar-context">
        <span className="topbar-context-title">RailSync</span>
        <span className="topbar-context-divider" aria-hidden="true">/</span>
        <span className="topbar-context-subtitle">Planning workspace</span>
      </div>
      <div className="hidden md:flex items-center ml-4 px-3 py-1.5 rounded-lg border border-[#E2E8F0] bg-[#F8FAFC] text-xs text-[#64748B] w-60">
        <span className="mr-2">🔍</span>
        <input
          type="search"
          placeholder="Search..."
          aria-label="Global search"
          className="bg-transparent outline-none flex-1 text-[#0F172A] placeholder:text-[#94A3B8]"
        />
        <kbd className="px-1.5 py-0.5 text-[10px] font-semibold bg-white border border-[#E2E8F0] rounded text-[#64748B]">⌘K</kbd>
      </div>
      <div className="topbar-spacer" />
      <div
        className={`inline-flex items-center gap-1.5 px-3 py-1.5 rounded-full text-xs font-semibold ${
          isError ? 'bg-[#FEE2E2] text-[#B91C1C]' : 'bg-[#DCFCE7] text-[#15803D]'
        }`}
        title={isError ? 'API offline' : `API v${healthData?.version ?? '…'}`}
        aria-label={isError ? 'API offline' : 'API Connected'}
      >
        <span className={`status-dot ${isError ? 'is-danger' : 'is-success'}`} />
        <span>{isError ? 'API Offline' : 'API Connected'}</span>
      </div>
      {mayCreateTasks && <button type="button" className="topbar-quick-action" onClick={() => navigate('/maintenance')} aria-label="Create maintenance task"><span aria-hidden="true">＋</span><span className="quick-action-label">New task</span></button>}
      <div className="topbar-alerts-wrap">
        <button
          ref={alertsButtonRef}
          type="button"
          className="topbar-alerts !text-black hover:!bg-[#F4EB28] hover:!text-[#191E24] hover:!border-[#C2B535] transition-colors"
          aria-label={`Alerts, ${simulation.alertCount} open`}
          aria-expanded={alertsOpen}
          onClick={() => setAlertsOpen((value) => !value)}
        >
          <svg viewBox="0 0 24 24" aria-hidden="true"><path d="M18 9a6 6 0 00-12 0c0 7-3 7-3 9h18c0-2-3-2-3-9m-8 12h4" /></svg>
          <span className="alerts-count">{simulation.alertCount}</span>
        </button>
        <AlertsPanel open={alertsOpen} onClose={closeAlerts} liveEvents={simulation.alertEvents} connected={simulation.connected} stale={simulation.stale} role={user?.role} onOpenCount={simulation.setAlertCount} />
      </div>
      <div className="topbar-user-wrap" ref={userMenuRef}>
        <button ref={userMenuButtonRef} type="button" className="topbar-user" onClick={() => setUserMenuOpen((open) => !open)} aria-expanded={userMenuOpen} aria-haspopup="menu" aria-label="Open user menu">
          <span className="topbar-avatar" aria-hidden="true">{(user?.name ?? user?.full_name ?? user?.email ?? 'U').slice(0, 1).toUpperCase()}</span>
          <span className="topbar-user-name">{user?.name ?? user?.full_name ?? user?.email ?? 'Demo user'}</span><span className="topbar-user-chevron" aria-hidden="true">⌄</span>
        </button>
        {userMenuOpen && <div className="topbar-user-menu" role="menu"><strong>{user?.name ?? user?.full_name ?? user?.email ?? 'Demo user'}</strong><span>{user?.role ?? 'Role unavailable'}</span><button type="button" role="menuitem" onClick={logout}>Log out</button></div>}
      </div>
    </header>
  )
}
