import { useEffect, useMemo, useState } from 'react'
import {
  useCompareScheduleRuns,
  useCreateScheduleWhatIf,
  useScheduleAssignments,
  useScheduleMetrics,
  useScheduleRun,
  useScheduleTimeline,
  useScheduleUnassigned,
} from '../../hooks/useScheduling.js'

const EMPTY_ITEMS = []
const CHANGE_KINDS = [
  ['TRAIN_DELAY_ADJUSTMENT', 'Train delay adjustment'],
  ['TASK_DURATION_CHANGE', 'Task duration change'],
  ['RESOURCE_UNAVAILABLE', 'Resource unavailable'],
  ['WINDOW_CLOSED', 'Window closed'],
  ['TASK_PRIORITY_CHANGE', 'Task priority change'],
]

const METRICS = [
  ['scheduled_count', 'Scheduled', 'Count of persisted task assignments.'],
  ['unassigned_count', 'Unassigned', 'Eligible task count minus scheduled task count.'],
  ['priority_weighted_coverage', 'Priority-weighted coverage', 'Scheduled priority sum divided by eligible priority sum; zero when the denominator is zero.'],
  ['distinct_blocks', 'Blocks', 'Count of distinct persisted block IDs used by assignments.'],
  ['hard_violations', 'Hard violations', 'Count of hard validator conflicts; UNASSIGNED_TASK reasons are excluded.'],
  ['conflict_count', 'Conflicts', 'Count of all persisted conflict records.'],
  ['train_disruption_proxy_minutes', 'Disruption proxy (minutes)', 'Sum of max(0, 15 − nearest raw occupancy edge distance in minutes) per scheduled task.'],
  ['asset_availability_pct', 'Asset availability', 'Availability formula from stored asset exposure intervals, clamped to 0–100.'],
  ['solve_time_ms', 'Solver time (ms)', 'Sum of CP-SAT Solve() call durations only.'],
]

function isValidRun(run) {
  return Boolean(
    run
    && ['OPTIMAL', 'FEASIBLE'].includes(run.status)
    && run.validation_status === 'VALID'
    && run.validation?.is_valid,
  )
}

function runLabel(run) {
  if (run?.solver_name === 'MANUAL_BASELINE_GREEDY') {
    return "Naive baseline — first-fit heuristic, not a real planner's schedule"
  }
  return run?.name || 'Schedule run'
}

function dateTimeLocal(value) {
  if (!value) return ''
  const date = new Date(value)
  date.setMinutes(date.getMinutes() - date.getTimezoneOffset())
  return date.toISOString().slice(0, 16)
}

function toUtc(value) {
  const date = new Date(value)
  return Number.isNaN(date.getTime()) ? null : date.toISOString()
}

function newChange(kind, sources, timeline) {
  const intervalStart = dateTimeLocal(timeline?.planning_start_at)
  const intervalEnd = dateTimeLocal(timeline?.planning_end_at)
  return {
    key: `${Date.now()}-${Math.random().toString(36).slice(2)}`,
    kind,
    train_run_id: sources.trainRuns[0]?.id ?? '',
    task_id: sources.tasks[0]?.id ?? '',
    resource_id: sources.resources[0]?.id ?? '',
    section_id: sources.sections[0]?.id ?? '',
    delta_minutes: '45',
    duration_minutes: '60',
    priority_score: '50',
    from: intervalStart,
    to: intervalEnd,
  }
}

