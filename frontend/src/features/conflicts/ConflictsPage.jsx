import EmptyState from '../../components/ui/EmptyState.jsx'

export default function ConflictsPage() {
  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-page-heading text-rs-text font-bold">Conflict Management</h1>
        <p className="text-rs-muted text-sm mt-1">Independent constraint violation detection and resolution hints</p>
      </div>

      <EmptyState
        title="No Conflicts Detected"
        description="Schedule validation and conflict explanations will be populated when schedules are evaluated in Milestone 6."
        milestone="Available in Milestone 6 (Scheduling UI & Conflicts)"
      />
    </div>
  )
}
