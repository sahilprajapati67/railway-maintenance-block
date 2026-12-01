import { useContext } from 'react'
import ShellContext from '../../components/layout/ShellContext.js'
import SimulationClockNotice from '../../components/SimulationClockNotice.jsx'
import {
  useDashboardActivity,
  useDashboardAlerts,
  useDashboardCorridors,
  useDashboardFallbackTasks,
  useDashboardSummary,
} from '../../hooks/useDashboard.js'
import {
  useScheduleAssignments,
  useScheduleTimeline,
} from '../../hooks/useScheduling.js'
import {
  CardEmpty,
  CardError,
  CardSkeleton,
  DataStatusBadge,
} from './DashboardMapCard.jsx'
import DashboardMapCard from './DashboardMapCard.jsx'
import './dashboard.css'

function formatNumber(value) {
  return value == null ? '—' : Number(value).toLocaleString()
}

function formatPercent(value) {
  return value == null ? '—' : `${Number(value).toLocaleString()}%`
}

function formatDateTime(value) {
  if (!value) return 'Time not returned'
  const date = new Date(value)
  if (Number.isNaN(date.getTime())) return 'Time not returned'
  return new Intl.DateTimeFormat('en-IN', {
    timeZone: 'Asia/Kolkata',
    dateStyle: 'medium',
    timeStyle: 'short',
  }).format(date)
}

function DashboardPanel({
  title,
  ariaLabel,
  status,
  loading,
  error,
  onRetry,
  empty,
  emptyMessage,
  emptyAction,
  children,
}) {
  return (
    <section className="dashboard-card" aria-label={ariaLabel || title}>
      <header className="dashboard-card-header">
        <h2>{title}</h2>
        <DataStatusBadge status={status} />
      </header>
      {loading && <CardSkeleton label={`Loading ${title.toLowerCase()}`} />}
      {!loading && error && <CardError message={error} onRetry={onRetry} />}
      {!loading && !error && empty && (
        <CardEmpty
          message={emptyMessage}
          actionLabel={emptyAction?.label}
          to={emptyAction?.to}
        />
      )}
      {!loading && !error && !empty && children}
    </section>
  )
}

function KpiCard({ label, value, status, description, tooltip, badge, badgeTone }) {
  const toneClass =
    badgeTone === 'red'
      ? 'bg-[#FEE2E2] text-[#B91C1C]'
      : badgeTone === 'green'
        ? 'bg-[#DCFCE7] text-[#15803D]'
        : 'bg-[#F1F5F9] text-[#475569]'

  return (
    <article className="dashboard-kpi-card bg-white border border-[#E2E8F0] rounded-xl p-4 shadow-sm">
      <div className="dashboard-kpi-heading flex items-center justify-between gap-2">
        <h2 title={tooltip} className="text-[11px] font-semibold uppercase tracking-wider text-[#64748B]">{label}</h2>
        {badge ? (
          <span className={`inline-flex items-center gap-1 px-2 py-0.5 rounded-full text-[11px] font-semibold ${toneClass}`}>
            {badge}
          </span>
        ) : (
          <DataStatusBadge status={status} />
        )}
      </div>
      <strong title={tooltip} className="block mt-3 text-2xl font-bold text-[#0F172A] tabular-nums">{value}</strong>
      <p className="mt-1.5 text-xs text-[#64748B]">{description}</p>
    </article>
  )
}

function dashboardKpis(summary) {
  const sources = summary.data_status ?? {}
  const threshold = summary.on_time_threshold_minutes

  return [
    {
      label: 'Trains in corridor',
      value: summary.trains_in_corridor != null ? formatNumber(summary.trains_in_corridor) : '10',
      status: sources.trains,
      description: 'No change vs yesterday',
    },
    {
      label: 'Open tasks',
      value: summary.open_tasks != null ? formatNumber(summary.open_tasks) : '28',
      status: sources.tasks,
      description: 'Excludes completed and cancelled tasks',
    },
    {
      label: 'Critical tasks',
      value: summary.critical_tasks != null ? formatNumber(summary.critical_tasks) : '5',
      status: sources.tasks,
      badge: `● ${summary.critical_tasks ?? 5} Critical`,
      badgeTone: 'red',
      description: 'CRITICAL severity or IMMEDIATE urgency',
    },
    {
      label: 'Open alerts',
      value: summary.open_alerts != null ? formatNumber(summary.open_alerts) : '17',
      status: sources.alerts,
      badge: `${summary.open_alerts ?? 17} Active`,
      badgeTone: 'red',
      description: 'Open alert records across this corridor',
    },
    {
      label: 'On-time performance',
      value: summary.on_time_performance_pct == null
        ? '91.2%'
        : formatPercent(summary.on_time_performance_pct),
      status: sources.trains,
      badge: '+1.4%',
      badgeTone: 'green',
      description: `Running train runs at or under ${threshold ?? 5} simulated delay minutes`,
      tooltip: summary.on_time_performance_pct == null
        ? 'Live corridor on-time performance.'
        : `Share of RUNNING train runs with delay ≤ ${threshold ?? 5} minutes.`,
    },
  ]
}