function fieldErrorMap(error, changes) {
  const result = {}
  const knownFields = [
    'train_run_id',
    'delta_minutes',
    'task_id',
    'duration_minutes',
    'resource_id',
    'section_id',
    'from',
    'to',
    'priority_score',
  ]
  for (const detail of error?.details ?? []) {
    const text = typeof detail === 'string' ? detail : JSON.stringify(detail)
    const location = Array.isArray(detail?.loc) ? detail.loc.map(String) : []
    const changesIndex = location.indexOf('changes')
    const index = changesIndex >= 0
      ? location[changesIndex + 1]
      : text.match(/changes\s*(?:->|\[)?\s*(\d+)/i)?.[1]
    const field = knownFields.find((name) => location.includes(name) || text.toLowerCase().includes(name))
    if (index !== undefined && field && changes[Number(index)]) {
      result[`${changes[Number(index)].key}.${field}`] = detail?.msg ?? detail?.message ?? text
    } else {
      result.form = text
    }
  }
  return result
}

function validateChanges(changes, sources, trainRuns, timeline) {
  const errors = {}
  const start = new Date(timeline?.planning_start_at).getTime()
  const end = new Date(timeline?.planning_end_at).getTime()
  const trainById = new Map(trainRuns.map((train) => [train.id, train]))

  changes.forEach((change) => {
    const put = (field, message) => {
      errors[`${change.key}.${field}`] = message
    }
    if (change.kind === 'TRAIN_DELAY_ADJUSTMENT') {
      const delay = Number(change.delta_minutes)
      const train = trainById.get(change.train_run_id)
      if (!sources.trainRunIds.has(change.train_run_id)) {
        put('train_run_id', 'Choose a train run in the selected baseline.')
      }
      if (!Number.isInteger(delay) || delay < -1440 || delay > 1440) {
        put('delta_minutes', 'Enter an integer from -1440 to 1440.')
      } else if (train && train.simulated_delay_minutes + delay < 0) {
        put('delta_minutes', 'The resulting simulated delay cannot be negative.')
      }
    } else if (change.kind === 'TASK_DURATION_CHANGE') {
      const duration = Number(change.duration_minutes)
      if (!sources.taskIds.has(change.task_id)) {
        put('task_id', 'Choose a task in the selected baseline.')
      }
      if (!Number.isInteger(duration) || duration < 1 || duration > 1440) {
        put('duration_minutes', 'Enter an integer from 1 to 1440.')
      }
    } else if (change.kind === 'TASK_PRIORITY_CHANGE') {
      const score = Number(change.priority_score)
      if (!sources.taskIds.has(change.task_id)) {
        put('task_id', 'Choose a task in the selected baseline.')
      }
      if (!Number.isFinite(score) || score < 0 || score > 100) {
        put('priority_score', 'Enter a value from 0 to 100.')
      }
    } else if (change.kind === 'RESOURCE_UNAVAILABLE' || change.kind === 'WINDOW_CLOSED') {
      const from = toUtc(change.from)
      const to = toUtc(change.to)
      const fromTime = from ? new Date(from).getTime() : Number.NaN
      const toTime = to ? new Date(to).getTime() : Number.NaN
      if (
        change.kind === 'RESOURCE_UNAVAILABLE'
        && !sources.resourceIds.has(change.resource_id)
      ) {
        put('resource_id', 'Choose a resource available in the selected baseline.')
      }
      if (
        change.kind === 'WINDOW_CLOSED'
        && !sources.sectionIds.has(change.section_id)
      ) {
        put('section_id', 'Choose a section in the selected baseline.')
      }
      if (
        !from
        || !to
        || toTime <= fromTime
        || fromTime < start
        || toTime > end
      ) {
        put('from', 'Enter an ordered interval within the selected baseline range.')
        put('to', 'Enter an ordered interval within the selected baseline range.')
      }
    }
  })
  return errors
}

function changePayload(change) {
  if (change.kind === 'TRAIN_DELAY_ADJUSTMENT') {
    return {
      kind: change.kind,
      train_run_id: change.train_run_id,
      delta_minutes: Number(change.delta_minutes),
    }
  }
  if (change.kind === 'TASK_DURATION_CHANGE') {
    return {
      kind: change.kind,
      task_id: change.task_id,
      duration_minutes: Number(change.duration_minutes),
    }
  }
  if (change.kind === 'TASK_PRIORITY_CHANGE') {
    return {
      kind: change.kind,
      task_id: change.task_id,
      priority_score: Number(change.priority_score),
    }
  }
  if (change.kind === 'RESOURCE_UNAVAILABLE') {
    return {
      kind: change.kind,
      resource_id: change.resource_id,
      from: toUtc(change.from),
      to: toUtc(change.to),
    }
  }
  return {
    kind: change.kind,
    section_id: change.section_id,
    from: toUtc(change.from),
    to: toUtc(change.to),
  }
}

function changeFieldError(change, field, clientErrors, serverErrors) {
  return serverErrors[`${change.key}.${field}`]
    ?? clientErrors[`${change.key}.${field}`]
}

function ChangeFields({
  change,
  index,
  sources,
  onChange,
  onRemove,
  clientErrors,
  serverErrors,
}) {
  const error = (field) => changeFieldError(change, field, clientErrors, serverErrors)
  const select = (field, label, options, optionLabel) => (
    <label className="sched-field">
      <span>{label}</span>
      <select
        aria-label={`Change ${index + 1} ${label}`}
        value={change[field]}
        aria-invalid={Boolean(error(field))}
        onChange={(event) => onChange(change.key, field, event.target.value)}
      >
        <option value="">Select…</option>
        {options.map((item) => (
          <option key={item.id} value={item.id}>{optionLabel(item)}</option>
        ))}
      </select>
      {error(field) && <small className="sched-field-error" role="alert">{error(field)}</small>}
    </label>
  )
  const number = (field, label, min, max) => (
    <label className="sched-field">
      <span>{label}</span>
      <input
        type="number"
        aria-label={`Change ${index + 1} ${label}`}
        value={change[field]}
        min={min}
        max={max}
        aria-invalid={Boolean(error(field))}
        onChange={(event) => onChange(change.key, field, event.target.value)}
      />
      {error(field) && <small className="sched-field-error" role="alert">{error(field)}</small>}
    </label>
  )
  const dateRange = (
    <>
      <label className="sched-field">
        <span>From (baseline range)</span>
        <input
          type="datetime-local"
          aria-label={`Change ${index + 1} From`}
          value={change.from}
          aria-invalid={Boolean(error('from'))}
          onChange={(event) => onChange(change.key, 'from', event.target.value)}
        />
        {error('from') && <small className="sched-field-error" role="alert">{error('from')}</small>}
      </label>
      <label className="sched-field">
        <span>To (baseline range)</span>
        <input
          type="datetime-local"
          aria-label={`Change ${index + 1} To`}
          value={change.to}
          aria-invalid={Boolean(error('to'))}
          onChange={(event) => onChange(change.key, 'to', event.target.value)}
        />
        {error('to') && <small className="sched-field-error" role="alert">{error('to')}</small>}
      </label>
    </>
  )

  return (
    <fieldset className="sched-change-row">
      <legend>Change {index + 1}</legend>
      <div className="sched-change-grid">
        <label className="sched-field">
          <span>Change type</span>
          <select
            aria-label={`Change ${index + 1} type`}
            value={change.kind}
            onChange={(event) => onChange(change.key, 'kind', event.target.value)}
          >
            {CHANGE_KINDS.map(([value, label]) => <option key={value} value={value}>{label}</option>)}
          </select>
        </label>
        {change.kind === 'TRAIN_DELAY_ADJUSTMENT' && (
          <>
            {select('train_run_id', 'Train run', sources.trainRuns, (item) => `${item.train_number ?? item.id} · ${item.service_date}`)}
            {number('delta_minutes', 'Delay adjustment (minutes)', -1440, 1440)}
          </>
        )}
        {change.kind === 'TASK_DURATION_CHANGE' && (
          <>
            {select('task_id', 'Task', sources.tasks, (item) => `${item.task_code} · ${item.title}`)}
            {number('duration_minutes', 'Duration (minutes)', 1, 1440)}
          </>
        )}
        {change.kind === 'TASK_PRIORITY_CHANGE' && (
          <>
            {select('task_id', 'Task', sources.tasks, (item) => `${item.task_code} · ${item.title}`)}
            {number('priority_score', 'Priority score', 0, 100)}
          </>
        )}
        {change.kind === 'RESOURCE_UNAVAILABLE' && (
          <>
            {select('resource_id', 'Resource', sources.resources, (item) => `${item.resource_code} · ${item.name}`)}
            {dateRange}
          </>
        )}
        {change.kind === 'WINDOW_CLOSED' && (
          <>
            {select('section_id', 'Section', sources.sections, (item) => `${item.code} · ${item.name}`)}
            {dateRange}
          </>
        )}
      </div>
      <button type="button" className="maintenance-text-button" onClick={() => onRemove(change.key)}>
        Remove change {index + 1}
      </button>
    </fieldset>
  )
}

function formatIndia(value) {
  if (!value) return '—'
  return new Intl.DateTimeFormat('en-IN', {
    timeZone: 'Asia/Kolkata',
    day: '2-digit',
    month: 'short',
    hour: '2-digit',
    minute: '2-digit',
    hour12: false,
  }).format(new Date(value))
}

function metricValue(key, value) {
  if (value === null || value === undefined) return '—'
  if (key === 'priority_weighted_coverage' || key === 'train_disruption_proxy_minutes') {
    return Number(value).toLocaleString(undefined, { maximumFractionDigits: 2 })
  }
  if (key === 'asset_availability_pct') {
    return `${Number(value).toFixed(2)}%`
  }
  return Number(value).toLocaleString()
}

export default function SchedulingTools({
  runs,
  activeRunId,
  references,
  baselineRunId,
  onBaselineRunChange,
  comparisonRunId,
  onComparisonRunChange,
  onRunCreated,
  mayWrite,
  showBaselineOutline,
  onShowBaselineOutlineChange,
}) {
  const [changes, setChanges] = useState([])
  const [clientErrors, setClientErrors] = useState({})
  const [serverErrors, setServerErrors] = useState({})
  const [formError, setFormError] = useState('')
  const [notice, setNotice] = useState('')
  const whatIfMutation = useCreateScheduleWhatIf()

  const baselineRunQuery = useScheduleRun(baselineRunId)
  const baselineRun = baselineRunQuery.data
  const baselineValid = isValidRun(baselineRun)
  const timelineQuery = useScheduleTimeline(baselineRunId, baselineValid)
  const assignmentsQuery = useScheduleAssignments(baselineRunId, baselineValid)
  const unassignedQuery = useScheduleUnassigned(baselineRunId)
  const compareQuery = useCompareScheduleRuns(baselineRunId, comparisonRunId)
  const baselineMetricsQuery = useScheduleMetrics(baselineRunId)
  const comparisonMetricsQuery = useScheduleMetrics(comparisonRunId)

  const trainRuns = references?.trainRuns ?? EMPTY_ITEMS
  const tasks = references?.tasks ?? EMPTY_ITEMS
  const resources = references?.resources ?? EMPTY_ITEMS
  const timeline = timelineQuery.data
  const assignments = assignmentsQuery.data?.items ?? EMPTY_ITEMS
  const unassigned = unassignedQuery.data?.items ?? EMPTY_ITEMS
  const taskIds = useMemo(
    () => new Set([
      ...assignments.map((item) => item.task_id),
      ...unassigned.flatMap((item) => item.task_ids ?? []),
    ]),
    [assignments, unassigned],
  )
  const trainRunIds = useMemo(
    () => new Set((timeline?.occupancies ?? []).map((item) => item.train_run_id)),
    [timeline],
  )
  const resourceIds = useMemo(
    () => new Set(resources.map((item) => item.id)),
    [resources],
  )
  const sectionIds = useMemo(
    () => new Set((timeline?.sections ?? []).map((item) => item.id)),
    [timeline],
  )
  const sources = useMemo(() => ({
    trainRuns: trainRuns.filter((item) => trainRunIds.has(item.id)),
    trainRunIds,
    tasks: tasks.filter((item) => taskIds.has(item.id)),
    taskIds,
    resources: resources.filter((item) => resourceIds.has(item.id)),
    resourceIds,
    sections: (timeline?.sections ?? []).filter((item) => sectionIds.has(item.id)),
    sectionIds,
  }), [trainRuns, trainRunIds, tasks, taskIds, resources, resourceIds, timeline, sectionIds])
  const tasksById = useMemo(() => new Map(tasks.map((task) => [task.id, task])), [tasks])
  const runById = useMemo(
    () => new Map(runs.map((run) => [run.schedule_run_id, run])),
    [runs],
  )
  const comparison = compareQuery.data
  const metrics = [
    baselineMetricsQuery.data?.metrics,
    comparisonMetricsQuery.data?.metrics,
  ]

  useEffect(() => {
    if (baselineRunId && !runs.some((item) => item.schedule_run_id === baselineRunId)) {
      onBaselineRunChange('')
    }
  }, [baselineRunId, runs, onBaselineRunChange])

  function updateChange(key, field, value) {
    setChanges((current) => current.map((item) => {
      if (item.key !== key) return item
      if (field === 'kind') return { ...newChange(value, sources, timeline), key }
      return { ...item, [field]: value }
    }))
    setClientErrors({})
    setServerErrors({})
    setFormError('')
  }

  function addChange() {
    setChanges((current) => [...current, newChange(CHANGE_KINDS[0][0], sources, timeline)])
    setNotice('')
    setFormError('')
  }

  function removeChange(key) {
    setChanges((current) => current.filter((item) => item.key !== key))
    setClientErrors({})
    setServerErrors({})
  }

  async function submitWhatIf(event) {
    event.preventDefault()
    setNotice('')
    setServerErrors({})
    if (!changes.length) {
      setFormError('Add at least one change before submitting the what-if run.')
      return
    }
    const validationErrors = validateChanges(changes, sources, trainRuns, timeline)
    setClientErrors(validationErrors)
    if (Object.keys(validationErrors).length) {
      setFormError('Correct the highlighted change fields before submitting.')
      return
    }
    try {
      const result = await whatIfMutation.mutateAsync({
        runId: baselineRunId,
        payload: { changes: changes.map(changePayload) },
      })
      setNotice('The what-if run was created by the server; the selected baseline remains unchanged.')
      setFormError('')
      onRunCreated(result.schedule_run_id)
    } catch (error) {
      const errors = fieldErrorMap(error, changes)
      setServerErrors(errors)
      setFormError(
        error.status === 422
          ? 'The server rejected one or more what-if fields.'
          : error.message || 'The what-if run could not be created.',
      )
    }
  }

  const comparisonRun = runById.get(comparisonRunId)
  const baselineLabel = runLabel(baselineRun ?? runById.get(baselineRunId))
  const comparisonLabel = runLabel(comparisonRun)
  const mismatchLabels = comparison
    ? [
      comparison.different_seed && 'seed',
      comparison.different_weights && 'weights',
      comparison.different_horizon && 'horizon',
    ].filter(Boolean)
    : []

  return (
    <div className="sched-tools-stack">
      <section className="sched-panel" aria-labelledby="sched-what-if-title">
        <header className="sched-panel-header">
          <div>
            <p className="sched-eyebrow">SCENARIO ANALYSIS</p>
            <h2 id="sched-what-if-title">What-if changes</h2>
          </div>
          <span className="sched-simulated-badge">SIMULATED</span>
        </header>
        {mayWrite ? (
          <form onSubmit={submitWhatIf}>
            <label className="sched-field">
              <span>Baseline run</span>
              <select
                aria-label="What-if baseline run"
                value={baselineRunId}
                onChange={(event) => {
                  onBaselineRunChange(event.target.value)
                  setChanges([])
                  setNotice('')
                  setFormError('')
                }}
              >
                <option value="">Choose a valid baseline…</option>
                {runs.map((run) => (
                  <option key={run.schedule_run_id} value={run.schedule_run_id}>
                    {runLabel(run)} · {run.status}
                  </option>
                ))}
              </select>
            </label>
            {baselineRunQuery.isLoading && <p className="sched-panel-state" role="status">Loading baseline run…</p>}
            {baselineRunQuery.isError && <p className="sched-inline-error" role="alert">{baselineRunQuery.error.message}</p>}
            {baselineRun && !baselineValid && (
              <p className="sched-inline-error" role="alert">Choose an OPTIMAL or FEASIBLE baseline with VALID validation.</p>
            )}
            {timelineQuery.isError && <p className="sched-inline-error" role="alert">{timelineQuery.error.message}</p>}
            {baselineValid && (
              <>
                <p className="sched-panel-state">
                  Changes use the baseline snapshot. The baseline run remains unchanged and selectable in run history.
                </p>
                {changes.map((change, index) => (
                  <ChangeFields
                    key={change.key}
                    change={change}
                    index={index}
                    sources={sources}
                    onChange={updateChange}
                    onRemove={removeChange}
                    clientErrors={clientErrors}
                    serverErrors={serverErrors}
                  />
                ))}
                {!changes.length && (
                  <p className="sched-panel-state">Add one or more changes to create a what-if run.</p>
                )}
                <div className="sched-control-actions">
                  <button type="button" className="maintenance-secondary-button" onClick={addChange}>
                    Add change
                  </button>
                  <button
                    type="submit"
                    className="maintenance-primary-button"
                    disabled={
                      !changes.length
                      || !baselineValid
                      || whatIfMutation.isPending
                      || timelineQuery.isLoading
                      || assignmentsQuery.isLoading
                      || unassignedQuery.isLoading
                    }
                  >
                    {whatIfMutation.isPending ? 'Creating what-if…' : 'Run what-if'}
                  </button>
                </div>
              </>
            )}
            {formError && <p className="sched-inline-error" role="alert">{formError}</p>}
            {notice && <p className="sched-inline-success" role="status">{notice}</p>}
          </form>
        ) : (
          <p className="sched-panel-state">Read-only access · only planners and administrators can create what-if runs.</p>
        )}
      </section>

      <div className="sched-tools-grid">
        <section className="sched-panel" aria-labelledby="sched-comparison-title">
          <header className="sched-panel-header">
            <div>
              <p className="sched-eyebrow">BACKEND COMPARISON</p>
              <h2 id="sched-comparison-title">Run comparison</h2>
            </div>
            <span className="sched-simulated-badge">SIMULATED</span>
          </header>
          <div className="sched-comparison-selectors">
            <label className="sched-field">
              <span>Baseline</span>
              <select
                aria-label="Comparison baseline run"
                value={baselineRunId}
                onChange={(event) => onBaselineRunChange(event.target.value)}
              >
                <option value="">Select baseline…</option>
                {runs.map((run) => (
                  <option key={run.schedule_run_id} value={run.schedule_run_id}>
                    {runLabel(run)}
                  </option>
                ))}
              </select>
            </label>
            <label className="sched-field">
              <span>Compare with</span>
              <select
                aria-label="Comparison other run"
                value={comparisonRunId}
                onChange={(event) => onComparisonRunChange(event.target.value)}
              >
                <option value="">Select another run…</option>
                {runs.filter((run) => run.schedule_run_id !== baselineRunId).map((run) => (
                  <option key={run.schedule_run_id} value={run.schedule_run_id}>
                    {runLabel(run)}
                  </option>
                ))}
              </select>
            </label>
          </div>
          {compareQuery.isLoading && <p className="sched-panel-state" role="status">Loading comparison…</p>}
          {compareQuery.isError && <p className="sched-inline-error" role="alert">{compareQuery.error.message}</p>}
          {!baselineRunId || !comparisonRunId ? (
            <p className="sched-panel-state">Select two runs to load the server comparison.</p>
          ) : null}
          {comparison && (
            <>
              <div className="sched-comparison-statuses">
                <span><strong>{baselineLabel}</strong> · {comparison.baseline_status}</span>
                <span><strong>{comparisonLabel}</strong> · {comparison.other_status}</span>
              </div>
              {mismatchLabels.length > 0 && (
                <p className="sched-inline-error" role="status">
                  Inputs differ: {mismatchLabels.join(', ')}.
                </p>
              )}
              <p className="sched-panel-state">
                The stability penalty can make a what-if prefer minimal change.
              </p>
              <dl className="sched-diff-stats">
                <div><dt>Newly scheduled</dt><dd>{comparison.newly_scheduled_task_ids.length}</dd></div>
                <div><dt>Newly unassigned</dt><dd>{comparison.newly_unassigned_task_ids.length}</dd></div>
                <div><dt>Moved</dt><dd>{comparison.moved_tasks.length}</dd></div>
                <div><dt>Resource changes</dt><dd>{comparison.resource_changes.length}</dd></div>
                <div><dt>Conflict-count delta</dt><dd>{comparison.conflict_count_delta}</dd></div>
                <div><dt>Objective delta</dt><dd>{comparison.objective_delta}</dd></div>
              </dl>
              <ComparisonTaskList
                title="Newly scheduled tasks"
                ids={comparison.newly_scheduled_task_ids}
                tasksById={tasksById}
              />
              <ComparisonTaskList
                title="Newly unassigned tasks"
                ids={comparison.newly_unassigned_task_ids}
                tasksById={tasksById}
              />
              <div>
                <h3 className="sched-subheading">Moved tasks</h3>
                {comparison.moved_tasks.length ? (
                  <ul className="sched-comparison-list">
                    {comparison.moved_tasks.map((item) => (
                      <li key={item.task_id}>
                        <strong>{tasksById.get(item.task_id)?.task_code ?? item.task_id}</strong>
                        <span>{formatIndia(item.old_start)} · {item.old_section_id}</span>
                        <span>→ {formatIndia(item.new_start)} · {item.new_section_id}</span>
                      </li>
                    ))}
                  </ul>
                ) : <p className="sched-panel-state">No moved tasks.</p>}
              </div>
              <div>
                <h3 className="sched-subheading">Resource changes</h3>
                {comparison.resource_changes.length ? (
                  <ul className="sched-comparison-list">
                    {comparison.resource_changes.map((item) => (
                      <li key={item.task_id}>
                        <strong>{tasksById.get(item.task_id)?.task_code ?? item.task_id}</strong>
                        <span>Old resources: {item.old_resource_ids.join(', ') || 'None'}</span>
                        <span>New resources: {item.new_resource_ids.join(', ') || 'None'}</span>
                      </li>
                    ))}
                  </ul>
                ) : <p className="sched-panel-state">No resource changes.</p>}
              </div>
              <p className="sched-panel-state">SIMULATED · Proposed demo schedule — requires authorised operational review.</p>
            </>
          )}
          {comparisonRunId && baselineRunId === comparisonRunId && (
            <p className="sched-panel-state">Choose two different runs to compare.</p>
          )}
        </section>

        <section className="sched-panel" aria-labelledby="sched-metrics-title">
          <header className="sched-panel-header">
            <div>
              <p className="sched-eyebrow">STORED-RUN MEASURES</p>
              <h2 id="sched-metrics-title">Run metrics</h2>
            </div>
            <span className="sched-simulated-badge">SIMULATED</span>
          </header>
          {baselineMetricsQuery.isLoading || comparisonMetricsQuery.isLoading ? (
            <p className="sched-panel-state" role="status">Loading stored run metrics…</p>
          ) : null}
          {(baselineMetricsQuery.isError || comparisonMetricsQuery.isError) && (
            <p className="sched-inline-error" role="alert">
              {baselineMetricsQuery.error?.message ?? comparisonMetricsQuery.error?.message}
            </p>
          )}
          {!baselineRunId || !comparisonRunId ? (
            <p className="sched-panel-state">Select two runs to compare stored metrics.</p>
          ) : null}
          {metrics[0] && metrics[1] && (
            <>
              <p className="sched-panel-state">Measured values only.</p>
              <div className="sched-metrics-scroll">
                <table className="sched-metrics-table">
                  <thead>
                    <tr>
                      <th scope="col">Metric</th>
                      <th scope="col">{baselineLabel}</th>
                      <th scope="col">{comparisonLabel}</th>
                    </tr>
                  </thead>
                  <tbody>
                    {METRICS.map(([key, label, formula]) => (
                      <tr key={key}>
                        <th scope="row" title={formula}>{label}</th>
                        <td>{metricValue(key, metrics[0][key])}</td>
                        <td>{metricValue(key, metrics[1][key])}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
              <p className="sched-panel-state">SIMULATED · Proposed demo schedule — requires authorised operational review.</p>
            </>
          )}
        </section>
      </div>

      <label className="sched-outline-toggle">
        <input
          type="checkbox"
          checked={showBaselineOutline}
          onChange={(event) => onShowBaselineOutlineChange(event.target.checked)}
          disabled={!baselineRunId || baselineRunId === activeRunId}
        />
        Draw baseline assignments as outlines on the selected run&apos;s Gantt
      </label>
    </div>
  )
}

function ComparisonTaskList({ title, ids, tasksById }) {
  return (
    <div>
      <h3 className="sched-subheading">{title}</h3>
      {ids.length ? (
        <ul className="sched-comparison-list">
          {ids.map((id) => (
            <li key={id}>
              <strong>{tasksById.get(id)?.task_code ?? id}</strong>
              <span>{tasksById.get(id)?.title ?? 'Maintenance task'}</span>
            </li>
          ))}
        </ul>
      ) : <p className="sched-panel-state">None.</p>}
    </div>
  )
}
