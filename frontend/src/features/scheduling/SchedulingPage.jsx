import { useEffect, useMemo, useState } from 'react'
import { useCurrentUser } from '../../hooks/useMaintenance.js'
import {
  useCreateScheduleRun,
  useCreateNaiveBaseline,
  useScheduleAssignments,
  useScheduleConflicts,
  useScheduleRun,
  useScheduleTimeline,
  useScheduleUnassigned,
  useSchedulingCorridors,
  useSchedulingHistory,
  useSchedulingReferences,
  useSaveScheduleDraft,
  useSubmitScheduleRun,
  useValidateScheduleRun,
} from '../../hooks/useScheduling.js'
import { useScenarioServiceDate } from '../../hooks/useDashboard.js'
import SchedulingTools from './SchedulingTools.jsx'
import StatusPill from '../../components/ui/StatusPill.jsx'
import DataBadge from '../../components/ui/DataBadge.jsx'
import DeptTag from '../../components/ui/DeptTag.jsx'
import './scheduling.css'

const HORIZON_DAYS = { DAY: 1, WEEK: 7, MONTH: 31 }
const EMPTY_ITEMS = []
const BONUS_HELP = 'Optional. Integer bonus added to the objective for each scheduled overdue (or CRITICAL-band) task, in the same units as the priority weight. Blank uses the default (10).'
const SETTINGS_DEFAULTS = {
  time_limit_seconds: '15',
  priority: '100',
  disruption: '30',
  block_fragmentation: '15',
  overdue_bonus: '',
  critical_bonus: '',
}
const REASON_COPY = {
  OPTIMISER_TRADEOFF: 'Individually feasible, but not selected by the proven optimal allocation. This is an objective trade-off, not a single hard blocker.',
  SOLVER_LIMIT_REACHED: 'The solver found a valid plan but stopped before proving an optimal placement. The exact blocking cause is not established.',
  UNKNOWN: 'The available evidence does not establish one exact blocking cause. Multiple constraints may contribute.',
}
const DEPARTMENT_COLORS = {
  ENG: 'engineering',
  TRD: 'traction',
  SNT: 'signalling',
}

function canWrite(role) {
  return role === 'PLANNER' || role === 'ADMIN'
}

function displayRunName(run) {
  return run?.solver_name === 'MANUAL_BASELINE_GREEDY'
    ? "Naive baseline — first-fit heuristic, not a real planner's schedule"
    : run?.name || 'Schedule run'
}

function isValidRun(run) {
  return Boolean(
    run
    && ['OPTIMAL', 'FEASIBLE'].includes(run.status)
    && run.validation_status === 'VALID'
    && run.validation?.is_valid,
  )
}

function planningRange(date, horizon) {
  const [year, month, day] = date.split('-').map(Number)
  const start = new Date(Date.UTC(year, month - 1, day, -5, -30))
  const end = new Date(start.getTime() + HORIZON_DAYS[horizon] * 24 * 60 * 60 * 1000)
  return { start: start.toISOString(), end: end.toISOString() }
}

function formatIndiaDateTime(value, options = {}) {
  if (!value) return '—'
  return new Intl.DateTimeFormat('en-IN', {
    timeZone: 'Asia/Kolkata',
    day: '2-digit',
    month: 'short',
    year: 'numeric',
    hour: '2-digit',
    minute: '2-digit',
    hour12: false,
    ...options,
  }).format(new Date(value))
}

function formatRuntime(value) {
  return Number.isFinite(Number(value)) ? `${Number(value).toLocaleString()} ms` : '—'
}

function runStateMessage(run) {
  if (!run) return 'Schedule details are not available.'
  if (run.validation_status === 'INVALID' || run.status === 'FAILED') {
    return 'Validation failed. No assignments are shown as a valid plan.'
  }
  if (run.status === 'INFEASIBLE') return 'The solver proved no feasible schedule exists for this input.'
  if (run.status === 'UNKNOWN') return 'The solver could not determine a feasible schedule within the available search.'
  if (run.status === 'MODEL_INVALID') return 'The solver rejected the scheduling model. No valid schedule is available.'
  return 'No valid schedule is available for this run.'
}

function validationFieldErrors(error) {
  const fields = {}
  const knownFields = [
    'time_limit_seconds',
    'priority',
    'disruption',
    'block_fragmentation',
    'overdue_bonus',
    'critical_bonus',
  ]
  for (const detail of error?.details ?? []) {
    const location = Array.isArray(detail?.loc) ? detail.loc.join('.') : ''
    const message = detail?.msg ?? detail?.message
    const field = knownFields.find((name) => location.includes(name) || String(message ?? '').includes(name))
    if (field && message) fields[field] = String(message).replace(/^Value error,\s*/i, '')
  }
  return fields
}

function StatusChip({ status, validationStatus }) {
  const valid = ['OPTIMAL', 'FEASIBLE'].includes(status) && validationStatus === 'VALID'
  const label = validationStatus === 'INVALID' && status !== 'FAILED' ? 'INVALID' : status ?? 'UNKNOWN'
  return (
    <span
      className={`sched-status-chip ${valid ? `sched-status-${status.toLowerCase()}` : 'sched-status-invalid'}`}
      title={status === 'FEASIBLE' ? 'Valid schedule found; optimality not proven' : undefined}
    >
      {label}
    </span>
  )
}

