import EmptyState from '../../components/ui/EmptyState.jsx'

export default function ApprovalsPage() {
  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-page-heading text-rs-text font-bold">Review & Approvals</h1>
        <p className="text-rs-muted text-sm mt-1">Human-in-the-loop review workflow for proposed maintenance blocks</p>
      </div>

      <EmptyState
        title="Approval Queue Empty"
        description="Formal proposal review, audit event logs, and decision tracking will be added in Milestone 7."
        milestone="Available in Milestone 7 (Approvals & Reports)"
      />
    </div>
  )
}