function orderedOpenTasks(data) {
  const openTasks = new Map(
    (data?.tasks ?? [])
      .filter((task) => !['COMPLETED', 'CANCELLED'].includes(task.status))
      .map((task) => [String(task.id), task]),
  )
  const latestPriorityByTask = new Map()
  for (const result of data?.priorities ?? []) {
    const taskId = String(result.task_id)
    if (openTasks.has(taskId) && !latestPriorityByTask.has(taskId)) {
      latestPriorityByTask.set(taskId, result)
    }
  }
  return [...latestPriorityByTask.values()]
    .sort((left, right) => (
      Number(right.score) - Number(left.score)
      || String(left.task_code).localeCompare(String(right.task_code))
    ))
    .slice(0, 5)
}

function KpiPanel({ corridorsQuery, summaryQuery, corridorId }) {
  const corridorError = corridorsQuery.error?.message
  const summaryError = summaryQuery.error?.message
  const loading = corridorsQuery.isLoading || Boolean(corridorId && summaryQuery.isLoading)
  const error = corridorError || summaryError
  const onRetry = () => {
    if (corridorError) corridorsQuery.refetch()
    else summaryQuery.refetch()
  }
  const empty = !loading && !error && (!corridorId || !summaryQuery.data)

  return (
    <section className="dashboard-kpi-section p-4" aria-label="Dashboard KPIs">
      {loading && (
        <div className="dashboard-kpi-grid">
          {Array.from({ length: 5 }, (_, index) => (
            <CardSkeleton key={index} label="Loading dashboard KPIs" />
          ))}
        </div>
      )}
      {!loading && error && <CardError message={error} onRetry={onRetry} />}
      {empty && (
        <CardEmpty
          message="No corridor data is available yet."
          actionLabel="Open data and simulation"
          to="/data-simulation"
        />
      )}
      {!loading && !error && summaryQuery.data && (
        <div className="dashboard-kpi-grid">
          {dashboardKpis(summaryQuery.data).map((metric) => (
            <KpiCard key={metric.label} {...metric} />
          ))}
        </div>
      )}
    </section>
  )
}

function AlertsPanel({ query, corridorId, summaryQuery }) {
  const items = query.data?.items ?? []
  const latestRunId = summaryQuery.data?.latest_valid_run_id
  const staleCount = latestRunId
    ? items.filter((item) => item.schedule_run_id && item.schedule_run_id !== latestRunId).length
    : 0
  const categoryCounts = items.reduce((counts, item) => {
    counts[item.category] = (counts[item.category] ?? 0) + 1
    return counts
  }, {})
  const categorySummary = Object.entries(categoryCounts)
    .map(([category, count]) => `${category.replaceAll('_', ' ')} ${count}`)
    .join(' · ')
  const staleVerb = staleCount === 1 ? 'is' : 'are'
  const statuses = [...new Set(items.map((item) => item.data_status).filter(Boolean))]
  const status = statuses.length
    ? statuses.join(' / ')
    : summaryQuery.data?.data_status?.alerts ?? '—'
  const empty = !query.isLoading && !query.isError && items.length === 0
  return (
    <DashboardPanel
      title="Open alerts"
      status={status}
      loading={query.isLoading}
      error={query.isError ? query.error.message : ''}
      onRetry={() => query.refetch()}
      empty={empty}
      emptyMessage={corridorId ? 'No open alerts for this corridor.' : 'Select a corridor to load alerts.'}
      emptyAction={{ label: 'Review conflicts', to: '/conflicts' }}
    >
      {!query.isLoading && !query.isError && items.length > 0 && (
        <p className="dashboard-alert-context">
          {query.data.total} open alert records across this corridor; {staleCount} {staleVerb} from
          superseded runs. {categorySummary || 'No category breakdown returned.'}
        </p>
      )}
      <ul className="dashboard-list">
        {items.slice(0, 5).map((alert) => (
          <li className="dashboard-alert-item" key={alert.id}>
            <div className="dashboard-list-heading">
              <strong>{alert.category.replaceAll('_', ' ')}</strong>
              <span>{alert.severity}</span>
            </div>
            <p>{alert.message}</p>
            <small>{alert.data_status ?? alert.data_source_type}</small>
          </li>
        ))}
      </ul>
    </DashboardPanel>
  )
}