function OptimizationDrawer({ settings, onChange, onClose, fieldErrors }) {
  const fields = [
    ['priority', 'Priority weight'],
    ['disruption', 'Train disruption weight'],
    ['block_fragmentation', 'Block fragmentation weight'],
    ['overdue_bonus', 'Overdue bonus'],
    ['critical_bonus', 'CRITICAL-band bonus'],
  ]
  return (
    <div
      className="sched-overlay"
      role="presentation"
      onMouseDown={(event) => {
        if (event.target === event.currentTarget) onClose()
      }}
    >
      <aside className="sched-drawer" role="dialog" aria-modal="true" aria-labelledby="sched-settings-title">
        <header className="sched-drawer-header">
          <div>
            <p className="sched-eyebrow">ADVANCED CONTROLS</p>
            <h2 id="sched-settings-title">Optimisation settings</h2>
          </div>
          <button type="button" className="sched-close-button" aria-label="Close settings" onClick={onClose}>×</button>
        </header>
        <label className="sched-field">
          <span>Solver time limit (seconds) · up to 30 seconds</span>
          <input
            type="number"
            min="1"
            step="1"
            value={settings.time_limit_seconds}
            aria-invalid={Boolean(fieldErrors.time_limit_seconds)}
            aria-describedby={fieldErrors.time_limit_seconds ? 'sched-error-time-limit' : undefined}
            onChange={(event) => onChange('time_limit_seconds', event.target.value)}
          />
          {fieldErrors.time_limit_seconds && <small id="sched-error-time-limit" className="sched-field-error" role="alert">{fieldErrors.time_limit_seconds}</small>}
        </label>
        <div className="sched-settings-grid">
          {fields.map(([name, label]) => (
            <label className="sched-field" key={name}>
              <span>{label}</span>
              <input
                type="number"
                min="0"
                step="1"
                value={settings[name]}
                aria-invalid={Boolean(fieldErrors[name])}
                aria-describedby={fieldErrors[name] ? `sched-error-${name}` : undefined}
                onChange={(event) => onChange(name, event.target.value)}
              />
              {fieldErrors[name] && <small id={`sched-error-${name}`} className="sched-field-error" role="alert">{fieldErrors[name]}</small>}
            </label>
          ))}
        </div>
        <p className="sched-help-text">{BONUS_HELP}</p>
        <p className="sched-settings-note">Blank bonus fields are omitted from the request; entering 0 explicitly disables that bonus.</p>
        <div className="sched-drawer-actions">
          <button type="button" className="maintenance-secondary-button" onClick={onClose}>Done</button>
        </div>
      </aside>
    </div>
  )
}

function makeRequestPayload({ corridorId, date, horizon, settings }) {
  const range = planningRange(date, horizon)
  const objectiveWeights = {
    priority: Number(settings.priority),
    disruption: Number(settings.disruption),
    block_fragmentation: Number(settings.block_fragmentation),
  }
  if (settings.overdue_bonus !== '') objectiveWeights.overdue_bonus = Number(settings.overdue_bonus)
  if (settings.critical_bonus !== '') objectiveWeights.critical_bonus = Number(settings.critical_bonus)
  const payload = {
    corridor_id: corridorId,
    planning_start_at: range.start,
    planning_end_at: range.end,
    planning_horizon: horizon,
    objective_weights: objectiveWeights,
  }
  if (settings.time_limit_seconds !== '') {
    payload.time_limit_seconds = Number(settings.time_limit_seconds)
  }
  return payload
}

function RunSummary({ run }) {
  const valid = isValidRun(run)
  return (
    <section className="sched-run-summary" aria-label="Schedule run result">
      <div className="sched-run-heading">
        <div>
          <p className="sched-eyebrow">RUN RESULT</p>
          <h2>{displayRunName(run)}</h2>
          <p className="sched-run-meta">Created {formatIndiaDateTime(run.created_at)}</p>
        </div>
        <div className="sched-run-badges">
          <StatusChip status={run.status} validationStatus={run.validation_status} />
          <span className={`sched-validation-chip ${valid ? 'is-valid' : 'is-invalid'}`}>
            {run.validation_status ?? 'NOT VALIDATED'}
          </span>
          <DataBadge type="SIMULATED" />
        </div>
      </div>
      <div className="sched-stat-grid">
        <div><span>Solver time</span><strong>{formatRuntime(run.solve_time_ms)}</strong></div>
        <div><span>Total time</span><strong>{formatRuntime(run.total_time_ms)}</strong></div>
        <div><span>Scheduled</span><strong>{run.scheduled_task_count ?? 0}</strong></div>
        <div><span>Unassigned</span><strong>{run.unassigned_task_count ?? 0}</strong></div>
      </div>
      <p className="sched-disclaimer">
        {run.demo_disclaimer || 'Proposed demo schedule — requires authorised operational review.'}
      </p>
    </section>
  )
}

function assignCardRows(assignments) {
  const ends = []
  return [...assignments]
    .sort((left, right) => new Date(left.starts_at) - new Date(right.starts_at))
    .map((assignment) => {
      const start = new Date(assignment.starts_at).getTime()
      let row = ends.findIndex((end) => end <= start)
      if (row === -1) row = ends.length
      ends[row] = new Date(assignment.ends_at).getTime()
      return { ...assignment, visualRow: row }
    })
}

function positionStyle(start, end, rangeStart, rangeEnd) {
  const total = rangeEnd - rangeStart
  const startTime = Math.max(rangeStart, new Date(start).getTime())
  const endTime = Math.min(rangeEnd, new Date(end).getTime())
  if (total <= 0 || endTime <= startTime) return { display: 'none' }
  const left = ((startTime - rangeStart) / total) * 100
  const width = Math.max(((endTime - startTime) / total) * 100, 0.25)
  return { left: `${left}%`, width: `${width}%` }
}

