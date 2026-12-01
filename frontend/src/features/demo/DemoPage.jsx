import { Link } from 'react-router-dom'

export default function DemoPage() {
  const accounts = [
    { role: 'PLANNER', email: 'planner@railsync.demo', description: 'Can create tasks, run solver scheduling, submit runs for review, triage conflicts.' },
    { role: 'REVIEWER', email: 'reviewer@railsync.demo', description: 'Can approve, reject, or request changes on submitted schedule runs.' },
    { role: 'ADMIN', email: 'admin@railsync.demo', description: 'Full access including user management and system settings.' },
    { role: 'ENG_COORDINATOR', email: 'eng@railsync.demo', description: 'Engineering department task management and status updates.' },
    { role: 'TRD_COORDINATOR', email: 'trd@railsync.demo', description: 'Traction distribution department task management.' },
    { role: 'SNT_COORDINATOR', email: 'snt@railsync.demo', description: 'Signal & Telecom department task management.' },
  ]

  const walkthroughSteps = [
    {
      step: '1',
      title: 'Sign In to the Prototype',
      description: 'Use any demo account listed below. The shared demo password is railsync_demo_2026.',
    },
    {
      step: '2',
      title: 'Inspect Live Map & Timetable',
      description: 'Navigate to Live Map to observe simulated trains moving along the corridor with section status overlays.',
    },
    {
      step: '3',
      title: 'Review Task Prioritisation',
      description: 'Check AI Insights to see multi-criteria priority scoring with transparent points breakdown for maintenance tasks.',
    },
    {
      step: '4',
      title: 'Run Block Scheduling Solver',
      description: 'Execute the CP-SAT mathematical solver under Scheduling to generate optimized conflict-free maintenance windows.',
    },
    {
      step: '5',
      title: 'Submit & Authorise Proposals',
      description: 'Planners submit valid schedules to the Approvals queue; Reviewers approve or reject with audit trail logging.',
    },
  ]

  return (
    <div className="min-h-screen flex flex-col bg-rs-bg text-rs-text font-sans">
      <header className="h-16 bg-rs-surface border-b border-rs-border px-6 flex items-center justify-between sticky top-0 z-40">
        <div className="flex items-center gap-3">
          <Link to="/" className="flex items-center gap-3">
            <img
              src="/images/logo.png"
              alt="RailSync"
              className="h-9 w-auto rounded-lg object-contain"
            />
            <span className="text-xl font-bold tracking-tight text-rs-text">RailSync</span>
          </Link>
          <span className="text-xs px-2 py-0.5 rounded bg-rs-surface-alt text-rs-muted border border-rs-border">
            Demo Guide
          </span>
        </div>
        <div className="flex items-center gap-4">
          <Link to="/" className="text-sm font-medium text-rs-muted hover:text-rs-text">
            ← Home
          </Link>
          <Link
            to="/login"
            className="rounded-lg bg-rs-primary hover:bg-rs-primary-hover text-white text-sm font-medium px-4 py-2 transition-colors focus:outline-none focus:ring-2 focus:ring-rs-focus focus:ring-offset-2"
          >
            Sign In
          </Link>
        </div>
      </header>

      <main className="flex-1 py-12 px-6 max-w-5xl mx-auto w-full">
        {/* Banner */}
        <div className="mb-8 p-4 rounded-xl bg-rs-warning-soft border border-rs-warning/30 text-rs-warning text-sm flex items-center justify-between">
          <div>
            <strong>Notice:</strong> This is a simulation prototype. All credentials and data are strictly for evaluation.
          </div>
          <span className="px-2 py-0.5 rounded bg-white font-semibold text-xs border border-rs-warning/40">
            DEMO ONLY
          </span>
        </div>

        {/* Demo Credentials Notice per §6 */}
        <section className="bg-rs-surface border border-rs-border rounded-xl p-8 shadow-card mb-12">
          <h1 className="text-2xl font-bold text-rs-text mb-2">Demo Credentials & Role Profiles</h1>
          <p className="text-sm text-rs-muted mb-6">
            All demo users share the password: <code className="bg-rs-surface-alt px-2 py-1 rounded text-rs-primary font-mono font-bold">railsync_demo_2026</code>
          </p>

          <div className="overflow-x-auto">
            <table className="w-full text-left text-sm border-collapse">
              <thead>
                <tr className="border-b border-rs-border bg-rs-surface-alt">
                  <th className="py-2.5 px-4 font-semibold text-rs-text">Role</th>
                  <th className="py-2.5 px-4 font-semibold text-rs-text">Demo Email</th>
                  <th className="py-2.5 px-4 font-semibold text-rs-text">Capabilities</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-rs-border">
                {accounts.map((acc) => (
                  <tr key={acc.email} className="hover:bg-rs-surface-alt/50">
                    <td className="py-3 px-4 font-medium text-rs-text">{acc.role}</td>
                    <td className="py-3 px-4 font-mono text-xs text-rs-primary">{acc.email}</td>
                    <td className="py-3 px-4 text-xs text-rs-muted">{acc.description}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </section>

        {/* Scripted Walkthrough Steps per §6 */}
        <section className="bg-rs-surface border border-rs-border rounded-xl p-8 shadow-card mb-12">
          <h2 className="text-xl font-bold text-rs-text mb-4">Scripted Walkthrough Steps</h2>
          <p className="text-sm text-rs-muted mb-8">
            Follow this recommended sequence to evaluate the core decision support workflow.
          </p>

          <div className="space-y-6">
            {walkthroughSteps.map((step) => (
              <div key={step.step} className="flex items-start gap-4 p-4 rounded-lg bg-rs-surface-alt border border-rs-border">
                <div className="w-8 h-8 rounded-full bg-rs-primary text-white flex items-center justify-center font-bold text-sm shrink-0">
                  {step.step}
                </div>
                <div>
                  <h3 className="font-semibold text-rs-text">{step.title}</h3>
                  <p className="text-sm text-rs-muted mt-1 leading-relaxed">{step.description}</p>
                </div>
              </div>
            ))}
          </div>

          <div className="mt-8 pt-6 border-t border-rs-border flex justify-end">
            <Link
              to="/login"
              className="rounded-lg bg-rs-primary hover:bg-rs-primary-hover text-white font-medium px-5 py-2.5 text-sm transition-colors"
            >
              Proceed to Sign In →
            </Link>
          </div>
        </section>
      </main>

      <footer className="py-6 bg-rs-surface border-t border-rs-border px-6 text-center text-xs text-rs-muted">
        <p>Academic prototype — simulated data — not connected to railway systems</p>
      </footer>
    </div>
  )
}
