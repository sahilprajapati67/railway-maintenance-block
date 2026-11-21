import EmptyState from '../../components/ui/EmptyState.jsx'

export default function SchedulingPage() {
  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-page-heading text-rs-text font-bold">Block Scheduling</h1>
        <p className="text-rs-muted text-sm mt-1">OR-Tools CP-SAT constraint optimization & candidate window allocation</p>
      </div>

      <EmptyState
        title="Scheduler Disengaged"
        description="Automated block generation, timeline lanes, and independent schedule validation arrive in Milestone 5."
        milestone="Available in Milestone 5 (Scheduling Engine)"
      />
    </div>
  )
}
