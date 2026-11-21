import EmptyState from '../../components/ui/EmptyState.jsx'

export default function MaintenancePage() {
  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-page-heading text-rs-text font-bold">Maintenance Tasks</h1>
        <p className="text-rs-muted text-sm mt-1">Work requests across Engineering (ENG), Traction (TRD), and S&T</p>
      </div>

      <EmptyState
        title="No Maintenance Tasks Recorded"
        description="Task creation, defect logging, and departmental resource assignment will be available in Milestone 3."
        milestone="Available in Milestone 3 (Maintenance Management)"
      />
    </div>
  )
}
