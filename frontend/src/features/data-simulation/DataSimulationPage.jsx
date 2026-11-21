import EmptyState from '../../components/ui/EmptyState.jsx'

export default function DataSimulationPage() {
  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-page-heading text-rs-text font-bold">Data & Simulation</h1>
        <p className="text-rs-muted text-sm mt-1">Manage simulation clock, scenarios, and inspect data provenance</p>
      </div>

      <EmptyState
        title="Simulation Controls Inactive"
        description="Seed scenario loading, play/pause controls, and speed multipliers (D-03) will be activated in Milestone 2."
        milestone="Available in Milestone 2 (Map & Train Simulation)"
      />
    </div>
  )
}
