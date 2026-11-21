import EmptyState from '../../components/ui/EmptyState.jsx'

export default function PrioritisationPage() {
  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-page-heading text-rs-text font-bold">AI Prioritisation</h1>
        <p className="text-rs-muted text-sm mt-1">Explainable scoring engine (priority-rules-v1) and ML pipelines</p>
      </div>

      <EmptyState
        title="Prioritisation Engine Idle"
        description="Rule-based weighted scoring and factor-level explanations will be enabled in Milestone 4."
        milestone="Available in Milestone 4 (AI Prioritisation)"
      />
    </div>
  )
}
