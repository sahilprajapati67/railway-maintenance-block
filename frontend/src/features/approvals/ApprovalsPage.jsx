import { useState } from 'react'
import { getStoredUser } from '../../lib/authStore.js'
import { useCurrentUser } from '../../hooks/useMaintenance.js'
import {
  useApprovalQueue,
  useDecideApproval,
  useRunApprovalHistory,
  useRunAuditLogs,
} from '../../hooks/useApprovals.js'
import { useScheduleConflicts, useScheduleRun } from '../../hooks/useScheduling.js'
import StatusPill from '../../components/ui/StatusPill.jsx'
import DataBadge from '../../components/ui/DataBadge.jsx'
import './approvals.css'
import '../scheduling/scheduling.css'

const QUEUE_STATUSES = ['SUBMITTED', 'APPROVED', 'REJECTED', 'CHANGES_REQUESTED']
const DEFAULT_DISCLAIMER = 'Demo approval only — not a railway operational authorisation. Requires authorised operational review.'

function formatIndiaDateTime(value) {
  if (!value) return '—'
  return new Intl.DateTimeFormat('en-IN', {
    timeZone: 'Asia/Kolkata',
    day: '2-digit',
    month: 'short',
    year: 'numeric',
    hour: '2-digit',
    minute: '2-digit',
    hour12: false,
  }).format(new Date(value))
}

function StatusChip({ status }) {
  return <StatusPill status={status || 'SUBMITTED'} label={status || 'SUBMITTED'} className="approval-status-chip" />
}

