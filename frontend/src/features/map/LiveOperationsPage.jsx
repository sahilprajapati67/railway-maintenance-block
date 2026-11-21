import EmptyState from '../../components/ui/EmptyState.jsx'

export default function LiveOperationsPage() {
  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-page-heading text-rs-text font-bold">Live Operations</h1>
        <p className="text-rs-muted text-sm mt-1">Real-time simulated train tracking and corridor geometry overlay</p>
      </div>

      <EmptyState
        title="Railway Map Offline"
        description="Leaflet map layers, track geometries, and moving train marker interpolation will be connected in Milestone 2."
        milestone="Available in Milestone 2 (Map & Train Simulation)"
      />
    </div>
  )
}