function Timeline({
  timeline,
  assignments,
  baselineAssignments,
  sections,
  taskById,
  departmentById,
  onSelect,
}) {
  const rangeStart = new Date(timeline.planning_start_at).getTime()
  const rangeEnd = new Date(timeline.planning_end_at).getTime()
  const dayCount = Math.max(1, Math.ceil((rangeEnd - rangeStart) / (24 * 60 * 60 * 1000)))
  const timelineWidth = dayCount === 1 ? 960 : dayCount * 230
  const sectionById = new Map(sections.map((section) => [section.id, section]))
  const laneModels = [...timeline.sections]
    .sort((left, right) => left.display_order - right.display_order)
    .map((timelineSection) => {
      const sectionId = timelineSection.id
      const laneAssignments = assignCardRows(
        assignments.filter((item) => item.section_id === sectionId),
      )
      const laneBaselineAssignments = assignCardRows(
        baselineAssignments.filter((item) => item.section_id === sectionId),
      )
      const rowCount = Math.max(
        1,
        ...laneAssignments.map((item) => item.visualRow + 1),
        ...laneBaselineAssignments.map((item) => item.visualRow + 1),
      )
      return {
        sectionId,
        section: {
          ...sectionById.get(sectionId),
          ...timelineSection,
          section_code: timelineSection.code,
        },
        assignments: laneAssignments,
        baselineAssignments: laneBaselineAssignments,
        rowCount,
        windows: timeline.candidate_windows.filter(
          (item) => item.section_id === sectionId,
        ),
        occupancies: timeline.occupancies.filter(
          (item) => item.section_id === sectionId,
        ),
      }
    })
  const dayTicks = Array.from({ length: dayCount }, (_, index) => {
    const tickTime = new Date(rangeStart + index * 24 * 60 * 60 * 1000)
    return {
      label: tickTime.toLocaleDateString('en-IN', { timeZone: 'Asia/Kolkata', day: '2-digit', month: 'short' }),
      position: (index / dayCount) * 100,
    }
  })
  const hourTicks = Array.from({ length: 7 }, (_, index) => ({
    label: `${String(index * 4).padStart(2, '0')}:00`,
    position: (index / 6) * 100,
  }))

  return (
    <div className="sched-timeline-scroll" tabIndex={0} aria-label="Horizontally scrollable schedule timeline">
      <div className="sched-timeline-canvas" style={{ width: `${timelineWidth + 172}px` }}>
        <div className="sched-axis-row">
          <div className="sched-section-label sched-axis-label">SECTION</div>
          <div className="sched-axis-track" style={{ width: `${timelineWidth}px` }}>
            {(dayCount === 1 ? hourTicks : dayTicks).map((tick) => (
              <span key={tick.label} className="sched-axis-tick" style={{ left: `${tick.position}%` }}>
                {tick.label}
              </span>
            ))}
            {dayCount > 1 && <span className="sched-axis-end">End</span>}
          </div>
        </div>
        {laneModels.map((lane) => (
          <div className="sched-lane-row" key={lane.sectionId}>
            <div className="sched-section-label">
              <strong>{lane.section?.section_code ?? lane.sectionId.slice(0, 8)}</strong>
              <StatusPill status={lane.section?.status ?? 'SIMULATED'} label={lane.section?.status ?? 'SIMULATED'} />
            </div>
            <div
              className="sched-lane-track"
              style={{
                width: `${timelineWidth}px`,
                minHeight: `${Math.max(58, lane.rowCount * 36 + 12)}px`,
              }}
            >
              {lane.windows.map((window) => (
                <div
                  key={window.window_id}
                  className="sched-window-interval"
                  style={positionStyle(window.starts_at, window.ends_at, rangeStart, rangeEnd)}
                  title={`Candidate maintenance window · ${formatIndiaDateTime(window.starts_at)}–${formatIndiaDateTime(window.ends_at)} IST`}
                  aria-label="Candidate maintenance window"
                />
              ))}
              {lane.occupancies.map((occupancy, index) => (
                <div
                  key={`${occupancy.train_run_id}-${index}`}
                  className="sched-occupancy-interval"
                  style={positionStyle(occupancy.buffered_starts_at, occupancy.buffered_ends_at, rangeStart, rangeEnd)}
                  title={`SIMULATED ${occupancy.train_number ?? occupancy.train_run_id}${occupancy.high_impact ? ' · high-impact proxy' : ''} · raw ${formatIndiaDateTime(occupancy.raw_starts_at)}–${formatIndiaDateTime(occupancy.raw_ends_at)} IST · buffered ${formatIndiaDateTime(occupancy.buffered_starts_at)}–${formatIndiaDateTime(occupancy.buffered_ends_at)} IST`}
                  aria-label={`SIMULATED train occupancy ${occupancy.train_number ?? occupancy.train_run_id}`}
                />
              ))}
              {lane.baselineAssignments.map((assignment) => (
                <div
                  key={`baseline-${assignment.id}`}
                  className="sched-assignment-outline"
                  style={{
                    ...positionStyle(assignment.starts_at, assignment.ends_at, rangeStart, rangeEnd),
                    top: `${6 + assignment.visualRow * 36}px`,
                  }}
                  title={`Baseline position · ${assignment.task_code ?? assignment.task_id} · ${formatIndiaDateTime(assignment.starts_at)}–${formatIndiaDateTime(assignment.ends_at)} IST`}
                  aria-hidden="true"
                />
              ))}
              {lane.assignments.map((assignment) => {
                const task = taskById.get(assignment.task_id)
                const department = departmentById.get(task?.department_id)
                const departmentCode = department?.code ?? '—'
                const colorClass = DEPARTMENT_COLORS[departmentCode] ?? 'other'
                const title = `${assignment.task_code} · ${task?.title ?? assignment.title} · ${departmentCode}`
                return (
                  <button
                    type="button"
                    key={assignment.id}
                    className={`sched-assignment-card sched-dept-${colorClass}`}
                    style={{
                      ...positionStyle(assignment.starts_at, assignment.ends_at, rangeStart, rangeEnd),
                      top: `${6 + assignment.visualRow * 36}px`,
                    }}
                    title={`${title} · ${formatIndiaDateTime(assignment.starts_at)}–${formatIndiaDateTime(assignment.ends_at)} IST`}
                    aria-label={`Inspect ${assignment.task_code}, ${departmentCode}, ${lane.section?.section_code ?? 'section'}`}
                    onClick={() => onSelect(assignment)}
                  >
                    <DeptTag code={departmentCode} className="sched-card-department" />
                    <span className="sched-card-code">{assignment.task_code}</span>
                  </button>
                )
              })}
            </div>
          </div>
        ))}
        {laneModels.length === 0 && <p className="sched-no-sections">No sections are available for this timeline.</p>}
      </div>
      <div className="sched-timeline-legend" aria-label="Timeline legend">
        <span><i className="legend-window" /> Candidate window</span>
        <span><i className="legend-occupancy" /> SIMULATED train occupancy</span>
        <span><i className="legend-eng" /> ENG</span>
        <span><i className="legend-trd" /> TRD</span>
        <span><i className="legend-snt" /> SNT</span>
      </div>
    </div>
  )
}