function ApprovalDetailDrawer({ runId, mayDecide, onClose }) {
  const runQuery = useScheduleRun(runId)
  const historyQuery = useRunApprovalHistory(runId)
  const auditQuery = useRunAuditLogs(runId, true)
  const conflictsQuery = useScheduleConflicts(runId)
  const decideMutation = useDecideApproval()

  const [comment, setComment] = useState('')
  const [validationError, setValidationError] = useState('')
  const [serverError, setServerError] = useState('')
  const [successNotice, setSuccessNotice] = useState('')

  const run = runQuery.data
  const disclaimer = historyQuery.data?.demo_disclaimer || run?.demo_disclaimer || DEFAULT_DISCLAIMER

  async function handleDecision(decision) {
    setValidationError('')
    setServerError('')
    setSuccessNotice('')

    const trimmedComment = comment.trim()
    if ((decision === 'REJECTED' || decision === 'CHANGES_REQUESTED') && !trimmedComment) {
      setValidationError('Comment is required when rejecting or requesting changes.')
      return
    }

    try {
      const result = await decideMutation.mutateAsync({
        scheduleRunId: runId,
        decision,
        comment: trimmedComment || undefined,
      })
      setSuccessNotice(`Decision recorded: ${result.decision}.`)
      setComment('')
      runQuery.refetch()
      historyQuery.refetch()
      auditQuery.refetch()
    } catch (err) {
      setServerError(err.message || 'The review decision could not be recorded.')
    }
  }

  return (
    <div className="sched-overlay" role="presentation" onClick={onClose}>
      <aside
        className="sched-drawer"
        role="dialog"
        aria-modal="true"
        aria-labelledby="approval-drawer-title"
        onClick={(event) => event.stopPropagation()}
      >
        <div className="sched-drawer-header">
          <div>
            <h2 id="approval-drawer-title">Schedule Review</h2>
            <DataBadge type="SIMULATED" />
          </div>
          <button type="button" className="maintenance-secondary-button" onClick={onClose}>
            Close
          </button>
        </div>

        <div className="approvals-disclaimer-banner mb-4" role="note">
          <span className="approvals-disclaimer-icon" aria-hidden="true">ℹ</span>
          <span>{disclaimer}</span>
        </div>

        {runQuery.isLoading && (
          <div className="sched-panel-state" role="status">
            Loading run details…
          </div>
        )}

        {runQuery.isError && (
          <div className="sched-inline-error" role="alert">
            {runQuery.error?.message || 'Failed to load schedule run details.'}
          </div>
        )}

        {run && (
          <>
            <section className="approvals-drawer-section">
              <h3>Run Summary</h3>
              <dl className="approvals-detail-grid">
                <dt>Name</dt>
                <dd><strong>{run.name || 'Unnamed run'}</strong></dd>
                <dt>Run ID</dt>
                <dd><code>{run.schedule_run_id || run.id}</code></dd>
                <dt>Review Status</dt>
                <dd><StatusChip status={run.review_status} /></dd>
                <dt>Submitted By</dt>
                <dd>{run.submitted_by ? <code>{run.submitted_by}</code> : '—'}</dd>
                <dt>Submitted At</dt>
                <dd>{formatIndiaDateTime(run.submitted_at || run.created_at)}</dd>
              </dl>
            </section>

            <section className="approvals-drawer-section">
              <h3>Solver & Validation Status</h3>
              <dl className="approvals-detail-grid">
                <dt>Solver Status</dt>
                <dd>
                  <span className={`sched-status-chip sched-status-${String(run.status || '').toLowerCase()}`}>
                    {run.solver_status || run.status || 'UNKNOWN'}
                  </span>
                </dd>
                <dt>Solver Name</dt>
                <dd>{run.solver_name || 'OR-Tools'}</dd>
                <dt>Solve Time</dt>
                <dd>{run.solve_time_ms != null ? `${run.solve_time_ms} ms` : '—'}</dd>
                <dt>Validation</dt>
                <dd>
                  <span className={`sched-validation-chip ${run.validation_status === 'VALID' ? 'is-valid' : 'is-invalid'}`}>
                    {run.validation_status || 'NOT VALIDATED'}
                  </span>
                </dd>
                <dt>Hard Violations</dt>
                <dd><strong>{run.validation?.hard_constraint_violations ?? 0}</strong></dd>
              </dl>
            </section>

            <section className="approvals-drawer-section">
              <h3>Task Allocation</h3>
              <dl className="approvals-detail-grid">
                <dt>Assigned Tasks</dt>
                <dd><strong>{run.scheduled_task_count ?? 0}</strong></dd>
                <dt>Unassigned Tasks</dt>
                <dd><strong>{run.unassigned_task_count ?? 0}</strong></dd>
              </dl>
            </section>

            <section className="approvals-drawer-section">
              <h3>Warnings & Conflicts</h3>
              <dl className="approvals-detail-grid">
                <dt>Validation Warnings</dt>
                <dd>{run.validation?.warnings?.length ?? 0}</dd>
                <dt>Active Conflicts</dt>
                <dd>{conflictsQuery.data?.total ?? 0}</dd>
              </dl>
              {run.validation?.warnings && run.validation.warnings.length > 0 && (
                <ul className="text-xs text-rs-amber mt-2 space-y-1 list-disc list-inside">
                  {run.validation.warnings.map((warn, index) => (
                    <li key={`warn-${index}`}>
                      {typeof warn === 'string' ? warn : warn.description || warn.conflict_type}
                    </li>
                  ))}
                </ul>
              )}
            </section>

            <section className="approvals-drawer-section">
              <h3>Approval History</h3>
              {historyQuery.isLoading && <p className="text-xs text-rs-muted">Loading history…</p>}
              {historyQuery.isError && <p className="text-xs text-rs-red">Failed to load approval history.</p>}
              {historyQuery.data?.items && historyQuery.data.items.length === 0 && (
                <p className="text-xs text-rs-muted">No prior review decisions recorded.</p>
              )}
              {historyQuery.data?.items && historyQuery.data.items.length > 0 && (
                <div className="approvals-history-list">
                  {historyQuery.data.items.map((item, idx) => (
                    <div key={item.id || `hist-${idx}`} className="approvals-history-card">
                      <header>
                        <StatusChip status={item.decision} />
                        <span className="text-rs-muted">{formatIndiaDateTime(item.decided_at)}</span>
                      </header>
                      <p className="text-rs-muted">Reviewer: <code>{item.reviewer_id}</code></p>
                      {item.comment && <p className="mt-1 text-rs-text italic">&ldquo;{item.comment}&rdquo;</p>}
                    </div>
                  ))}
                </div>
              )}
            </section>

            <section className="approvals-drawer-section">
              <h3>Audit Entries</h3>
              {auditQuery.isLoading && <p className="text-xs text-rs-muted">Loading audit log…</p>}
              {auditQuery.isError && <p className="text-xs text-rs-muted">Audit log unavailable.</p>}
              {auditQuery.data && auditQuery.data.length === 0 && (
                <p className="text-xs text-rs-muted">No audit entries for this schedule.</p>
              )}
              {auditQuery.data && auditQuery.data.length > 0 && (
                <div className="approvals-audit-list">
                  {auditQuery.data.map((audit, idx) => (
                    <div key={audit.id || `audit-${idx}`} className="approvals-audit-card">
                      <header>
                        <strong>{audit.action}</strong>
                        <span className="text-rs-muted">{formatIndiaDateTime(audit.created_at)}</span>
                      </header>
                      <p className="text-rs-muted">Actor: <code>{audit.actor_user_id || 'system'}</code></p>
                    </div>
                  ))}
                </div>
              )}
            </section>

            <section className="approvals-drawer-section">
              <h3>Review Decision</h3>
              {!mayDecide ? (
                <p className="approvals-readonly-banner">
                  Queue is read-only for planners and coordinators. Approvals must be performed by a Reviewer or Administrator.
                </p>
              ) : run.review_status !== 'SUBMITTED' ? (
                <p className="approvals-readonly-banner">
                  This schedule has review status {run.review_status}. Only SUBMITTED schedules can be reviewed.
                </p>
              ) : (
                <form
                  className="approvals-action-form"
                  onSubmit={(event) => event.preventDefault()}
                  aria-label="Approval Decision Form"
                >
                  <label className="sched-field">
                    <span>Review comment {comment.trim() ? '' : '(required for reject and changes)'}</span>
                    <textarea
                      value={comment}
                      onChange={(event) => setComment(event.target.value)}
                      placeholder="Enter review notes, feedback or reason for decision…"
                      maxLength={1000}
                      rows={3}
                      disabled={decideMutation.isPending}
                    />
                  </label>

                  {validationError && (
                    <p className="sched-inline-error" role="alert">
                      {validationError}
                    </p>
                  )}
                  {serverError && (
                    <p className="sched-inline-error" role="alert">
                      {serverError}
                    </p>
                  )}
                  {successNotice && (
                    <p className="sched-inline-success" role="status">
                      {successNotice}
                    </p>
                  )}

                  <div className="approvals-btn-group">
                    <button
                      type="button"
                      className="approvals-btn-approve"
                      onClick={() => handleDecision('APPROVED')}
                      disabled={decideMutation.isPending}
                    >
                      {decideMutation.isPending ? 'Processing…' : 'Approve'}
                    </button>
                    <button
                      type="button"
                      className="approvals-btn-reject"
                      onClick={() => handleDecision('REJECTED')}
                      disabled={decideMutation.isPending}
                    >
                      {decideMutation.isPending ? 'Processing…' : 'Reject'}
                    </button>
                    <button
                      type="button"
                      className="approvals-btn-changes"
                      onClick={() => handleDecision('CHANGES_REQUESTED')}
                      disabled={decideMutation.isPending}
                    >
                      {decideMutation.isPending ? 'Processing…' : 'Request changes'}
                    </button>
                  </div>
                </form>
              )}
            </section>
          </>
        )}
      </aside>
    </div>
  )
}

