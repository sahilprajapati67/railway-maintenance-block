import { useEffect, useMemo, useState } from 'react'
import { useCurrentUser } from '../../hooks/useMaintenance.js'
import StatusPill from '../../components/ui/StatusPill.jsx'
import DataBadge from '../../components/ui/DataBadge.jsx'
import DeptTag from '../../components/ui/DeptTag.jsx'
import {
  useScheduleConflicts,
  useScheduleRun,
  useScheduleTimeline,
  useSchedulingHistory,
  useUpdateConflictStatus,
} from '../../hooks/useScheduling.js'
import './conflicts.css'
import '../scheduling/scheduling.css'

const EMPTY_ITEMS = []
const CATEGORIES = [
  'Train occupancy overlap',
  'Track section overlap',
  'Crew/resource over-allocation',
  'Duration/window mismatch',
  'Missing route/traffic data',
  'Incompatible departmental task pairing',
  'Objective trade-off',
]
const SEVERITIES = ['CRITICAL', 'WARNING', 'INFO']
const STATUSES = ['OPEN', 'RESOLVED', 'DISMISSED']

function canWrite(role) {
  return role === 'PLANNER' || role === 'ADMIN'
}

function runLabel(run) {
  if (run?.solver_name === 'MANUAL_BASELINE_GREEDY') {
    return "Naive baseline — first-fit heuristic, not a real planner's schedule"
  }
  return run?.name || 'Schedule run'
}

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

function formatReferences(ids, findName) {
  if (!ids?.length) return '—'
  return ids.map((id) => findName(id) ?? id).join(', ')
}