function TaskInspector({ assignment, task, department, section, resources, priority, onClose }) {
  const resourceCodes = assignment.assigned_resource_ids
    .map((id) => resources.get(id)?.resource_code ?? id.slice(0, 8))
    .join(', ')
  const priorityText = priority
    ? `${priority.priority_band} · ${Number(priority.score).toFixed(2)}`
    : task?.severity ?? 'Not returned'
  return (
    <div
      className="sched-overlay"
      role="presentation"
      onMouseDown={(event) => {
        if (event.target === event.currentTarget) onClose()
      }}
    >
      <aside className="sched-drawer" role="dialog" aria-modal="true" aria-labelledby="sched-inspector-title">
        <header className="sched-drawer-header">
          <div>
            <p className="sched-eyebrow">ASSIGNMENT INSPECTOR</p>
            <h2 id="sched-inspector-title">{assignment.task_code}</h2>
            <p className="sched-run-meta">{task?.title ?? assignment.title}</p>
          </div>
          <button type="button" className="sched-close-button" aria-label="Close assignment inspector" onClick={onClose}>×</button>
        </header>
        <dl className="sched-inspector-grid">
          <div><dt>Department</dt><dd>{department?.code ?? 'Not returned'}</dd></div>
          <div><dt>Section</dt><dd>{section?.section_code ?? 'Not returned'}</dd></div>
          <div><dt>Start (Asia/Kolkata)</dt><dd>{formatIndiaDateTime(assignment.starts_at)}</dd></div>
          <div><dt>End (Asia/Kolkata)</dt><dd>{formatIndiaDateTime(assignment.ends_at)}</dd></div>
          <div><dt>Resources</dt><dd>{resourceCodes || 'None assigned'}</dd></div>
          <div><dt>Priority</dt><dd>{priorityText}</dd></div>
          <div><dt>Compatible group</dt><dd>{task?.compatible_group_key || 'None'}</dd></div>
          <div><dt>Data source</dt><dd>SIMULATED / DERIVED</dd></div>
        </dl>
        <p className="sched-inspector-note">SIMULATED planning output; requires authorised operational review.</p>
      </aside>
    </div>
  )
}

function UnassignedPanel({ items, taskById, departmentById, departmentFilter, loading, error }) {
  const visibleItems = items.filter((item) => {
    if (!departmentFilter) return true
    const taskId = item.task_ids?.[0]
    return taskById.get(taskId)?.department_id === departmentFilter
  })
  return (
    <section className="sched-panel" aria-labelledby="sched-unassigned-title">
      <header className="sched-panel-header">
        <div>
          <p className="sched-eyebrow">TASKS NEEDING REVIEW</p>
          <h2 id="sched-unassigned-title">Unassigned tasks</h2>
        </div>
        <span className="sched-panel-count">{visibleItems.length}</span>
      </header>
      {loading && <p className="sched-panel-state" role="status">Loading unassigned tasks…</p>}
      {error && <p className="sched-inline-error" role="alert">{error}</p>}
      {!loading && !error && visibleItems.length === 0 && (
        <p className="sched-panel-state">No unassigned tasks for this department filter.</p>
      )}
      <ul className="sched-unassigned-list">
        {visibleItems.map((item) => {
          const taskId = item.task_ids?.[0]
          const task = taskById.get(taskId)
          const department = departmentById.get(task?.department_id)
          const reason = item.reason_code ?? 'UNKNOWN'
          return (
            <li key={item.id}>
              <div className="sched-unassigned-heading">
                <strong>{task?.task_code ?? taskId?.slice(0, 8) ?? 'Task'}</strong>
                <span>{department?.code ?? '—'}</span>
              </div>
              <p>{task?.title ?? 'Maintenance task'}</p>
              <span className="sched-reason-code">{reason.replaceAll('_', ' ')}</span>
              <p className="sched-reason-copy">
                {REASON_COPY[reason] ?? item.description ?? 'The available evidence does not establish one exact cause.'}
              </p>
              {item.suggested_resolution && (
                <small>
                  Heuristic: {item.suggested_resolution.replace(/^Heuristic:\s*/, '')}
                </small>
              )}
            </li>
          )
        })}
      </ul>
    </section>
  )
}