export default function ApprovalsPage() {
  const userQuery = useCurrentUser()
  const role = userQuery.data?.role ?? getStoredUser()?.role
  const mayDecide = role === 'REVIEWER' || role === 'ADMIN'

  const [statusFilter, setStatusFilter] = useState('SUBMITTED')
  const [page, setPage] = useState(1)
  const pageSize = 20
  const [selectedRunId, setSelectedRunId] = useState(null)

  const queueQuery = useApprovalQueue({
    status: statusFilter,
    page,
    pageSize,
  })

  const queueData = queueQuery.data
  const items = queueData?.items ?? []
  const total = queueData?.total ?? 0
  const totalPages = Math.max(1, Math.ceil(total / pageSize))
  const disclaimer = queueData?.demo_disclaimer || DEFAULT_DISCLAIMER

  function handleFilterChange(newStatus) {
    setStatusFilter(newStatus)
    setPage(1)
  }

  return (
    <div className="approvals-page">
      <header className="approvals-header">
        <div>
          <div className="flex items-center gap-2">
            <h1 className="text-page-heading text-rs-text font-bold">Review & Approvals</h1>
            <DataBadge type="SIMULATED" />
          </div>
          <p className="text-rs-muted text-sm mt-1">
            Human-in-the-loop review workflow for proposed maintenance blocks
          </p>
        </div>
      </header>

      <div className="approvals-disclaimer-banner" role="note">
        <span className="approvals-disclaimer-icon" aria-hidden="true">ℹ</span>
        <span>{disclaimer}</span>
      </div>

      <nav className="approvals-tabs" aria-label="Review Queue Status Filters">
        {QUEUE_STATUSES.map((status) => (
          <button
            key={status}
            type="button"
            className={`approvals-tab-button ${statusFilter === status ? 'is-active' : ''}`}
            onClick={() => handleFilterChange(status)}
          >
            {status.replace('_', ' ')}
          </button>
        ))}
      </nav>

      {queueQuery.isLoading && (
        <div className="sched-panel-state" role="status">
          <span className="sr-only">Loading approval queue…</span>
          <span className="approvals-loading-skeleton" />
          <span className="approvals-loading-skeleton" />
          <span className="approvals-loading-skeleton" />
        </div>
      )}

      {queueQuery.isError && (
        <div className="sched-inline-error" role="alert">
          <span>{queueQuery.error?.message || 'Failed to load approval queue.'}</span>
          <button
            type="button"
            className="maintenance-secondary-button ml-3"
            onClick={() => queueQuery.refetch()}
          >
            Retry
          </button>
        </div>
      )}

      {!queueQuery.isLoading && !queueQuery.isError && items.length === 0 && (
        <div className="approvals-empty" role="region" aria-label="Empty approval queue">
          <h3>No schedules in queue</h3>
          <p>There are currently no schedule runs with review status &ldquo;{statusFilter}&rdquo;.</p>
          <a href="/scheduling">Create a simulated schedule for review</a>
        </div>
      )}

      {!queueQuery.isLoading && !queueQuery.isError && items.length > 0 && (
        <>
          <div className="approvals-table-container">
            <table className="approvals-table" aria-label="Approval queue table">
              <thead>
                <tr>
                  <th scope="col">Schedule Run</th>
                  <th scope="col">Solver Status</th>
                  <th scope="col">Validation</th>
                  <th scope="col">Submitted By</th>
                  <th scope="col">Submitted At (Asia/Kolkata)</th>
                  <th scope="col">Review Status</th>
                  <th scope="col"><span className="sr-only">Actions</span></th>
                </tr>
              </thead>
              <tbody>
                {items.map((item) => (
                  <tr key={item.schedule_run_id}>
                    <td>
                      <strong>{item.name || 'Unnamed run'}</strong>
                      <div className="text-xs text-rs-muted font-mono">{item.schedule_run_id}</div>
                    </td>
                    <td>
                      <span className={`sched-status-chip sched-status-${String(item.solver_status || '').toLowerCase()}`}>
                        {item.solver_status || 'UNKNOWN'}
                      </span>
                    </td>
                    <td>
                      <span className={`sched-validation-chip ${item.validation_status === 'VALID' ? 'is-valid' : 'is-invalid'}`}>
                        {item.validation_status || 'NOT VALIDATED'}
                      </span>
                    </td>
                    <td>
                      <code>{item.submitted_by ? String(item.submitted_by).slice(0, 8) : '—'}</code>
                    </td>
                    <td>{formatIndiaDateTime(item.submitted_at)}</td>
                    <td>
                      <StatusChip status={item.review_status} />
                    </td>
                    <td>
                      <button
                        type="button"
                        className="maintenance-secondary-button"
                        onClick={() => setSelectedRunId(item.schedule_run_id)}
                      >
                        {mayDecide && item.review_status === 'SUBMITTED' ? 'Review' : 'Details'}
                      </button>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>

          <div className="approvals-pagination">
            <span>
              Showing {items.length} of {total} item{total !== 1 ? 's' : ''} (Page {page} of {totalPages})
            </span>
            <div className="approvals-pagination-controls">
              <button
                type="button"
                className="approvals-pagination-button"
                onClick={() => setPage((prev) => Math.max(1, prev - 1))}
                disabled={page <= 1}
              >
                Previous
              </button>
              <button
                type="button"
                className="approvals-pagination-button"
                onClick={() => setPage((prev) => Math.min(totalPages, prev + 1))}
                disabled={page >= totalPages}
              >
                Next
              </button>
            </div>
          </div>
        </>
      )}

      {selectedRunId && (
        <ApprovalDetailDrawer
          runId={selectedRunId}
          mayDecide={mayDecide}
          onClose={() => setSelectedRunId(null)}
        />
      )}
    </div>
  )
}
