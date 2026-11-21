import EmptyState from '../../components/ui/EmptyState.jsx'

export default function ReportsPage() {
  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-page-heading text-rs-text font-bold">Reports & Analytics</h1>
        <p className="text-rs-muted text-sm mt-1">KPI dashboards, block utilization analysis, and CSV export</p>
      </div>

      <EmptyState
        title="Analytics Not Ready"
        description="Operational metrics, asset availability tracking, and CSV exports will be configured in Milestone 7."
        milestone="Available in Milestone 7 (Approvals & Reports)"
      />
    </div>
  )
}