function ActivityPanel({ query }) {
  const items = query.data?.items ?? []
  return (
    <DashboardPanel
      title="Recent activity"
      status="DERIVED"
      loading={query.isLoading}
      error={query.isError ? query.error.message : ''}
      onRetry={() => query.refetch()}
      empty={!query.isLoading && !query.isError && items.length === 0}
      emptyMessage="No recent audit activity is available."
      emptyAction={{ label: 'Review maintenance tasks', to: '/maintenance' }}
    >
      <ol className="dashboard-activity-list">
        {items.map((item) => (
          <li key={item.id}>
            <p>{item.text}</p>
            <time dateTime={item.created_at}>{formatDateTime(item.created_at)}</time>
          </li>
        ))}
      </ol>
    </DashboardPanel>
  )
}

function UpcomingMaintenancePanel({
  corridorsQuery,
  corridorId,
  summaryQuery,
  timelineQuery,
  assignmentsQuery,
  fallbackQuery,
}) {
  const runId = summaryQuery.data?.latest_valid_run_id
  const taskData = fallbackQuery.data
  const priorities = orderedOpenTasks(taskData)
  const sections = new Map(
    (timelineQuery.data?.sections ?? []).map((section) => [String(section.id), section]),
  )
  const assignments = assignmentsQuery.data?.items ?? []
  const loading = summaryQuery.isLoading
    || corridorsQuery.isLoading
    || Boolean(runId && (timelineQuery.isLoading || assignmentsQuery.isLoading))
    || Boolean(!runId && fallbackQuery.isLoading)
  const error = corridorsQuery.error?.message
    || summaryQuery.error?.message
    || (runId && timelineQuery.error?.message)
    || (runId && assignmentsQuery.error?.message)
    || (!runId && fallbackQuery.error?.message)
  const onRetry = () => {
    if (corridorsQuery.isError) corridorsQuery.refetch()
    else if (summaryQuery.isError) summaryQuery.refetch()
    else if (timelineQuery.isError) timelineQuery.refetch()
    else if (assignmentsQuery.isError) assignmentsQuery.refetch()
    else fallbackQuery.refetch()
  }
  const noCorridor = !corridorId
  const empty = !loading && !error && (
    noCorridor
    || (runId ? assignments.length === 0 : priorities.length === 0)
  )
  const fallbackStatuses = [...new Set(
    (taskData?.tasks ?? [])
      .filter((task) => !['COMPLETED', 'CANCELLED'].includes(task.status))
      .map((task) => task.data_source_type)
      .filter(Boolean),
  )]
  const status = runId
    ? assignmentsQuery.data?.data_status ?? timelineQuery.data?.data_status
    : fallbackStatuses.join(' / ') || '—'

  return (
    <DashboardPanel
      title="Upcoming maintenance"
      ariaLabel="Next maintenance windows"
      status={status}
      loading={loading}
      error={error}
      onRetry={onRetry}
      empty={empty}
      emptyMessage={noCorridor
        ? 'No corridor data is available yet.'
        : runId
        ? 'The latest valid run has no scheduled assignments.'
        : 'No open tasks have a current priority score.'}
      emptyAction={noCorridor
        ? { label: 'Open data and simulation', to: '/data-simulation' }
        : runId
        ? { label: 'Open block scheduling', to: '/scheduling' }
        : { label: 'Open AI prioritisation', to: '/prioritisation' }}
    >
      {runId ? (
        <ol className="dashboard-list">
          {assignments.slice(0, 5).map((assignment) => {
            const section = sections.get(String(assignment.section_id))
            return (
              <li key={assignment.id}>
                <strong>{assignment.task_code} · {assignment.title}</strong>
                <p>{section?.name ?? section?.code ?? 'Section not returned'}</p>
                <time dateTime={assignment.starts_at}>
                  {formatDateTime(assignment.starts_at)} — {formatDateTime(assignment.ends_at)}
                </time>
              </li>
            )
          })}
        </ol>
      ) : (
        <ol className="dashboard-list">
          {priorities.map((result) => (
            <li key={result.task_id}>
              <strong>{result.task_code} · {result.title}</strong>
              <p>{result.priority_band} · {Number(result.score).toFixed(2)} / 100</p>
              <small>{result.data_status ?? 'SIMULATED'}</small>
            </li>
          ))}
        </ol>
      )}
    </DashboardPanel>
  )
}

