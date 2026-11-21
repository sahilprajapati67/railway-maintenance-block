import { useMemo, useState } from 'react'
import {
  useCurrentUser,
  useImportSmms,
  useMaintenanceReferenceData,
  useMaintenanceTasks,
} from '../../hooks/useMaintenance.js'
import EmptyState from '../../components/ui/EmptyState.jsx'
import TaskDetailDrawer from './TaskDetailDrawer.jsx'
import TaskFormModal from './TaskFormModal.jsx'
import { canWriteMaintenance, SEVERITIES } from './maintenanceUtils.js'

const INITIAL_FILTERS = {
  search: '',
  department_id: '',
  status: '',
  severity: '',
  section_id: '',
  due_after: '',
  due_before: '',
  sort: 'due_at',
  page: 1,
  page_size: 20,
}

function formatDue(value) {
  return value
    ? new Date(value).toLocaleDateString(undefined, { month: 'short', day: 'numeric', year: 'numeric' })
    : 'Not set'
}

function TableSkeleton() {
  return (
    <div className="maintenance-table-wrap" aria-label="Loading maintenance tasks" role="status">
      <table className="maintenance-table">
        <thead><tr>{['Task ID', 'Asset', 'Section', 'Department', 'Defect', 'Severity', 'Duration', 'Due', 'Status', 'Data'].map((column) => <th key={column}>{column}</th>)}</tr></thead>
        <tbody>
          {Array.from({ length: 5 }, (_, row) => (
            <tr key={row}>{Array.from({ length: 10 }, (_, cell) => <td key={cell}><span className="maintenance-skeleton" /></td>)}</tr>
          ))}
        </tbody>
      </table>
    </div>
  )
}

function ProvenanceBadge({ value }) {
  const source = value || 'UNKNOWN'
  return <span className={`maintenance-provenance provenance-${source.toLowerCase()}`}>{source}</span>
}

function TaskTable({ tasks, references, onSelect }) {
  const assets = references?.assets ?? []
  const sections = references?.sections ?? []
  const departments = references?.departments ?? []

  return (
    <div className="maintenance-table-wrap">
      <table className="maintenance-table">
        <thead>
          <tr>
            <th>Task ID</th><th>Asset</th><th>Section</th><th>Department</th><th>Defect</th>
            <th>Severity</th><th>Duration</th><th>Due</th><th>Status</th><th>Data</th>
          </tr>
        </thead>
        <tbody>
          {tasks.map((task) => {
            const asset = assets.find((item) => item.id === task.asset_id)
            const section = sections.find((item) => item.id === task.section_id)
            const department = departments.find((item) => item.id === task.department_id)
            return (
              <tr
                key={task.id}
                className="maintenance-task-row"
                tabIndex={0}
                aria-label={`Open task ${task.task_code}`}
                onClick={() => onSelect(task.id)}
                onKeyDown={(event) => {
                  if (event.key === 'Enter' || event.key === ' ') {
                    event.preventDefault()
                    onSelect(task.id)
                  }
                }}
              >
                <td><span className="maintenance-task-code">{task.task_code}</span><small>{task.title}</small></td>
                <td>{asset?.asset_code ?? task.asset_id.slice(0, 8)}</td>
                <td>{section?.section_code ?? task.section_id.slice(0, 8)}</td>
                <td>{department?.code ?? task.department_id.slice(0, 8)}</td>
                <td>{task.defect_category.replaceAll('_', ' ')}</td>
                <td><span className={`maintenance-severity severity-${task.severity.toLowerCase()}`}>{task.severity}</span><small>{task.urgency}</small></td>
                <td>{task.estimated_duration_minutes} min</td>
                <td>{formatDue(task.due_at)}</td>
                <td><span className={`maintenance-status status-${task.status.toLowerCase()}`}>{task.status.replaceAll('_', ' ')}</span></td>
                <td><ProvenanceBadge value={task.data_source_type} /></td>
              </tr>
            )
          })}
        </tbody>
      </table>
    </div>
  )
}

