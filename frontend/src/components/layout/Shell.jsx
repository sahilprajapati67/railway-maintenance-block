import { Outlet } from 'react-router-dom'
import SimulationBanner from './SimulationBanner.jsx'
import TopBar from './TopBar.jsx'
import Sidebar from './Sidebar.jsx'

/**
 * Shell — the global application layout.
 *
 * Layout (04_UI_UX_DESIGN_SPEC §2):
 *   ┌──────────────────────────────────────────┐
 *   │  SimulationBanner (always visible)        │
 *   ├──────────┬───────────────────────────────┤
 *   │          │  TopBar                        │
 *   │ Sidebar  ├───────────────────────────────┤
 *   │          │  <Outlet /> (page content)     │
 *   └──────────┴───────────────────────────────┘
 */
export default function Shell() {
  return (
    <div className="flex flex-col h-screen bg-rs-bg text-rs-text overflow-hidden">
      {/* Persistent simulation disclaimer — required, never hidden */}
      <SimulationBanner />

      <div className="flex flex-1 overflow-hidden">
        {/* Left sidebar — 240 px expanded */}
        <Sidebar />

        {/* Main column */}
        <div className="flex flex-col flex-1 overflow-hidden">
          <TopBar />

          {/* Page content */}
          <main
            id="main-content"
            className="flex-1 overflow-y-auto p-6"
            tabIndex={-1}
          >
            <Outlet />
          </main>
        </div>
      </div>
    </div>
  )
}