function RunHistory({ items, selectedRunId, onSelect, loading, error, onRetry }) {
  return (
    <section className="sched-panel" aria-labelledby="sched-history-title">
      <header className="sched-panel-header">
        <div>
          <p className="sched-eyebrow">RECENT ACTIVITY</p>
          <h2 id="sched-history-title">Run history</h2>
        </div>
        <span className="sched-panel-count">{items.length}</span>
      </header>
      {loading && <p className="sched-panel-state" role="status">Loading run history…</p>}
      {error && (
        <div className="sched-inline-error" role="alert">
          <span>{error}</span>
          <button type="button" className="maintenance-text-button" onClick={onRetry}>Retry</button>
        </div>
      )}
      {!loading && !error && items.length === 0 && (
        <p className="sched-panel-state">No schedule runs for this corridor yet. Generate a SIMULATED proposal to begin.</p>
      )}
      <ul className="sched-history-list">
        {items.map((run) => (
          <li key={run.schedule_run_id}>
            <button
              type="button"
              className={`sched-history-button ${selectedRunId === run.schedule_run_id ? 'is-selected' : ''}`}
              aria-current={selectedRunId === run.schedule_run_id ? 'true' : undefined}
              onClick={() => onSelect(run.schedule_run_id)}
            >
              <span className="sched-history-topline">
                <strong>{displayRunName(run)}</strong>
                <StatusChip status={run.status} validationStatus={run.validation_status} />
              </span>
              {run.created_at && (
                <span className="sched-history-meta">{formatIndiaDateTime(run.created_at)}</span>
              )}
              <span className="sched-history-meta">{run.scheduled_task_count ?? 0} scheduled · {run.unassigned_task_count ?? 0} unassigned</span>
            </button>
          </li>
        ))}
      </ul>
    </section>
  )
}

