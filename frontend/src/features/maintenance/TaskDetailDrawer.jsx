import { useState } from 'react'
import {
  useChangeMaintenanceTaskStatus,
  useMaintenanceTask,
  useMaintenanceTaskHistory,
} from '../../hooks/useMaintenance.js'
import { canWriteMaintenance, VALID_NEXT_STATUSES } from './maintenanceUtils.js'
import StatusPill from '../../components/ui/StatusPill.jsx'
import DataBadge from '../../components/ui/DataBadge.jsx'
import DeptTag from '../../components/ui/DeptTag.jsx'

function formatDate(value) {
  if (!value) return '—'
  return new Date(value).toLocaleString()
}

function Value({ label, children }) {
  return (
    <div className="maintenance-detail-value">
      <dt>{label}</dt>
      <dd>{children || '—'}</dd>
    </div>
  )
}

export default function TaskDetailDrawer({ taskId, user, references, onClose, onEdit }) {
  const taskQuery = useMaintenanceTask(taskId)
  const historyQuery = useMaintenanceTaskHistory(taskId)
  const statusMutation = useChangeMaintenanceTaskStatus()
  const [actionError, setActionError] = useState('')
  const task = taskQuery.data
  const writable = canWriteMaintenance(user, task)
  const assets = references?.assets ?? []
  const asset = assets.find((item) => item.id === task?.asset_id)
  const section = references?.sections?.find((item) => item.id === task?.section_id)
  const department = references?.departments?.find((item) => item.id === task?.department_id)
  const nextStatuses = VALID_NEXT_STATUSES[task?.status] ?? []

  async function changeStatus(status) {
    setActionError('')
    try {
      await statusMutation.mutateAsync({ taskId, status })
    } catch (error) {
      setActionError(error.message || 'Status update failed.')
    }
  }

  return (
    <div className="maintenance-overlay maintenance-drawer-overlay" role="presentation" onMouseDown={(event) => {
      if (event.target === event.currentTarget) onClose()
    }}>
      <aside className="maintenance-drawer" role="dialog" aria-modal="true" aria-labelledby="task-detail-title">
        <header className="maintenance-panel-header">
          <div>
            <p className="maintenance-eyebrow">TASK DETAILS</p>
            <h2 id="task-detail-title">{task?.task_code ?? 'Maintenance task'}</h2>
          </div>
          <button type="button" className="maintenance-icon-button" aria-label="Close task details" onClick={onClose}>×</button>
        </header>

        {taskQuery.isLoading && <div className="maintenance-drawer-body"><p role="status">Loading task details…</p></div>}
        {taskQuery.isError && (
          <div className="maintenance-drawer-body">
            <p className="maintenance-form-error" role="alert">{taskQuery.error.message}</p>
            <button type="button" className="maintenance-secondary-button" onClick={() => taskQuery.refetch()}>Retry</button>
          </div>
        )}
        {task && (
          <>
            <div className="maintenance-drawer-body">
              <div className="flex items-start justify-between gap-3">
                <div>
                  <h3 className="text-lg font-semibold">{task.title}</h3>
                  <p className="mt-1 text-sm text-rs-muted">{task.description || 'No description provided.'}</p>
                </div>
                <StatusPill status={task.status} label={task.status.replaceAll('_', ' ')} />
              </div>
              <DataBadge type={task.data_source_type || 'DERIVED'} />

              {actionError && <p role="alert" className="maintenance-form-error mt-4">{actionError}</p>}

              <section className="maintenance-detail-section">
                <h3>Request</h3>
                <dl className="maintenance-detail-grid">
                  <Value label="Defect">{task.defect_category.replaceAll('_', ' ')}</Value>
                  <Value label="Severity">{task.severity}</Value>
                  <Value label="Urgency">{task.urgency}</Value>
                  <Value label="Duration">{task.estimated_duration_minutes} min</Value>
                  <Value label="Reported">{formatDate(task.reported_at)}</Value>
                  <Value label="Due">{formatDate(task.due_at)}</Value>
                  <Value label="Department">{department ? <><DeptTag code={department.code} /> {department.name}</> : task.department_id}</Value>
                  <Value label="Section">{section?.section_code ?? task.section_id}</Value>
                </dl>
              </section>

              <section className="maintenance-detail-section">
                <h3>Asset</h3>
                <dl className="maintenance-detail-grid">
                  <Value label="Asset">{asset ? `${asset.asset_code} · ${asset.name}` : task.asset_id}</Value>
                  <Value label="Type">{asset?.asset_type?.replaceAll('_', ' ')}</Value>
                  <Value label="Criticality">{asset?.criticality}</Value>
                  <Value label="Condition">{asset?.condition_score ?? '—'}</Value>
                </dl>
              </section>

              <section className="maintenance-detail-section">
                <h3>Resource requirements</h3>
                <div className="maintenance-tag-list">
                  {(task.required_skills ?? []).map((skill) => <span className="maintenance-tag" key={skill}>Skill · {skill.replaceAll('_', ' ')}</span>)}
                  {(task.required_equipment ?? []).map((equipment) => <span className="maintenance-tag" key={equipment}>Equipment · {equipment.replaceAll('_', ' ')}</span>)}
                  {!task.required_skills?.length && !task.required_equipment?.length && <span className="text-sm text-rs-muted">No resource requirements recorded.</span>}
                </div>
              </section>

              <section className="maintenance-detail-section">
                <h3>Audit history</h3>
                {historyQuery.isLoading && <p className="text-sm text-rs-muted">Loading history…</p>}
                {historyQuery.isError && (
                  <div>
                    <p className="text-sm text-rs-red">{historyQuery.error.message}</p>
                    <button type="button" className="maintenance-text-button" onClick={() => historyQuery.refetch()}>Retry history</button>
                  </div>
                )}
                {!historyQuery.isLoading && !historyQuery.isError && historyQuery.data?.items?.length === 0 && (
                  <p className="text-sm text-rs-muted">No audit events recorded.</p>
                )}
                <ol className="maintenance-history">
                  {(historyQuery.data?.items ?? []).map((event) => (
                    <li key={event.id}>
                      <span className="maintenance-history-dot" />
                      <div>
                        <p>{event.action.replaceAll('_', ' ')}</p>
                        <time>{formatDate(event.created_at)}</time>
                        {event.after_data?.status && <small>Status: {event.after_data.status.replaceAll('_', ' ')}</small>}
                      </div>
                    </li>
                  ))}
                </ol>
              </section>
            </div>

            <footer className="maintenance-drawer-actions">
              {writable && <button type="button" className="maintenance-secondary-button" onClick={() => onEdit(task)}>Edit task</button>}
              <span className="flex-1" />
              {writable && nextStatuses.map((status) => (
                <button
                  type="button"
                  key={status}
                  className={status === 'CANCELLED' ? 'maintenance-danger-button' : 'maintenance-primary-button'}
                  disabled={statusMutation.isPending}
                  onClick={() => changeStatus(status)}
                >
                  {status === 'IN_PROGRESS' ? 'Start work' : status === 'ASSESSED' ? 'Assess' : status === 'COMPLETED' ? 'Complete' : 'Cancel task'}
                </button>
              ))}
            </footer>
          </>
        )}
      </aside>
    </div>
  )
}
