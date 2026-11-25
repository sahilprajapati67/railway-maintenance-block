import { useMemo, useState } from 'react'
import {
  Bar,
  BarChart,
  CartesianGrid,
  Cell,
  Legend,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts'
import {
  useReportRunMetrics,
  useReportRuns,
  useReportSummary,
} from '../../hooks/useReports.js'
import { downloadScheduleCsv } from '../../services/reportsService.js'
import DataBadge from '../../components/ui/DataBadge.jsx'
import DeptTag from '../../components/ui/DeptTag.jsx'
import './reports.css'

const BAND_ORDER = ['CRITICAL', 'HIGH', 'MEDIUM', 'LOW', 'UNSCORED']
const BAND_COLOURS = {
  CRITICAL: 'var(--color-danger)',
  HIGH: 'var(--color-warning)',
  MEDIUM: 'var(--color-primary)',
  LOW: 'var(--color-info)',
  UNSCORED: 'var(--color-text-muted)',
}
const BAR_COLOUR = 'var(--color-primary)'

const AVAILABILITY_FORMULA = 'availability % = clamp(100 × (1 − Σ defect_exposure_hours / (assets_in_scope × horizon_hours)), 0, 100). Possession hours are reported separately and are not subtracted again.'

function formatNumber(value) {
  return value == null ? '—' : Number(value).toLocaleString()
}

function formatPercent(value) {
  return value == null || Number.isNaN(Number(value)) ? '—' : `${Number(value).toLocaleString()}%`
}

function DataTable({ columns, rows, caption }) {
  if (!rows.length) {
    return <p className="reports-empty-inline">No data for the table alternative.</p>
  }
  return (
    <table className="reports-data-table">
      <caption className="reports-table-caption">{caption}</caption>
      <thead>
        <tr>{columns.map((column) => <th scope="col" key={column.key}>{column.label}</th>)}</tr>
      </thead>
      <tbody>
        {rows.map((row, index) => (
          <tr key={row.key ?? index}>
            {columns.map((column) => (
              <td key={column.key}>{column.render ? column.render(row) : row[column.key]}</td>
            ))}
          </tr>
        ))}
      </tbody>
    </table>
  )
}

function ChartCard({
  title,
  description,
  descriptionTitle,
  imgLabel,
  isEmpty,
  emptyLabel,
  children,
  table,
}) {
  return (
    <section className="reports-card" aria-label={title}>
      <header className="reports-card-header">
        <h2>{title}</h2>
        {description && <p title={descriptionTitle}>{description}</p>}
      </header>
      {isEmpty ? (
        <p className="reports-empty-inline" role="status">{emptyLabel ?? 'No data available yet.'}</p>
      ) : (
        <div className="reports-chart" role="img" aria-label={imgLabel}>
          {children}
        </div>
      )}
      <details className="reports-table-details" open>
        <summary>Table alternative</summary>
        <DataTable caption={`${title} — data table`} columns={table.columns} rows={table.rows} />
      </details>
    </section>
  )
}

function TasksByDepartmentChart({ data }) {
  const departments = useMemo(
    () => [...new Set(data.map((item) => item.department))].sort(),
    [data],
  )
  const bands = useMemo(() => {
    const present = new Set(data.map((item) => item.priority_band))
    return BAND_ORDER.filter((band) => present.has(band))
  }, [data])
  const chartData = useMemo(
    () => departments.map((department) => {
      const row = { department }
      for (const band of bands) row[band] = 0
      for (const item of data) {
        if (item.department === department) row[item.priority_band] = item.count
      }
      return row
    }),
    [data, departments, bands],
  )
  const tableRows = useMemo(() => {
    const rows = departments.map((department) => {
      const row = { key: department, department }
      for (const band of bands) {
        const match = data.find((item) => item.department === department && item.priority_band === band)
        row[band] = match ? match.count : 0
      }
      return row
    })
    return rows
  }, [data, departments, bands])
  const total = data.reduce((sum, item) => sum + item.count, 0)
  const imgLabel = `Tasks by department and priority band, ${total} tasks: ${chartData
    .map((row) => `${row.department} ${bands.map((band) => `${band} ${row[band]}`).join(', ')}`)
    .join('; ')}`

  return (
    <ChartCard
      title="Tasks by department and priority band"
      description="Open maintenance task counts grouped by department and latest priority band."
      imgLabel={imgLabel}
      isEmpty={chartData.length === 0}
      emptyLabel="No prioritised tasks are available."
      table={{
        columns: [
          { key: 'department', label: 'Department', render: (row) => <DeptTag code={row.department} /> },
          ...bands.map((band) => ({ key: band, label: band })),
        ],
        rows: tableRows,
      }}
    >
      <ResponsiveContainer width="100%" height={320}>
        <BarChart data={chartData} margin={{ top: 8, right: 12, left: 8, bottom: 52 }}>
          <CartesianGrid strokeDasharray="3 3" stroke="var(--color-border)" />
          <XAxis dataKey="department" stroke="var(--color-text-muted)" label={{ value: 'Department', position: 'insideBottom', offset: -14, fill: 'var(--color-text-muted)', fontSize: 11 }} />
          <YAxis stroke="var(--color-text-muted)" allowDecimals={false} label={{ value: 'Task count', angle: -90, position: 'insideLeft', fill: 'var(--color-text-muted)', fontSize: 11 }} />
          <Tooltip />
          <Legend verticalAlign="bottom" wrapperStyle={{ paddingTop: 16 }} />
          {bands.map((band) => (
            <Bar key={band} dataKey={band} stackId="tasks" fill={BAND_COLOURS[band]} />
          ))}
        </BarChart>
      </ResponsiveContainer>
    </ChartCard>
  )
}

function PriorityBandChart({ data }) {
  const rows = useMemo(() => {
    const totals = new Map()
    for (const item of data) {
      totals.set(item.priority_band, (totals.get(item.priority_band) ?? 0) + item.count)
    }
    return BAND_ORDER
      .filter((band) => totals.has(band))
      .map((band) => ({ band, count: totals.get(band) }))
  }, [data])
  const total = rows.reduce((sum, row) => sum + row.count, 0)
  const imgLabel = `Tasks by priority band, ${total} tasks: ${rows.map((row) => `${row.band} ${row.count}`).join(', ')}`
  return (
    <ChartCard
      title="Tasks by priority band"
      description="Total open tasks per latest priority band."
      imgLabel={imgLabel}
      isEmpty={rows.length === 0}
      emptyLabel="No prioritised tasks are available."
      table={{
        columns: [
          { key: 'band', label: 'Priority band' },
          { key: 'count', label: 'Tasks' },
        ],
        rows,
      }}
    >
      <ResponsiveContainer width="100%" height={280}>
        <BarChart data={rows} margin={{ top: 8, right: 12, left: 8, bottom: 24 }}>
          <CartesianGrid strokeDasharray="3 3" stroke="var(--color-border)" />
          <XAxis dataKey="band" stroke="var(--color-text-muted)" label={{ value: 'Priority band', position: 'insideBottom', offset: -14, fill: 'var(--color-text-muted)', fontSize: 11 }} />
          <YAxis stroke="var(--color-text-muted)" allowDecimals={false} label={{ value: 'Task count', angle: -90, position: 'insideLeft', fill: 'var(--color-text-muted)', fontSize: 11 }} />
          <Tooltip />
          <Bar dataKey="count" name="Tasks" stroke="var(--color-text)" strokeWidth={1}>
            {rows.map((row) => <Cell key={row.band} fill={BAND_COLOURS[row.band]} />)}
          </Bar>
        </BarChart>
      </ResponsiveContainer>
    </ChartCard>
  )
}

function CompletedOverdueChart({ completed, overdue }) {
  const rows = [
    { key: 'completed', name: 'Completed', value: completed },
    { key: 'overdue', name: 'Overdue', value: overdue },
  ]
  const imgLabel = `Completed vs overdue tasks: ${completed} completed, ${overdue} overdue`
  return (
    <ChartCard
      title="Completed vs overdue tasks"
      description="Completed task count against tasks past their due time at the simulation date."
      imgLabel={imgLabel}
      isEmpty={completed === 0 && overdue === 0}
      emptyLabel="No completed or overdue tasks to compare."
      table={{
        columns: [
          { key: 'name', label: 'Category' },
          { key: 'value', label: 'Tasks' },
        ],
        rows,
      }}
    >
      <ResponsiveContainer width="100%" height={240}>
        <BarChart data={rows} margin={{ top: 8, right: 12, left: 8, bottom: 24 }}>
          <CartesianGrid strokeDasharray="3 3" stroke="var(--color-border)" />
          <XAxis dataKey="name" stroke="var(--color-text-muted)" label={{ value: 'Category', position: 'insideBottom', offset: -14, fill: 'var(--color-text-muted)', fontSize: 11 }} />
          <YAxis stroke="var(--color-text-muted)" allowDecimals={false} label={{ value: 'Task count', angle: -90, position: 'insideLeft', fill: 'var(--color-text-muted)', fontSize: 11 }} />
          <Tooltip />
          <Bar dataKey="value" name="Tasks" stroke="var(--color-text)" strokeWidth={1}>
            {rows.map((row) => (
              <Cell key={row.key} fill={row.key === 'overdue' ? 'var(--color-danger)' : BAR_COLOUR} />
            ))}
          </Bar>
        </BarChart>
      </ResponsiveContainer>
    </ChartCard>
  )
}

function BlockUtilisationChart({ data }) {
  const rows = useMemo(
    () => Object.entries(data).map(([sectionId, value]) => ({
      key: sectionId,
      section: sectionId,
      utilisation: Number(value.utilisation_pct ?? 0),
      occupied: value.occupied_minutes,
      block: value.block_minutes,
    })),
    [data],
  )
  const imgLabel = `Block utilisation by section: ${rows
    .map((row) => `section ${row.section} ${row.utilisation}%`)
    .join(', ')}`
  return (
    <ChartCard
      title="Block utilisation by section"
      description="Utilised share of proposed block-span minutes for the latest valid run."
      imgLabel={imgLabel}
      isEmpty={rows.length === 0}
      emptyLabel="No block utilisation data for the latest valid run."
      table={{
        columns: [
          { key: 'section', label: 'Section ID' },
          { key: 'occupied', label: 'Occupied (min)' },
          { key: 'block', label: 'Block span (min)' },
          { key: 'utilisation', label: 'Utilisation', render: (row) => formatPercent(row.utilisation) },
        ],
        rows,
      }}
    >
      <ResponsiveContainer width="100%" height={Math.max(200, rows.length * 34 + 40)}>
        <BarChart data={rows} layout="vertical" margin={{ top: 8, right: 24, left: 8, bottom: 24 }}>
          <CartesianGrid strokeDasharray="3 3" stroke="var(--color-border)" />
          <XAxis type="number" stroke="var(--color-text-muted)" domain={[0, 100]} label={{ value: 'Utilisation (%)', position: 'insideBottom', offset: -14, fill: 'var(--color-text-muted)', fontSize: 11 }} />
          <YAxis dataKey="section" type="category" width={120} stroke="var(--color-text-muted)" label={{ value: 'Section', angle: -90, position: 'insideLeft', fill: 'var(--color-text-muted)', fontSize: 11 }} />
          <Tooltip formatter={(value) => `${value}%`} />
          <Bar dataKey="utilisation" name="Utilisation %" fill={BAR_COLOUR} stroke="var(--color-text)" strokeWidth={1} />
        </BarChart>
      </ResponsiveContainer>
    </ChartCard>
  )
}

function ScheduledUnassignedChart({ scheduled, unassigned }) {
  const rows = [
    { key: 'scheduled', name: 'Scheduled', value: scheduled },
    { key: 'unassigned', name: 'Unassigned', value: unassigned },
  ]
  const imgLabel = `Scheduled vs unassigned tasks: ${scheduled} scheduled, ${unassigned} unassigned`
  return (
    <ChartCard
      title="Scheduled vs unassigned"
      description="Assigned tasks against eligible tasks left unassigned in the latest valid run."
      imgLabel={imgLabel}
      isEmpty={scheduled === 0 && unassigned === 0}
      emptyLabel="No scheduling counts available."
      table={{
        columns: [
          { key: 'name', label: 'Category' },
          { key: 'value', label: 'Tasks' },
        ],
        rows,
      }}
    >
      <ResponsiveContainer width="100%" height={240}>
        <BarChart data={rows} margin={{ top: 8, right: 12, left: 8, bottom: 24 }}>
          <CartesianGrid strokeDasharray="3 3" stroke="var(--color-border)" />
          <XAxis dataKey="name" stroke="var(--color-text-muted)" label={{ value: 'Category', position: 'insideBottom', offset: -14, fill: 'var(--color-text-muted)', fontSize: 11 }} />
          <YAxis stroke="var(--color-text-muted)" allowDecimals={false} label={{ value: 'Task count', angle: -90, position: 'insideLeft', fill: 'var(--color-text-muted)', fontSize: 11 }} />
          <Tooltip />
          <Bar dataKey="value" name="Tasks" stroke="var(--color-text)" strokeWidth={1}>
            {rows.map((row) => (
              <Cell key={row.key} fill={row.key === 'unassigned' ? 'var(--color-warning)' : BAR_COLOUR} />
            ))}
          </Bar>
        </BarChart>
      </ResponsiveContainer>
    </ChartCard>
  )
}

function ConflictCategoriesChart({ data }) {
  const rows = useMemo(
    () => Object.entries(data)
      .map(([category, count]) => ({ key: category, category, count }))
      .sort((left, right) => right.count - left.count),
    [data],
  )
  const total = rows.reduce((sum, row) => sum + row.count, 0)
  const imgLabel = `Conflicts by category, ${total} conflicts: ${rows
    .map((row) => `${row.category} ${row.count}`)
    .join(', ')}`
  return (
    <ChartCard
      title="Conflict categories"
      description="Persisted conflicts for the latest valid run grouped by category."
      imgLabel={imgLabel}
      isEmpty={rows.length === 0}
      emptyLabel="No conflicts recorded for the latest valid run."
      table={{
        columns: [
          { key: 'category', label: 'Conflict category' },
          { key: 'count', label: 'Conflicts' },
        ],
        rows,
      }}
    >
      <ResponsiveContainer width="100%" height={Math.max(200, rows.length * 30 + 40)}>
        <BarChart data={rows} layout="vertical" margin={{ top: 8, right: 24, left: 8, bottom: 24 }}>
          <CartesianGrid strokeDasharray="3 3" stroke="var(--color-border)" />
          <XAxis type="number" stroke="var(--color-text-muted)" allowDecimals={false} label={{ value: 'Conflict count', position: 'insideBottom', offset: -14, fill: 'var(--color-text-muted)', fontSize: 11 }} />
          <YAxis dataKey="category" type="category" width={170} stroke="var(--color-text-muted)" label={{ value: 'Category', angle: -90, position: 'insideLeft', fill: 'var(--color-text-muted)', fontSize: 11 }} />
          <Tooltip />
          <Bar dataKey="count" name="Conflicts" fill="var(--color-ai)" stroke="var(--color-text)" strokeWidth={1} />
        </BarChart>
      </ResponsiveContainer>
    </ChartCard>
  )
}

function AssetAvailabilityChart({ summary }) {
  const availability = summary.asset_availability_pct
  const health = summary.asset_health_pct
  const threshold = summary.asset_health_threshold
  const nullSubstitutions = summary.asset_health_null_substitutions ?? []
  const rows = [
    { key: 'availability', name: 'Asset availability', value: availability == null ? null : Number(availability) },
    { key: 'health', name: 'Health snapshot', value: health == null ? null : Number(health) },
  ].filter((row) => row.value != null && !Number.isNaN(row.value))
  const isEmpty = rows.length === 0
  const imgLabel = `Asset availability ${formatPercent(availability)} and asset health ${formatPercent(health)}. ${AVAILABILITY_FORMULA}`
  return (
    <ChartCard
      title="Asset availability"
      description={`Availability KPI with health snapshot. Health threshold ${threshold ?? '—'}. Null condition scores treated as 50 (${nullSubstitutions.length} asset${nullSubstitutions.length === 1 ? '' : 's'}). Formula: ${AVAILABILITY_FORMULA}`}
      descriptionTitle={AVAILABILITY_FORMULA}
      imgLabel={imgLabel}
      isEmpty={isEmpty}
      emptyLabel="Asset availability is not available until a valid run exists."
      table={{
        columns: [
          { key: 'name', label: 'Metric' },
          { key: 'value', label: 'Percent', render: (row) => formatPercent(row.value) },
        ],
        rows,
      }}
    >
      <ResponsiveContainer width="100%" height={240}>
        <BarChart data={rows} margin={{ top: 8, right: 12, left: 8, bottom: 24 }}>
          <CartesianGrid strokeDasharray="3 3" stroke="var(--color-border)" />
          <XAxis dataKey="name" stroke="var(--color-text-muted)" label={{ value: 'Metric', position: 'insideBottom', offset: -14, fill: 'var(--color-text-muted)', fontSize: 11 }} />
          <YAxis stroke="var(--color-text-muted)" domain={[0, 100]} label={{ value: 'Percent (%)', angle: -90, position: 'insideLeft', fill: 'var(--color-text-muted)', fontSize: 11 }} />
          <Tooltip
            formatter={(value) => `${value}%`}
            contentStyle={{ maxWidth: 320, whiteSpace: 'pre-wrap' }}
            content={({ active, payload }) => {
              if (!active || !payload?.length) return null
              return (
                <div className="reports-chart-tooltip">
                  {payload.map((entry) => (
                    <p key={entry.dataKey}>{entry.name}: {formatPercent(entry.value)}</p>
                  ))}
                  <p>{AVAILABILITY_FORMULA}</p>
                </div>
              )
            }}
          />
          <Bar dataKey="value" name="Percent" stroke="var(--color-text)" strokeWidth={1}>
            {rows.map((row) => (
              <Cell key={row.key} fill={row.key === 'availability' ? BAR_COLOUR : 'var(--color-info)'} />
            ))}
          </Bar>
        </BarChart>
      </ResponsiveContainer>
    </ChartCard>
  )
}

function BaselineOptimiserChart({
  runsQuery,
  baselineRuns,
  optimiserRuns,
  baselineRunId,
  optimiserRunId,
  onBaselineChange,
  onOptimiserChange,
  baselineMetricsQuery,
  optimiserMetricsQuery,
}) {
  const baselineMetrics = baselineMetricsQuery.data?.metrics
  const optimiserMetrics = optimiserMetricsQuery.data?.metrics
  const baselineValue = baselineMetrics?.train_disruption_proxy_minutes
  const optimiserValue = optimiserMetrics?.train_disruption_proxy_minutes
  const hasValues = Boolean(baselineMetrics && optimiserMetrics)
  const hasDisruptionValues = baselineValue != null
    && optimiserValue != null
    && Number.isFinite(Number(baselineValue))
    && Number.isFinite(Number(optimiserValue))
  const baselineDisruption = hasDisruptionValues ? Number(baselineValue) : null
  const optimiserDisruption = hasDisruptionValues ? Number(optimiserValue) : null
  const baselineBetter = hasDisruptionValues && baselineDisruption < optimiserDisruption
  const equal = hasDisruptionValues && baselineDisruption === optimiserDisruption
  const disruptionRows = hasDisruptionValues
    ? [{
        key: 'disruption',
        metric: 'Train disruption proxy (min)',
        baseline: baselineDisruption,
        optimiser: optimiserDisruption,
      }]
    : []
  const metricDefinitions = [
    ['scheduled_count', 'Scheduled tasks'],
    ['unassigned_count', 'Unassigned tasks'],
    ['priority_weighted_coverage', 'Priority-weighted coverage'],
    ['distinct_blocks', 'Blocks'],
    ['hard_violations', 'Hard violations'],
    ['conflict_count', 'Conflicts'],
    ['train_disruption_proxy_minutes', 'Train disruption proxy (minutes)'],
    ['asset_availability_pct', 'Asset availability (%)'],
    ['solve_time_ms', 'Solver time (ms)'],
  ]
  const metricRows = hasValues
    ? metricDefinitions.map(([key, metric]) => ({
        key,
        metric,
        baseline: baselineMetrics[key],
        optimiser: optimiserMetrics[key],
      }))
    : []
  let plainComparison = 'Select a first-fit heuristic baseline and a valid CP-SAT run to compare measured metrics.'
  if (hasDisruptionValues) {
    if (equal) {
      plainComparison = `Both selected runs recorded ${formatNumber(baselineDisruption)} train-disruption proxy minutes.`
    } else if (baselineBetter) {
      plainComparison = `Lower is better. The first-fit heuristic recorded ${formatNumber(baselineDisruption)} minutes; the optimiser recorded ${formatNumber(optimiserDisruption)} minutes. The first-fit heuristic was lower for this run pair.`
    } else {
      plainComparison = `Lower is better. The first-fit heuristic recorded ${formatNumber(baselineDisruption)} minutes; the optimiser recorded ${formatNumber(optimiserDisruption)} minutes. The optimiser was lower for this run pair.`
    }
  }
  const imgLabel = `Train disruption proxy, first-fit heuristic baseline ${hasDisruptionValues ? baselineDisruption : 'unavailable'} minutes and optimiser ${hasDisruptionValues ? optimiserDisruption : 'unavailable'} minutes. ${plainComparison}`
  const loadingMetrics = baselineMetricsQuery.isLoading || optimiserMetricsQuery.isLoading
  const metricsError = baselineMetricsQuery.error || optimiserMetricsQuery.error

  return (
    <section className="reports-card" aria-label="Baseline vs optimiser (measured run pair)">
      <header className="reports-card-header">
        <h2>Baseline vs optimiser (measured run pair)</h2>
        <p>
          Train-disruption proxy minutes (lower is better). Measured values only.
          The naive baseline is a first-fit heuristic, not a real planner&apos;s schedule.
        </p>
      </header>
      {runsQuery.isLoading && <p className="reports-empty-inline" role="status">Loading schedule runs…</p>}
      {!runsQuery.isLoading && runsQuery.isError && (
        <div className="reports-inline-error" role="alert">
          <span>{runsQuery.error.message}</span>
          <button type="button" className="reports-button" onClick={() => runsQuery.refetch()}>Retry runs</button>
        </div>
      )}
      {!runsQuery.isLoading && !runsQuery.isError && (
        <div className="reports-export-controls">
          <label>
            <span>First-fit heuristic baseline</span>
            <select
              aria-label="First-fit heuristic baseline"
              value={baselineRunId}
              onChange={(event) => onBaselineChange(event.target.value)}
              disabled={baselineRuns.length === 0}
            >
              {baselineRuns.map((run) => (
                <option key={run.schedule_run_id} value={run.schedule_run_id}>
                  {run.name || run.schedule_run_id} · {run.status}
                </option>
              ))}
            </select>
          </label>
          <label>
            <span>Optimiser run</span>
            <select
              aria-label="Optimiser run"
              value={optimiserRunId}
              onChange={(event) => onOptimiserChange(event.target.value)}
              disabled={optimiserRuns.length === 0}
            >
              {optimiserRuns.map((run) => (
                <option key={run.schedule_run_id} value={run.schedule_run_id}>
                  {run.name || run.schedule_run_id} · {run.status}
                </option>
              ))}
            </select>
          </label>
        </div>
      )}
      {!runsQuery.isLoading && !runsQuery.isError && (!baselineRunId || !optimiserRunId) && (
        <p className="reports-empty-inline" role="status">
          Create a naive baseline (first-fit heuristic) and a valid optimiser run to compare them.
        </p>
      )}
      {loadingMetrics && baselineRunId && optimiserRunId && (
        <p className="reports-empty-inline" role="status">Loading selected run metrics…</p>
      )}
      {metricsError && (
        <div className="reports-inline-error" role="alert">
          <span>{metricsError.message}</span>
          <button
            type="button"
            className="reports-button"
            onClick={() => {
              baselineMetricsQuery.refetch()
              optimiserMetricsQuery.refetch()
            }}
          >
            Retry metrics
          </button>
        </div>
      )}
      {!loadingMetrics && !metricsError && baselineRunId && optimiserRunId && !hasValues && (
        <p className="reports-empty-inline" role="status">
          The selected runs did not return measured metrics.
        </p>
      )}
      {!loadingMetrics && !metricsError && hasValues && (
        <>
          <div className="reports-chart" role="img" aria-label={imgLabel}>
            <ResponsiveContainer width="100%" height={300}>
              <BarChart data={disruptionRows} margin={{ top: 8, right: 12, left: 8, bottom: 52 }}>
                <CartesianGrid strokeDasharray="3 3" stroke="var(--color-border)" />
                <XAxis dataKey="metric" stroke="var(--color-text-muted)" label={{ value: 'Measured metric', position: 'insideBottom', offset: -14, fill: 'var(--color-text-muted)', fontSize: 11 }} />
                <YAxis stroke="var(--color-text-muted)" label={{ value: 'Proxy minutes', angle: -90, position: 'insideLeft', fill: 'var(--color-text-muted)', fontSize: 11 }} />
                <Tooltip />
                <Legend verticalAlign="bottom" wrapperStyle={{ paddingTop: 16 }} />
                <Bar dataKey="baseline" name="First-fit heuristic" fill="var(--color-warning)" stroke="var(--color-text)" strokeWidth={1} />
                <Bar dataKey="optimiser" name="Optimiser" fill={BAR_COLOUR} stroke="var(--color-text)" strokeWidth={1} />
              </BarChart>
            </ResponsiveContainer>
          </div>
          <DataTable
            caption="Baseline vs optimiser — selected run pair, measured metrics"
            columns={[
              { key: 'metric', label: 'Metric' },
              {
                key: 'baseline',
                label: 'First-fit heuristic',
                render: (row) => row.key === 'asset_availability_pct'
                  ? formatPercent(row.baseline)
                  : formatNumber(row.baseline),
              },
              {
                key: 'optimiser',
                label: 'Optimiser',
                render: (row) => row.key === 'asset_availability_pct'
                  ? formatPercent(row.optimiser)
                  : formatNumber(row.optimiser),
              },
            ]}
            rows={metricRows}
          />
          <p className="reports-plain-comparison" role="note">{plainComparison}</p>
        </>
      )}
    </section>
  )
}

function CsvExportCard({ runsQuery }) {
  const runs = runsQuery.data?.items ?? []
  const [selectedRunId, setSelectedRunId] = useState('')
  const [status, setStatus] = useState('')
  const [error, setError] = useState('')
  const [pending, setPending] = useState(false)

  const effectiveRunId = selectedRunId || runs[0]?.schedule_run_id || ''

  async function handleDownload() {
    if (!effectiveRunId) return
    setPending(true)
    setError('')
    setStatus('')
    try {
      const { blob, filename } = await downloadScheduleCsv(effectiveRunId)
      if (typeof URL !== 'undefined' && typeof URL.createObjectURL === 'function') {
        const url = URL.createObjectURL(blob)
        const anchor = document.createElement('a')
        anchor.href = url
        anchor.download = filename
        document.body.appendChild(anchor)
        anchor.click()
        document.body.removeChild(anchor)
        URL.revokeObjectURL(url)
      }
      setStatus(`Downloaded ${filename}. The file carries the SIMULATED demo disclaimer.`)
    } catch (downloadError) {
      setError(downloadError.message || 'The schedule CSV could not be downloaded.')
    } finally {
      setPending(false)
    }
  }

  return (
    <section className="reports-card" aria-label="Schedule CSV export">
      <header className="reports-card-header">
        <h2>Schedule CSV export</h2>
        <p>Download a run&apos;s assignment schedule as CSV. The request is authenticated and the file keeps its SIMULATED demo disclaimer.</p>
      </header>
      {runsQuery.isLoading && <p className="reports-empty-inline" role="status">Loading available runs…</p>}
      {!runsQuery.isLoading && runsQuery.isError && (
        <div className="reports-inline-error" role="alert">
          <span>{runsQuery.error.message}</span>
          <button type="button" className="reports-button" onClick={() => runsQuery.refetch()}>Retry runs</button>
        </div>
      )}
      {!runsQuery.isLoading && !runsQuery.isError && runs.length === 0 && (
        <p className="reports-empty-inline" role="status">No schedule runs are available to export.</p>
      )}
      {!runsQuery.isLoading && !runsQuery.isError && runs.length > 0 && (
        <div className="reports-export-controls">
          <label>
            <span>Schedule run</span>
            <select value={effectiveRunId} onChange={(event) => setSelectedRunId(event.target.value)}>
              {runs.map((run) => (
                <option key={run.schedule_run_id} value={run.schedule_run_id}>
                  {run.name || run.schedule_run_id} · {run.status} · {run.validation_status}
                </option>
              ))}
            </select>
          </label>
          <button type="button" className="reports-button" onClick={handleDownload} disabled={pending || !effectiveRunId}>
            {pending ? 'Preparing…' : 'Download CSV'}
          </button>
        </div>
      )}
      {status && <p className="reports-inline-success" role="status">{status}</p>}
      {error && <div className="reports-inline-error" role="alert">{error}</div>}
    </section>
  )
}

export default function ReportsPage() {
  const summaryQuery = useReportSummary()
  const runsQuery = useReportRuns()
  const [selectedBaselineRunId, setSelectedBaselineRunId] = useState('')
  const [selectedOptimiserRunId, setSelectedOptimiserRunId] = useState('')
  const summary = summaryQuery.data
  const runs = runsQuery.data?.items ?? []
  const baselineRuns = runs.filter((run) => (
    run.solver_name === 'MANUAL_BASELINE_GREEDY'
    && run.validation_status === 'VALID'
  ))
  const optimiserRuns = runs.filter((run) => (
    run.solver_name === 'CP-SAT'
    && ['OPTIMAL', 'FEASIBLE'].includes(run.status)
    && run.validation_status === 'VALID'
  ))
  const baselineRunId = selectedBaselineRunId || baselineRuns[0]?.schedule_run_id || ''
  const optimiserRunId = selectedOptimiserRunId || optimiserRuns[0]?.schedule_run_id || ''
  const baselineMetricsQuery = useReportRunMetrics(baselineRunId)
  const optimiserMetricsQuery = useReportRunMetrics(optimiserRunId)

  return (
    <main className="reports-page">
      <header className="reports-page-header">
        <div>
          <p className="reports-eyebrow">REPORTS & ANALYTICS</p>
          <h1 className="text-page-heading text-rs-text font-bold">Reports & Analytics</h1>
          <p className="reports-page-subtitle">
            Derived KPI charts from the RailSync API. All figures are SIMULATED / DERIVED planning outputs,
            never live Indian Railways data or operational authorisation.
          </p>
        </div>
          <DataBadge type="DERIVED" />
      </header>

      <p className="reports-filter-note">
        The reports summary endpoint does not currently accept date or corridor filters; every chart below
        reflects the latest active scenario and latest valid run across the demo corridor.
      </p>

      {summaryQuery.isLoading && (
        <div className="reports-loading" role="status">
          <p>Loading report summary…</p>
          <div className="reports-skeleton-grid" aria-hidden="true">
            {Array.from({ length: 4 }, (_, index) => <span className="reports-skeleton" key={index} />)}
          </div>
        </div>
      )}

      {!summaryQuery.isLoading && summaryQuery.isError && (
        <section className="reports-error-state" role="alert">
          <h2>Report summary could not be loaded</h2>
          <p>{summaryQuery.error.message}</p>
          <button type="button" className="reports-button" onClick={() => summaryQuery.refetch()}>Retry loading report</button>
        </section>
      )}

      {!summaryQuery.isLoading && !summaryQuery.isError && summary && (
        <>
          {(summary.tasks_by_department_and_priority?.length ?? 0) === 0
            && (summary.scheduled_count ?? 0) === 0
            && (summary.unassigned_count ?? 0) === 0
            && Object.keys(summary.block_utilisation_by_section ?? {}).length === 0
            && Object.keys(summary.conflicts_by_category ?? {}).length === 0 && (
              <section className="reports-empty-state" aria-label="No report data">
                <h2>No report data is available yet</h2>
                <p>Create or import simulated maintenance tasks and generate a schedule to populate these charts.</p>
                <a href="/maintenance">Open maintenance tasks</a>
              </section>
            )}
          <div className="reports-chart-grid">
            <TasksByDepartmentChart data={summary.tasks_by_department_and_priority ?? []} />
            <PriorityBandChart data={summary.tasks_by_department_and_priority ?? []} />
            <CompletedOverdueChart
              completed={summary.completed_task_count ?? 0}
              overdue={summary.overdue_task_count ?? 0}
            />
            <ScheduledUnassignedChart
              scheduled={summary.scheduled_count ?? 0}
              unassigned={summary.unassigned_count ?? 0}
            />
            <BlockUtilisationChart data={summary.block_utilisation_by_section ?? {}} />
            <ConflictCategoriesChart data={summary.conflicts_by_category ?? {}} />
            <AssetAvailabilityChart summary={summary} />
            <BaselineOptimiserChart
              runsQuery={runsQuery}
              baselineRuns={baselineRuns}
              optimiserRuns={optimiserRuns}
              baselineRunId={baselineRunId}
              optimiserRunId={optimiserRunId}
              onBaselineChange={setSelectedBaselineRunId}
              onOptimiserChange={setSelectedOptimiserRunId}
              baselineMetricsQuery={baselineMetricsQuery}
              optimiserMetricsQuery={optimiserMetricsQuery}
            />
          </div>

          <CsvExportCard runsQuery={runsQuery} />
        </>
      )}
    </main>
  )
}
