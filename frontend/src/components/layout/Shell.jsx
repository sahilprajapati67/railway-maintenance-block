import { Outlet } from 'react-router-dom'
import { useEffect, useRef, useState } from 'react'
import SimulationBanner from './SimulationBanner.jsx'
import TopBar from './TopBar.jsx'
import Sidebar from './Sidebar.jsx'
import ShellContext from './ShellContext.js'
import useSimulation from '../../features/map/useSimulation.js'

export default function Shell() {
  const [alertCount, setAlertCount] = useState(0)
  const [collapsed, setCollapsed] = useState(false)
  const [mobileOpen, setMobileOpen] = useState(false)
  const menuButtonRef = useRef(null)
  const simulation = useSimulation()

  useEffect(() => {
    if (typeof window.matchMedia !== 'function') return undefined
    const media = window.matchMedia('(min-width: 641px) and (max-width: 1024px)')
    const update = () => setCollapsed(media.matches)
    update()
    media.addEventListener?.('change', update)
    return () => media.removeEventListener?.('change', update)
  }, [])

  useEffect(() => {
    if (!mobileOpen) return undefined
    function onKeyDown(event) {
      if (event.key === 'Escape') {
        setMobileOpen(false)
        menuButtonRef.current?.focus()
      }
    }
    document.addEventListener('keydown', onKeyDown)
    return () => document.removeEventListener('keydown', onKeyDown)
  }, [mobileOpen])

  function closeMobileNav() {
    setMobileOpen(false)
    menuButtonRef.current?.focus()
  }

  const shellContext = {
    collapsed,
    onToggleCollapse: () => setCollapsed((current) => !current),
    mobileOpen,
    onClose: closeMobileNav,
    onMenuClick: () => setMobileOpen(true),
    menuButtonRef,
    simulation,
  }

  return (
    <ShellContext.Provider value={shellContext}>
      <div className="app-shell">
        <SimulationBanner />
        <div className="app-shell-body">
          <Sidebar />
          <div className="app-main-column">
            <TopBar simulation={{ ...simulation, alertCount, setAlertCount }} />
            <main id="main-content" className="app-page-content" tabIndex={-1}>
              <Outlet context={simulation} />
            </main>
          </div>
        </div>
      </div>
    </ShellContext.Provider>
  )
}
