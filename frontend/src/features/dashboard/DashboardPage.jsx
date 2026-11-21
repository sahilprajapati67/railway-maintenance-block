import EmptyState from '../../components/ui/EmptyState.jsx'

export default function DashboardPage() {
  return (
    <div className="space-y-6">
      <div className="flex items-center justify-between">
        <div>
          <h1 className="text-page-heading text-rs-text font-bold">Overview</h1>
          <p className="text-rs-muted text-sm mt-1">Corridor operational status and maintenance summary</p>
        </div>
        <span className="text-xs bg-rs-surface border border-rs-border text-rs-cyan px-2.5 py-1 rounded">
          STATUS: INITIALIZING
        </span>
      </div>

      <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-4 gap-4">
        {['Trains in Corridor', 'Open Tasks', 'Critical Tasks', 'Active Blocks'].map((kpi) => (
          <div key={kpi} className="p-4 rounded-lg bg-rs-surface border border-rs-border">
            <span className="text-xs text-rs-muted uppercase tracking-wider">{kpi}</span>
            <div className="text-2xl font-bold font-mono text-rs-text mt-2">--</div>
            <span className="text-xs text-rs-muted">No data loaded</span>
          </div>
        ))}
      </div>

      <EmptyState
        title="No Active Scenario Loaded"
        description="Dashboard metrics and live track status will appear once a simulation scenario or corridor is seeded."
        milestone="Available in Milestone 1 (Database & Seed Data)"
      />
    </div>
  )
}
