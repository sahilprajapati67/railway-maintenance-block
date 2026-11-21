import EmptyState from '../../components/ui/EmptyState.jsx'

export default function SettingsPage() {
  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-page-heading text-rs-text font-bold">Settings</h1>
        <p className="text-rs-muted text-sm mt-1">User preferences, solver thresholds, and environment configuration</p>
      </div>

      <EmptyState
        title="Settings Locked"
        description="Solver parameter limits (D-05) and role management will be adjustable in Milestone 7."
        milestone="Available in Milestone 7 (Approvals & Reports)"
      />
    </div>
  )
}