function ConflictTable({ conflicts, onSelect }) {
  return (
    <div className="conflicts-table-scroll">
      <table className="conflicts-table">
        <thead>
          <tr>
            <th scope="col">Category</th>
            <th scope="col">Severity</th>
            <th scope="col">Affected task / train / section</th>
            <th scope="col">Time range (Asia/Kolkata)</th>
            <th scope="col">Explanation</th>
            <th scope="col">Suggested resolution</th>
            <th scope="col">Status</th>
            <th scope="col"><span className="sr-only">Details</span></th>
          </tr>
        </thead>
        <tbody>
          {conflicts.map((conflict) => (
            <tr key={conflict.id}>
              <td>{conflict.category ?? '—'}</td>
              <td><StatusPill status={conflict.severity} label={conflict.severity ?? 'Unknown'} /></td>
              <td>
                <span>{formatReferences(conflict.task_ids, (id) => conflict.task_labels?.[id])}</span>
                <span>{formatReferences(conflict.train_run_ids, (id) => conflict.train_labels?.[id])}</span>
                <span>{conflict.section_code ? <DeptTag code={conflict.section_code.split(' · ')[0]} /> : conflict.section_id ?? '—'}</span>
              </td>
              <td>{formatIndiaDateTime(conflict.starts_at)} – {formatIndiaDateTime(conflict.ends_at)}</td>
              <td>{conflict.description ?? conflict.reason_code ?? '—'}</td>
              <td>
                <span className="conflicts-heuristic-label">Heuristic suggestion — not authoritative</span>
                <span>{conflict.suggested_resolution ?? 'No suggestion available.'}</span>
              </td>
              <td><StatusPill status={conflict.status ?? 'OPEN'} /></td>
              <td>
                <button type="button" className="maintenance-secondary-button" onClick={() => onSelect(conflict.id)}>
                  Details
                </button>
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  )
}

function ConflictDetail({
  conflict,
  mayWrite,
  runApproved,
  onClose,
  onSave,
  saving,
  error,
  notice,
}) {
  const [status, setStatus] = useState(conflict.status ?? 'OPEN')
  const [comment, setComment] = useState(conflict.status_comment ?? '')

  useEffect(() => {
    setStatus(conflict.status ?? 'OPEN')
    setComment(conflict.status_comment ?? '')
  }, [conflict])

  const hardViolation = conflict.severity === 'CRITICAL'
    && conflict.conflict_type !== 'UNASSIGNED_TASK'
  const canDismiss = !hardViolation

  return (
    <div className="sched-overlay" role="presentation" onClick={onClose}>
      <aside
        className="sched-drawer conflicts-detail-drawer"
        role="dialog"
        aria-modal="true"
        aria-labelledby="conflict-detail-title"
        onClick={(event) => event.stopPropagation()}
      >
        <div className="sched-drawer-header">
          <div>
            <h2 id="conflict-detail-title">Conflict details</h2>
            <DataBadge type="SIMULATED" />
          </div>
          <button type="button" className="maintenance-secondary-button" onClick={onClose}>Close</button>
        </div>
        <dl className="conflicts-detail-list">
          <div><dt>Category</dt><dd>{conflict.category ?? '—'}</dd></div>
          <div><dt>Severity</dt><dd>{conflict.severity ?? 'Unknown'}</dd></div>
          <div><dt>Status</dt><dd><StatusPill status={conflict.status ?? 'OPEN'} /></dd></div>
          <div><dt>Reason code</dt><dd>{conflict.reason_code ?? '—'}</dd></div>
          <div><dt>Conflict type</dt><dd>{conflict.conflict_type ?? '—'}</dd></div>
          <div><dt>Affected tasks</dt><dd>{(conflict.task_ids ?? []).join(', ') || '—'}</dd></div>
          <div><dt>Affected train runs</dt><dd>{(conflict.train_run_ids ?? []).join(', ') || '—'}</dd></div>
          <div><dt>Section</dt><dd>{conflict.section_code ?? conflict.section_id ?? '—'}</dd></div>
          <div><dt>Time range (Asia/Kolkata)</dt><dd>{formatIndiaDateTime(conflict.starts_at)} – {formatIndiaDateTime(conflict.ends_at)}</dd></div>
          <div><dt>Explanation</dt><dd>{conflict.description ?? '—'}</dd></div>
          <div>
            <dt>Suggested resolution</dt>
            <dd>
              <span className="conflicts-heuristic-label">Heuristic suggestion — not authoritative</span>
              {conflict.suggested_resolution ?? 'No suggestion available.'}
            </dd>
          </div>
          {conflict.status_comment && <div><dt>Latest comment</dt><dd>{conflict.status_comment}</dd></div>}
          {conflict.status_updated_at && <div><dt>Last updated</dt><dd>{formatIndiaDateTime(conflict.status_updated_at)}</dd></div>}
        </dl>
        {mayWrite && (
          <form
            className="conflicts-triage-form"
            onSubmit={(event) => {
              event.preventDefault()
              onSave({ status, comment })
            }}
          >
            <h3>Update triage status</h3>
            {runApproved && <p role="status">Status changes are disabled for APPROVED runs.</p>}
            {hardViolation && <p role="status">CRITICAL hard violations cannot be dismissed.</p>}
            <label className="sched-field">
              <span>Status</span>
              <select
                value={status}
                onChange={(event) => setStatus(event.target.value)}
                disabled={runApproved}
              >
                {STATUSES.filter((item) => item !== 'DISMISSED' || canDismiss).map((item) => (
                  <option value={item} key={item}>{item}</option>
                ))}
              </select>
            </label>
            <label className="sched-field">
              <span>Comment {status === 'DISMISSED' ? '(required)' : '(optional)'}</span>
              <textarea
                value={comment}
                maxLength={1000}
                onChange={(event) => setComment(event.target.value)}
                disabled={runApproved}
              />
            </label>
            {error && <p className="sched-inline-error" role="alert">{error}</p>}
            {notice && <p role="status">{notice}</p>}
            <button
              type="submit"
              className="maintenance-primary-button"
              disabled={
                saving
                || runApproved
                || status === conflict.status
                || (status === 'DISMISSED' && !comment.trim())
              }
            >
              {saving ? 'Saving…' : 'Save status'}
            </button>
          </form>
        )}
      </aside>
    </div>
  )
}

export default function ConflictsPage() {
  const [selectedRunId, setSelectedRunId] = useState('')
  const [selectedConflictId, setSelectedConflictId] = useState('')
  const [category, setCategory] = useState('')
  const [severity, setSeverity] = useState('')
  const [status, setStatus] = useState('')
  const [actionError, setActionError] = useState('')
  const [actionNotice, setActionNotice] = useState('')
  const [selectedConflictError, setSelectedConflictError] = useState('')
  const userQuery = useCurrentUser()
  const historyQuery = useSchedulingHistory('', true)
  const runs = historyQuery.data?.items ?? EMPTY_ITEMS
  const latestValidRun = runs.find((run) => (
    ['OPTIMAL', 'FEASIBLE'].includes(run.status)
    && run.validation_status === 'VALID'
  ))
  const activeRunId = selectedRunId || latestValidRun?.schedule_run_id || runs[0]?.schedule_run_id || ''
  const runQuery = useScheduleRun(activeRunId)
  const timelineQuery = useScheduleTimeline(activeRunId, Boolean(activeRunId))
  const filters = useMemo(() => ({ category, severity, status }), [category, severity, status])
  const conflictsQuery = useScheduleConflicts(activeRunId, filters)
  const updateMutation = useUpdateConflictStatus(activeRunId)
  const conflicts = conflictsQuery.data?.items ?? EMPTY_ITEMS
  const selectedConflict = conflicts.find((item) => item.id === selectedConflictId)
  const mayWrite = canWrite(userQuery.data?.role)
  const runApproved = runQuery.data?.review_status === 'APPROVED'

  useEffect(() => {
    if (!selectedRunId && (latestValidRun || runs.length)) {
      setSelectedRunId(latestValidRun?.schedule_run_id ?? runs[0]?.schedule_run_id ?? '')
    }
  }, [latestValidRun, runs, selectedRunId])

  useEffect(() => {
    if (selectedConflictId && !conflicts.some((item) => item.id === selectedConflictId)) {
      setSelectedConflictId('')
    }
  }, [conflicts, selectedConflictId])

  const timeline = timelineQuery.data
  const sectionNameById = useMemo(() => new Map(
    (timeline?.sections ?? []).map((section) => [section.id, `${section.code} · ${section.name}`]),
  ), [timeline])
  const trainNumberById = useMemo(() => new Map(
    (timeline?.occupancies ?? []).map((item) => [item.train_run_id, item.train_number]),
  ), [timeline])
  const enrichedConflicts = useMemo(() => conflicts.map((conflict) => ({
    ...conflict,
    section_code: sectionNameById.get(conflict.section_id),
    task_labels: Object.fromEntries((conflict.task_ids ?? []).map((id) => [id, id])),
    train_labels: Object.fromEntries((conflict.train_run_ids ?? []).map((id) => [
      id,
      trainNumberById.has(id) ? `Train ${trainNumberById.get(id)}` : id,
    ])),
  })), [conflicts, sectionNameById, trainNumberById])
  const enrichedSelectedConflict = enrichedConflicts.find((item) => item.id === selectedConflictId)

  async function saveConflictStatus({ status: nextStatus, comment: nextComment }) {
    setSelectedConflictError('')
    setActionNotice('')
    try {
      const response = await updateMutation.mutateAsync({
        conflictId: selectedConflictId,
        payload: { status: nextStatus, comment: nextComment },
      })
      setActionNotice(response.message ?? 'Conflict triage status updated.')
      setActionError('')
    } catch (error) {
      setSelectedConflictError(error.message || 'The conflict status could not be updated.')
    }
  }

  return (
    <main className="maintenance-page conflicts-page">
      <header className="maintenance-page-header">
        <div>
          <p className="maintenance-eyebrow">SIMULATED · conflict triage</p>
          <h1>Conflicts</h1>
          <p>Review run conflicts and heuristic suggestions. Run validity and review status remain separate from triage.</p>
        </div>
        <DataBadge type="SIMULATED" />
      </header>

      <section className="sched-panel conflicts-run-panel" aria-label="Conflict run and filters">
        <label className="sched-field">
          <span>Schedule run</span>
          <select
            value={activeRunId}
            onChange={(event) => {
              setSelectedRunId(event.target.value)
              setSelectedConflictId('')
            }}
            disabled={!runs.length}
          >
            {runs.map((run) => (
              <option key={run.schedule_run_id} value={run.schedule_run_id}>
                {runLabel(run)}
                {' · '}{run.status}
              </option>
            ))}
          </select>
        </label>
        <label className="sched-field">
          <span>Category</span>
          <select value={category} onChange={(event) => setCategory(event.target.value)}>
            <option value="">All categories</option>
            {CATEGORIES.map((item) => <option value={item} key={item}>{item}</option>)}
          </select>
        </label>
        <label className="sched-field">
          <span>Severity</span>
          <select value={severity} onChange={(event) => setSeverity(event.target.value)}>
            <option value="">All severities</option>
            {SEVERITIES.map((item) => <option value={item} key={item}>{item}</option>)}
          </select>
        </label>
        <label className="sched-field">
          <span>Status</span>
          <select value={status} onChange={(event) => setStatus(event.target.value)}>
            <option value="">All statuses</option>
            {STATUSES.map((item) => <option value={item} key={item}>{item}</option>)}
          </select>
        </label>
      </section>

      {historyQuery.isLoading && <div role="status"><span className="sr-only">Loading schedule runs…</span><span className="conflicts-loading-skeleton" /><span className="conflicts-loading-skeleton" /></div>}
      {historyQuery.isError && <div className="sched-inline-error" role="alert"><span>{historyQuery.error.message}</span><button type="button" onClick={() => historyQuery.refetch()}>Retry loading runs</button></div>}
      {!historyQuery.isLoading && !historyQuery.isError && !runs.length && (
        <section className="sched-panel"><p>No schedule runs are available yet.</p><a href="/scheduling">Create a simulated schedule run</a></section>
      )}
      {activeRunId && (
        <section className="sched-panel conflicts-results-panel" aria-label="Run conflicts">
          <div className="conflicts-results-header">
            <div>
              <h2>{runLabel(runQuery.data) || 'Run conflicts'}</h2>
              {runQuery.data && (
                <p>Run status: {runQuery.data.status} · Validation: {runQuery.data.validation_status ?? 'Unknown'} · Review: {runQuery.data.review_status ?? 'Not reviewed'}</p>
              )}
            </div>
            {!mayWrite && <span className="conflicts-readonly-label">Read-only role</span>}
          </div>
          {runQuery.isError && <div className="sched-inline-error" role="alert"><span>{runQuery.error.message}</span><button type="button" onClick={() => runQuery.refetch()}>Retry run details</button></div>}
          {timelineQuery.isError && <div className="sched-inline-error" role="alert"><span>{timelineQuery.error.message}</span><button type="button" onClick={() => timelineQuery.refetch()}>Retry timeline</button></div>}
          {conflictsQuery.isLoading && <div role="status"><span className="sr-only">Loading conflicts…</span><span className="conflicts-loading-skeleton" /><span className="conflicts-loading-skeleton" /></div>}
          {conflictsQuery.isError && <div className="sched-inline-error" role="alert"><span>{conflictsQuery.error.message}</span><button type="button" onClick={() => conflictsQuery.refetch()}>Retry conflicts</button></div>}
          {actionError && <p className="sched-inline-error" role="alert">{actionError}</p>}
          {actionNotice && <p role="status">{actionNotice}</p>}
          {!conflictsQuery.isLoading && !conflictsQuery.isError && !enrichedConflicts.length && (
            <p className="conflicts-empty">No conflicts in this run. <a href="/scheduling">Review or create a schedule</a></p>
          )}
          {!conflictsQuery.isLoading && !conflictsQuery.isError && enrichedConflicts.length > 0 && (
            <ConflictTable conflicts={enrichedConflicts} onSelect={setSelectedConflictId} />
          )}
        </section>
      )}

      {selectedConflict && enrichedSelectedConflict && (
        <ConflictDetail
          key={selectedConflict.id}
          conflict={enrichedSelectedConflict}
          mayWrite={mayWrite}
          runApproved={runApproved}
          onClose={() => {
            setSelectedConflictId('')
            setSelectedConflictError('')
            setActionNotice('')
          }}
          onSave={saveConflictStatus}
          saving={updateMutation.isPending}
          error={selectedConflictError}
          notice={actionNotice}
        />
      )}
    </main>
  )
}