export default function SchedulingPage() {
  const [corridorId, setCorridorId] = useState('')
  const [planningDate, setPlanningDate] = useState('')
  const [horizon, setHorizon] = useState('DAY')
  const [settings, setSettings] = useState(SETTINGS_DEFAULTS)
  const [settingsOpen, setSettingsOpen] = useState(false)
  const [departmentFilter, setDepartmentFilter] = useState('')
  const [selectedRunId, setSelectedRunId] = useState('')
  const [selectedAssignment, setSelectedAssignment] = useState(null)
  const [comparisonBaselineId, setComparisonBaselineId] = useState('')
  const [comparisonRunId, setComparisonRunId] = useState('')
  const [showBaselineOutline, setShowBaselineOutline] = useState(false)
  const [fieldErrors, setFieldErrors] = useState({})
  const [actionError, setActionError] = useState('')
  const [actionNotice, setActionNotice] = useState('')
  const [createError, setCreateError] = useState('')

  const userQuery = useCurrentUser()
  const corridorsQuery = useSchedulingCorridors()
  const scenarioDateQuery = useScenarioServiceDate()
  const corridorList = corridorsQuery.data?.items ?? EMPTY_ITEMS
  const activeCorridorId = corridorId || corridorList[0]?.id || ''
  const requestDate = planningDate || scenarioDateQuery.data || ''
  useEffect(() => {
    if (!planningDate && scenarioDateQuery.data) {
      setPlanningDate(scenarioDateQuery.data)
    }
  }, [planningDate, scenarioDateQuery.data])
  const referencesQuery = useSchedulingReferences(activeCorridorId)
  const historyQuery = useSchedulingHistory(activeCorridorId)
  const historyItems = historyQuery.data?.items ?? EMPTY_ITEMS
  const activeRunId = selectedRunId || historyItems[0]?.schedule_run_id || ''
  const runQuery = useScheduleRun(activeRunId)
  const run = runQuery.data
  const validRun = isValidRun(run)
  const timelineQuery = useScheduleTimeline(activeRunId, validRun)
  const assignmentsQuery = useScheduleAssignments(activeRunId, validRun)
  const unassignedQuery = useScheduleUnassigned(activeRunId)
  const conflictsQuery = useScheduleConflicts(activeRunId)
  const createMutation = useCreateScheduleRun()
  const baselineMutation = useCreateNaiveBaseline()
  const validateMutation = useValidateScheduleRun()
  const saveMutation = useSaveScheduleDraft()
  const submitMutation = useSubmitScheduleRun()
  const comparisonBaselineQuery = useScheduleRun(comparisonBaselineId)
  const comparisonBaselineRun = comparisonBaselineQuery.data
  const baselineAssignmentsQuery = useScheduleAssignments(
    comparisonBaselineId,
    showBaselineOutline && isValidRun(comparisonBaselineRun),
  )

  const mayWrite = canWrite(userQuery.data?.role)
  const references = referencesQuery.data
  const allTasks = references?.tasks ?? EMPTY_ITEMS
  const tasksById = useMemo(() => new Map(allTasks.map((task) => [task.id, task])), [allTasks])
  const sections = references?.sections ?? EMPTY_ITEMS
  const departments = references?.departments ?? EMPTY_ITEMS
  const resources = references?.resources ?? EMPTY_ITEMS
  const departmentById = useMemo(() => new Map(departments.map((item) => [item.id, item])), [departments])
  const resourceById = useMemo(() => new Map(resources.map((item) => [item.id, item])), [resources])
  const assignments = assignmentsQuery.data?.items ?? []
  const baselineAssignments = baselineAssignmentsQuery.data?.items ?? EMPTY_ITEMS
  const unassignedItems = unassignedQuery.data?.items ?? []
  const visibleAssignments = assignments.filter((assignment) => (
    !departmentFilter || tasksById.get(assignment.task_id)?.department_id === departmentFilter
  ))
  const currentCorridor = corridorList.find((item) => item.id === activeCorridorId)
  const validateDisabled = validateMutation.isPending || !activeRunId
  const saveDisabled = saveMutation.isPending || !validRun
  const submitDisabled = submitMutation.isPending || !validRun || run?.review_status !== 'DRAFT'

  useEffect(() => {
    if (corridorId || !corridorList.length) return
    setCorridorId(corridorList[0].id)
  }, [corridorId, corridorList])

  useEffect(() => {
    if (!historyItems.length) {
      setComparisonBaselineId('')
      setComparisonRunId('')
      return
    }
    const defaultBaseline = historyItems.find((item) => (
      ['OPTIMAL', 'FEASIBLE'].includes(item.status)
      && item.validation_status === 'VALID'
    )) ?? historyItems[0]
    if (!historyItems.some((item) => item.schedule_run_id === comparisonBaselineId)) {
      setComparisonBaselineId(defaultBaseline.schedule_run_id)
    }
  }, [historyItems, comparisonBaselineId])

  useEffect(() => {
    if (!comparisonBaselineId) return
    if (
      comparisonRunId
      && comparisonRunId !== comparisonBaselineId
      && historyItems.some((item) => item.schedule_run_id === comparisonRunId)
    ) return
    const differentRun = activeRunId && activeRunId !== comparisonBaselineId
      ? activeRunId
      : historyItems.find((item) => item.schedule_run_id !== comparisonBaselineId)?.schedule_run_id
    setComparisonRunId(differentRun ?? '')
  }, [activeRunId, comparisonBaselineId, comparisonRunId, historyItems])

  function updateSetting(name, value) {
    setSettings((current) => ({ ...current, [name]: value }))
    setFieldErrors((current) => ({ ...current, [name]: undefined }))
  }

  async function generateSchedule(event) {
    event.preventDefault()
    setCreateError('')
    setActionError('')
    setActionNotice('')
    setFieldErrors({})
    try {
      const result = await createMutation.mutateAsync(
        makeRequestPayload({ corridorId: activeCorridorId, date: requestDate, horizon, settings }),
      )
      setSelectedRunId(result.schedule_run_id)
      setActionNotice('Schedule run created by the server.')
    } catch (error) {
      const errors = validationFieldErrors(error)
      setFieldErrors(errors)
      if (Object.keys(errors).length) setSettingsOpen(true)
      setCreateError(error.message || 'Schedule generation failed.')
    }
  }

  async function runNaiveBaseline() {
    setActionError('')
    setActionNotice('')
    try {
      const result = await baselineMutation.mutateAsync(
        makeRequestPayload({ corridorId: activeCorridorId, date: requestDate, horizon, settings }),
      )
      setSelectedRunId(result.schedule_run_id)
      setComparisonRunId(result.schedule_run_id)
      setActionNotice('Naive baseline run created by the server.')
    } catch (error) {
      setActionError(error.message || 'The naive baseline could not be created.')
    }
  }

  async function validateSchedule() {
    setActionError('')
    setActionNotice('')
    try {
      const result = await validateMutation.mutateAsync(activeRunId)
      setActionNotice(`Server validation completed: ${result.validation_status}.`)
    } catch (error) {
      setActionError(error.message || 'The server could not validate this run.')
    }
  }

  async function saveDraft() {
    setActionError('')
    setActionNotice('')
    try {
      const result = await saveMutation.mutateAsync(activeRunId)
      setActionNotice(`Server confirmed draft status: ${result.review_status}.`)
    } catch (error) {
      setActionError(error.message || 'The server could not save this draft.')
    }
  }

  async function submitSchedule() {
    if (!activeRunId) return
    setActionError('')
    setActionNotice('')
    try {
      const result = await submitMutation.mutateAsync(activeRunId)
      setActionNotice(`Server confirmed schedule submitted for review: ${result.review_status}.`)
    } catch (error) {
      setActionError(error.message || 'The server could not submit this schedule.')
    }
  }

  function selectCorridor(value) {
    setCorridorId(value)
    setSelectedRunId('')
    setSelectedAssignment(null)
    setActionError('')
    setActionNotice('')
  }

  const filteredUnassigned = unassignedItems.filter((item) => {
    if (!departmentFilter) return true
    return tasksById.get(item.task_ids?.[0])?.department_id === departmentFilter
  })

  return (
    <div className="scheduling-page">
      <header className="sched-page-header">
        <div>
          <p className="sched-eyebrow">SIMULATED PLANNING</p>
          <h1 className="text-page-heading text-rs-text font-bold">Block Scheduling</h1>
          <p className="sched-page-subtitle">Review candidate maintenance windows and generate a validated demo proposal.</p>
        </div>
        <DataBadge type="SIMULATED" />
      </header>

      <div className="sched-simulation-note">
        <span className="sched-simulated-dot" aria-hidden="true" />
        SIMULATED planning data only — this proposal is not a real block authorisation or safety approval.
      </div>

      <form className="sched-controls-card" onSubmit={generateSchedule}>
        <label className="sched-field sched-corridor-field">
          <span>Corridor</span>
          <select
            aria-label="Corridor"
            value={activeCorridorId}
            onChange={(event) => selectCorridor(event.target.value)}
            disabled={corridorsQuery.isLoading || !corridorList.length}
          >
            {!corridorList.length && <option value="">No corridors available</option>}
            {corridorList.map((corridor) => (
              <option key={corridor.id} value={corridor.id}>{corridor.code} · {corridor.name}</option>
            ))}
          </select>
        </label>
        <label className="sched-field">
          <span>Planning date</span>
          <input
            aria-label="Planning date"
            type="date"
            value={planningDate}
            onChange={(event) => setPlanningDate(event.target.value)}
            required
          />
          {scenarioDateQuery.isError && (
            <small className="sched-inline-error">
              Could not load the scenario service date. Choose a planning date manually.
            </small>
          )}
        </label>
        <label className="sched-field">
          <span>Horizon</span>
          <select aria-label="Horizon" value={horizon} onChange={(event) => setHorizon(event.target.value)}>
            {Object.keys(HORIZON_DAYS).map((value) => <option key={value} value={value}>{value}</option>)}
          </select>
        </label>
        {mayWrite && (
          <div className="sched-control-actions">
            <button type="button" className="maintenance-secondary-button" onClick={() => setSettingsOpen(true)}>
              Optimisation settings
            </button>
            <button
              type="submit"
              className="maintenance-primary-button"
              disabled={createMutation.isPending || !activeCorridorId || !requestDate || corridorsQuery.isLoading}
            >
              {createMutation.isPending ? 'Generating…' : 'Generate schedule'}
            </button>
            <button
              type="button"
              className="maintenance-secondary-button"
              disabled={baselineMutation.isPending || !activeCorridorId || !requestDate || corridorsQuery.isLoading}
              onClick={runNaiveBaseline}
              title="Naive baseline — first-fit heuristic, not a real planner's schedule"
            >
              {baselineMutation.isPending ? 'Running baseline…' : 'Run naive baseline'}
            </button>
          </div>
        )}
        {corridorsQuery.isError && <p className="sched-inline-error" role="alert">{corridorsQuery.error.message}</p>}
        {!corridorsQuery.isLoading && !corridorsQuery.isError && corridorList.length === 0 && (
          <p className="sched-panel-state">No corridor data is available from the backend. <a href="/data-simulation">Review data sources</a></p>
        )}
        {userQuery.isError && <p className="sched-inline-error" role="alert">{userQuery.error.message}</p>}
        {!mayWrite && userQuery.data?.role === 'REVIEWER' && (
          <p className="sched-read-only-note">Reviewer access · read-only</p>
        )}
        {!mayWrite && userQuery.data && userQuery.data.role !== 'REVIEWER' && (
          <p className="sched-read-only-note">Read-only access · schedule runs are restricted to planners and administrators.</p>
        )}
      </form>

      {mayWrite && (
        <div className="sched-settings-link-row">
          <button type="button" className="sched-settings-link" onClick={() => setSettingsOpen(true)}>
            Configure solver weights and bonuses
          </button>
        </div>
      )}

      {createError && (
        <section className="sched-inline-error sched-create-error" role="alert">
          <strong>Schedule generation failed</strong>
          <span>{createError}</span>
        </section>
      )}
      {actionError && <p className="sched-inline-error" role="alert">{actionError}</p>}
      {actionNotice && <p className="sched-inline-success" role="status">{actionNotice}</p>}

      <div className="sched-page-grid">
        <div className="sched-main-column">
          {runQuery.isLoading && (
            <section className="sched-loading-card" role="status">
              <span className="sched-spinner" aria-hidden="true" />
              Loading selected schedule run…
            </section>
          )}
          {runQuery.isError && (
            <section className="sched-error-card" role="alert">
              <h2>Schedule run could not be loaded</h2>
              <p>{runQuery.error.message}</p>
              <button type="button" className="maintenance-secondary-button" onClick={() => runQuery.refetch()}>Retry</button>
            </section>
          )}
          {!activeRunId && !runQuery.isLoading && !runQuery.isError && (
            <section className="sched-empty-card">
              <p className="sched-eyebrow">NO RUN SELECTED</p>
              <h2>{historyItems.length ? 'Select a schedule run' : 'No schedule proposal yet'}</h2>
              <p>{mayWrite ? 'Choose a saved run or generate a new SIMULATED schedule.' : 'A planner or administrator must create a proposal before it can be reviewed.'}</p>
              {!mayWrite && <a href="/">Return to dashboard</a>}
            </section>
          )}
          {run && (
            <>
              <RunSummary run={run} />
              {mayWrite && (
                <div className="sched-run-actions">
                  <button
                    type="button"
                    className="maintenance-secondary-button"
                    onClick={validateSchedule}
                    disabled={validateDisabled}
                  >
                    {validateMutation.isPending ? 'Validating…' : 'Validate'}
                  </button>
                  <button
                    type="button"
                    className="maintenance-primary-button"
                    onClick={saveDraft}
                    disabled={saveDisabled}
                    title={!validRun ? 'Only a valid OPTIMAL or FEASIBLE run can be saved as a draft.' : undefined}
                  >
                    {saveMutation.isPending ? 'Saving…' : 'Save draft'}
                  </button>
                  <button
                    type="button"
                    className="maintenance-primary-button"
                    onClick={submitSchedule}
                    disabled={submitDisabled}
                    title={
                      !validRun || run?.review_status !== 'DRAFT'
                        ? 'Only a valid OPTIMAL or FEASIBLE DRAFT run can be submitted for review.'
                        : undefined
                    }
                  >
                    {submitMutation.isPending ? 'Submitting…' : 'Submit for review'}
                  </button>
                </div>
              )}
              {run.status === 'FEASIBLE' && validRun && (
                <p className="sched-feasible-note" title="Valid schedule found; optimality not proven">
                  Valid schedule found; optimality not proven.
                </p>
              )}
              {!validRun && (
                <section className="sched-no-valid-card" role="alert">
                  <span className="sched-no-valid-icon" aria-hidden="true">!</span>
                  <div>
                    <h2>No valid schedule</h2>
                    <p>{runStateMessage(run)}</p>
                    <p>Assignments are withheld so an invalid or unproven result cannot be presented as a valid plan.</p>
                  </div>
                </section>
              )}
              {validRun && (timelineQuery.isLoading || assignmentsQuery.isLoading) && (
                <section className="sched-loading-card" role="status">
                  <span className="sched-spinner" aria-hidden="true" />
                  Loading stored timeline and assignments…
                </section>
              )}
              {validRun && (timelineQuery.isError || assignmentsQuery.isError) && (
                <section className="sched-error-card" role="alert">
                  <h2>Schedule timeline could not be loaded</h2>
                  <p>{timelineQuery.error?.message ?? assignmentsQuery.error?.message}</p>
                  <button
                    type="button"
                    className="maintenance-secondary-button"
                    onClick={() => {
                      timelineQuery.refetch()
                      assignmentsQuery.refetch()
                    }}
                  >
                    Retry timeline
                  </button>
                </section>
              )}
              {validRun && timelineQuery.data && assignmentsQuery.data && (
                <>
                  <section className="sched-timeline-panel" aria-labelledby="sched-timeline-title">
                    <header className="sched-panel-header sched-timeline-heading">
                      <div>
                        <p className="sched-eyebrow">{currentCorridor?.code ?? 'CORRIDOR'} · {run.configuration?.planning_horizon ?? horizon}</p>
                        <h2 id="sched-timeline-title">Section timeline</h2>
                        <p>{formatIndiaDateTime(timelineQuery.data.planning_start_at)} — {formatIndiaDateTime(timelineQuery.data.planning_end_at)} IST</p>
                      </div>
                      <span className="sched-data-pill">{timelineQuery.data.data_status}</span>
                    </header>
                    <Timeline
                      timeline={timelineQuery.data}
                      assignments={visibleAssignments}
                      baselineAssignments={showBaselineOutline ? baselineAssignments : EMPTY_ITEMS}
                      sections={sections}
                      taskById={tasksById}
                      departmentById={departmentById}
                      onSelect={setSelectedAssignment}
                    />
                  </section>
                  <section className="sched-filter-card" aria-label="Schedule filters">
                    <label className="sched-field">
                      <span>Department filter</span>
                      <select value={departmentFilter} onChange={(event) => setDepartmentFilter(event.target.value)}>
                        <option value="">All departments</option>
                        {departments.map((department) => (
                          <option key={department.id} value={department.id}>{department.code} · {department.name}</option>
                        ))}
                      </select>
                    </label>
                    <span>{visibleAssignments.length} of {assignments.length} assignments shown</span>
                  </section>
                </>
              )}
            </>
          )}
        </div>

        <aside className="sched-side-column">
          {activeRunId && (
            <UnassignedPanel
              items={filteredUnassigned}
              taskById={tasksById}
              departmentById={departmentById}
              departmentFilter={departmentFilter}
              loading={unassignedQuery.isLoading}
              error={unassignedQuery.isError ? unassignedQuery.error.message : ''}
            />
          )}
          {activeRunId && (
            <section className="sched-panel" aria-labelledby="sched-conflicts-title">
              <header className="sched-panel-header">
                <div>
                  <p className="sched-eyebrow">VALIDATION</p>
                  <h2 id="sched-conflicts-title">Conflict summary</h2>
                </div>
                <span className="sched-panel-count">{conflictsQuery.data?.total ?? 0}</span>
              </header>
              {conflictsQuery.isLoading && <p className="sched-panel-state" role="status">Loading conflict summary…</p>}
              {conflictsQuery.isError && <p className="sched-inline-error" role="alert">{conflictsQuery.error.message}</p>}
              {!conflictsQuery.isLoading && !conflictsQuery.isError && (
                <div className="sched-conflict-summary">
                  <span>Hard violations <strong>{run?.validation?.hard_constraint_violations ?? '—'}</strong></span>
                  <span>Persisted conflict records <strong>{conflictsQuery.data?.total ?? 0}</strong></span>
                  <p>Unassigned-task reasons explain planning outcomes; they are not all hard violations.</p>
                </div>
              )}
            </section>
          )}
          <RunHistory
            items={historyItems}
            selectedRunId={activeRunId}
            onSelect={(runId) => {
              setSelectedRunId(runId)
              setSelectedAssignment(null)
              setActionError('')
              setActionNotice('')
            }}
            loading={historyQuery.isLoading}
            error={historyQuery.isError ? historyQuery.error.message : ''}
            onRetry={() => historyQuery.refetch()}
          />
        </aside>
      </div>

      <SchedulingTools
        runs={historyItems}
        activeRunId={activeRunId}
        references={references}
        baselineRunId={comparisonBaselineId}
        onBaselineRunChange={setComparisonBaselineId}
        comparisonRunId={comparisonRunId}
        onComparisonRunChange={setComparisonRunId}
        onRunCreated={(runId) => {
          setSelectedRunId(runId)
          setComparisonRunId(runId)
          setActionNotice('What-if run created by the server.')
        }}
        mayWrite={mayWrite}
        showBaselineOutline={showBaselineOutline}
        onShowBaselineOutlineChange={setShowBaselineOutline}
      />

      {settingsOpen && mayWrite && (
        <OptimizationDrawer
          settings={settings}
          onChange={updateSetting}
          onClose={() => setSettingsOpen(false)}
          fieldErrors={fieldErrors}
        />
      )}
      {selectedAssignment && (
        <TaskInspector
          assignment={selectedAssignment}
          task={tasksById.get(selectedAssignment.task_id)}
          department={departmentById.get(tasksById.get(selectedAssignment.task_id)?.department_id)}
          section={sections.find((item) => item.id === selectedAssignment.section_id)}
          resources={resourceById}
          priority={timelineQuery.data?.priorities?.[selectedAssignment.task_id]}
          onClose={() => setSelectedAssignment(null)}
        />
      )}
    </div>
  )
}