export default function MaintenancePage() {
  const [filters, setFilters] = useState(INITIAL_FILTERS)
  const [selectedTaskId, setSelectedTaskId] = useState(null)
  const [formTask, setFormTask] = useState(null)
  const [formOpen, setFormOpen] = useState(false)
  const [notice, setNotice] = useState('')
  const [importResult, setImportResult] = useState(null)
  const userQuery = useCurrentUser()
  const referencesQuery = useMaintenanceReferenceData()
  const taskFilters = useMemo(() => ({
    department_id: filters.department_id,
    status: filters.status,
    severity: filters.severity,
    section_id: filters.section_id,
    due_after: filters.due_after ? `${filters.due_after}T00:00:00` : '',
    due_before: filters.due_before ? `${filters.due_before}T23:59:59` : '',
    search: filters.search.trim(),
    sort: filters.sort,
    page: filters.page,
    page_size: filters.page_size,
  }), [filters])
  const tasksQuery = useMaintenanceTasks(taskFilters)
  const importMutation = useImportSmms()
  const user = userQuery.data
  const references = referencesQuery.data
  const tasks = tasksQuery.data?.items ?? []
  const total = tasksQuery.data?.total ?? 0
  const canCreate = user?.role === 'PLANNER' || user?.role === 'ADMIN' || user?.role === 'DEPARTMENT_COORDINATOR'
  const canImport = user?.role === 'PLANNER' || user?.role === 'ADMIN'
  const pageCount = Math.max(1, Math.ceil(total / filters.page_size))

  function setFilter(name, value) {
    setFilters((current) => ({ ...current, [name]: value, page: 1 }))
  }

  async function importFromSmms() {
    setNotice('')
    setImportResult(null)
    try {
      const result = await importMutation.mutateAsync()
      setImportResult(result)
    } catch (error) {
      setNotice(`SMMS import failed: ${error.message}`)
    }
  }

  function taskSaved(task) {
    setFormOpen(false)
    setFormTask(null)
    setSelectedTaskId(task.id)
    setNotice(`${task.task_code} saved successfully.`)
  }

  return (
    <div className="maintenance-page">
      <header className="maintenance-page-header">
        <div>
          <p className="maintenance-eyebrow">WORK MANAGEMENT</p>
          <h1 className="text-page-heading text-rs-text font-bold">Maintenance tasks</h1>
          <p className="text-rs-muted text-sm mt-1">Coordinate simulated and manual-demo maintenance requests across ENG, TRD, and SNT.</p>
        </div>
        <div className="maintenance-header-actions">
          {canImport && (
            <button type="button" className="maintenance-secondary-button" onClick={importFromSmms} disabled={importMutation.isPending}>
              {importMutation.isPending ? 'Importing…' : 'Import simulated SMMS'}
            </button>
          )}
          {canCreate && (
            <button type="button" className="maintenance-primary-button" onClick={() => {
              setFormTask(null)
              setFormOpen(true)
              setNotice('')
            }}>
              <span aria-hidden="true">＋</span> New task
            </button>
          )}
        </div>
      </header>

      <div className="maintenance-simulated-note">
        <span className="maintenance-simulated-dot" />
        SIMULATED WORKFLOW · No live railway systems or block authorisation
      </div>

      {(notice || importResult) && (
        <div className={notice ? 'maintenance-feedback maintenance-feedback-error' : 'maintenance-feedback'} role={notice ? 'alert' : 'status'}>
          {notice && <span>{notice}</span>}
          {importResult && <span>Simulated SMMS import confirmed: {importResult.created} created · {importResult.skipped} skipped.</span>}
          <button type="button" aria-label="Dismiss message" onClick={() => { setNotice(''); setImportResult(null) }}>×</button>
        </div>
      )}

      {userQuery.isError && <p className="maintenance-error-banner" role="alert">Could not load your account permissions: {userQuery.error.message}</p>}
      {referencesQuery.isError && (
        <div className="maintenance-error-banner" role="alert">
          <span>Reference data could not be loaded: {referencesQuery.error.message}</span>
          <button type="button" className="maintenance-text-button" onClick={() => referencesQuery.refetch()}>Retry</button>
        </div>
      )}

      <section className="maintenance-card" aria-label="Maintenance task filters">
        <div className="maintenance-filter-grid">
          <label className="maintenance-filter-search">
            <span>Search tasks</span>
            <input
              type="search"
              placeholder="Task code or title"
              value={filters.search}
              onChange={(event) => setFilter('search', event.target.value)}
            />
          </label>
          <label>
            <span>Department</span>
            <select value={filters.department_id} onChange={(event) => setFilter('department_id', event.target.value)}>
              <option value="">All departments</option>
              {(references?.departments ?? []).map((department) => <option key={department.id} value={department.id}>{department.code}</option>)}
            </select>
          </label>
          <label>
            <span>Status</span>
            <select value={filters.status} onChange={(event) => setFilter('status', event.target.value)}>
              <option value="">All statuses</option>
              {['OPEN', 'ASSESSED', 'IN_PROGRESS', 'SCHEDULED', 'COMPLETED', 'CANCELLED'].map((status) => <option key={status} value={status}>{status.replaceAll('_', ' ')}</option>)}
            </select>
          </label>
          <label>
            <span>Severity</span>
            <select value={filters.severity} onChange={(event) => setFilter('severity', event.target.value)}>
              <option value="">All severities</option>
              {SEVERITIES.map((severity) => <option key={severity} value={severity}>{severity}</option>)}
            </select>
          </label>
          <label>
            <span>Section</span>
            <select value={filters.section_id} onChange={(event) => setFilter('section_id', event.target.value)}>
              <option value="">All sections</option>
              {(references?.sections ?? []).map((section) => <option key={section.id} value={section.id}>{section.section_code}</option>)}
            </select>
          </label>
          <label>
            <span>Due from</span>
            <input type="date" value={filters.due_after} onChange={(event) => setFilter('due_after', event.target.value)} />
          </label>
          <label>
            <span>Due to</span>
            <input type="date" value={filters.due_before} onChange={(event) => setFilter('due_before', event.target.value)} />
          </label>
          <label>
            <span>Sort by</span>
            <select value={filters.sort} onChange={(event) => setFilter('sort', event.target.value)}>
              <option value="due_at">Due date</option>
              <option value="severity">Severity</option>
              <option value="reported_at">Reported date</option>
            </select>
          </label>
        </div>
        <div className="maintenance-list-summary">
          <span>{tasksQuery.isFetching ? 'Refreshing…' : `${total} ${total === 1 ? 'task' : 'tasks'}`}</span>
          <button type="button" className="maintenance-text-button" onClick={() => setFilters(INITIAL_FILTERS)}>Clear filters</button>
        </div>
      </section>

      {tasksQuery.isLoading && <TableSkeleton />}
      {tasksQuery.isError && (
        <section className="maintenance-error-state" role="alert">
          <h2>Tasks could not be loaded</h2>
          <p>{tasksQuery.error.message}</p>
          <button type="button" className="maintenance-secondary-button" onClick={() => tasksQuery.refetch()}>Retry loading tasks</button>
        </section>
      )}
      {!tasksQuery.isLoading && !tasksQuery.isError && tasks.length === 0 && (
        <section className="maintenance-empty">
          <EmptyState
            title={filters.search || filters.status || filters.department_id || filters.severity || filters.section_id || filters.due_after || filters.due_before ? 'No matching tasks' : 'No maintenance tasks yet'}
            description={filters.search || filters.status || filters.department_id || filters.severity || filters.section_id || filters.due_after || filters.due_before
              ? 'Try clearing one or more filters to see other maintenance requests.'
              : 'Create the first manual-demo request or import simulated SMMS records to populate the queue.'}
            icon={<span className="text-4xl" aria-hidden="true">▤</span>}
          />
          {canCreate && !total && <button type="button" className="maintenance-primary-button" onClick={() => { setFormTask(null); setFormOpen(true) }}>Create first task</button>}
        </section>
      )}
      {!tasksQuery.isLoading && !tasksQuery.isError && tasks.length > 0 && (
        <>
          <TaskTable
            tasks={tasks}
            references={references}
            onSelect={setSelectedTaskId}
          />
          <nav className="maintenance-pagination" aria-label="Task pages">
            <span>Page {filters.page} of {pageCount}</span>
            <label>
              <span>Rows</span>
              <select value={filters.page_size} onChange={(event) => setFilter('page_size', Number(event.target.value))}>
                {[10, 20, 50, 100].map((size) => <option key={size} value={size}>{size}</option>)}
              </select>
            </label>
            <button type="button" className="maintenance-secondary-button" disabled={filters.page <= 1} onClick={() => setFilters((current) => ({ ...current, page: current.page - 1 }))}>Previous</button>
            <button type="button" className="maintenance-secondary-button" disabled={filters.page >= pageCount} onClick={() => setFilters((current) => ({ ...current, page: current.page + 1 }))}>Next</button>
          </nav>
        </>
      )}

      {selectedTaskId && (
        <TaskDetailDrawer
          taskId={selectedTaskId}
          user={user}
          references={references}
          onClose={() => setSelectedTaskId(null)}
          onEdit={(task) => {
            if (canWriteMaintenance(user, task)) {
              setFormTask(task)
              setFormOpen(true)
            }
          }}
        />
      )}
      {formOpen && user && (
        <TaskFormModal
          task={formTask}
          user={user}
          references={references}
          onClose={() => { setFormOpen(false); setFormTask(null) }}
          onSaved={taskSaved}
        />
      )}
      {canImport && importMutation.isError && !notice && (
        <p className="sr-only" role="alert">SMMS import failed: {importMutation.error.message}</p>
      )}
    </div>
  )
}