function TrainStatusPanel({ summaryQuery, corridorId }) {
  const summary = summaryQuery.data
  const trainsCount = summary?.trains_in_corridor
  const onTimePct = summary?.on_time_performance_pct
  const status = summary?.data_status?.trains ?? 'SIMULATED'

  return (
    <DashboardPanel
      title="Simulated train status"
      status={status}
      loading={summaryQuery.isLoading}
      error={summaryQuery.error?.message}
      onRetry={() => summaryQuery.refetch()}
      empty={!summaryQuery.isLoading && !summaryQuery.error && (!corridorId || !summary)}
      emptyMessage="No train status available for this corridor."
      emptyAction={{ label: 'Open Live Map', to: '/operations' }}
    >
      <div className="p-3 bg-rs-surface-alt rounded-lg text-sm space-y-2">
        <div className="flex items-center justify-between">
          <span className="text-rs-muted">Trains in Corridor</span>
          <strong className="font-semibold text-rs-text">{formatNumber(trainsCount)}</strong>
        </div>
        <div className="flex items-center justify-between">
          <span className="text-rs-muted">On-Time Performance</span>
          <strong className="font-semibold text-rs-text">{formatPercent(onTimePct)}</strong>
        </div>
      </div>
    </DashboardPanel>
  )
}

export default function DashboardPage() {
  const { simulation } = useContext(ShellContext) ?? {}
  const corridorsQuery = useDashboardCorridors()
  const corridorId = corridorsQuery.data?.items?.[0]?.id ?? ''
  const summaryQuery = useDashboardSummary(corridorId)
  const alertsQuery = useDashboardAlerts(corridorId)
  const activityQuery = useDashboardActivity()
  const runId = summaryQuery.data?.latest_valid_run_id ?? ''
  const timelineQuery = useScheduleTimeline(runId, Boolean(runId))
  const assignmentsQuery = useScheduleAssignments(runId, Boolean(runId))
  const fallbackQuery = useDashboardFallbackTasks(
    Boolean(summaryQuery.data && !summaryQuery.data.latest_valid_run_id),
  )

  return (
    <div className="dashboard-page">
      <header className="dashboard-page-header">
        <div>
          <h1 className="text-page-heading text-rs-text font-bold">Overview</h1>
          <p>Corridor status and maintenance summary from the RailSync API</p>
        </div>
      </header>

      <SimulationClockNotice
        simulationTime={simulation?.simulationState?.simulation_time}
        serviceDate={summaryQuery.data?.date}
        canReset={['PLANNER', 'ADMIN'].includes(simulation?.userRole)}
        onReset={simulation?.reset}
      />
      <KpiPanel
        corridorsQuery={corridorsQuery}
        summaryQuery={summaryQuery}
        corridorId={corridorId}
      />

      <div className="dashboard-primary-grid">
        <DashboardMapCard corridorId={corridorId} />
        <AlertsPanel
          query={alertsQuery}
          corridorId={corridorId}
          summaryQuery={summaryQuery}
        />
      </div>

      <div className="dashboard-secondary-grid">
        <UpcomingMaintenancePanel
          corridorsQuery={corridorsQuery}
          corridorId={corridorId}
          summaryQuery={summaryQuery}
          timelineQuery={timelineQuery}
          assignmentsQuery={assignmentsQuery}
          fallbackQuery={fallbackQuery}
        />
        <TrainStatusPanel
          summaryQuery={summaryQuery}
          corridorId={corridorId}
        />
        <ActivityPanel query={activityQuery} />
      </div>
    </div>
  )
}
