import { useCallback, useEffect, useMemo, useState } from 'react'
import { Link } from 'react-router-dom'
import { apiFetch } from '../../lib/apiClient.js'

const CATEGORIES = ['TRAIN_DELAY_BLOCK_IMPACT', 'RESOURCE_SHORTAGE', 'OVERDUE_CRITICAL_TASK', 'BLOCK_CONFLICT', 'LOW_UTILISATION', 'SOLVER_INFEASIBLE']
const canManage = (role) => ['PLANNER', 'ADMIN'].includes(role)

function linkedEntity(alert) {
  const payload = alert.payload ?? {}
  if (alert.schedule_run_id) return { label: `Run ${String(alert.schedule_run_id).slice(0, 8)}`, to: `/scheduling?run=${alert.schedule_run_id}` }
  const taskId = payload.task_id ?? payload.maintenance_task_id
  if (taskId) return { label: `Task ${String(taskId).slice(0, 8)}`, to: `/maintenance?task=${taskId}` }
  const sectionId = payload.section_id ?? payload.railway_section_id
  if (sectionId) return { label: `Section ${String(sectionId).slice(0, 8)}`, to: `/maintenance?section=${sectionId}` }
  return { label: `Corridor ${String(alert.corridor_id ?? '').slice(0, 8) || '—'}`, to: '/operations' }
}

function formatAlertTime(value) {
  if (!value) return 'Time unavailable'
  const date = new Date(value)
  if (Number.isNaN(date.getTime())) return 'Time unavailable'
  return new Intl.DateTimeFormat('en-IN', {
    timeZone: 'Asia/Kolkata', dateStyle: 'medium', timeStyle: 'short',
  }).format(date) + ' IST'
}

export default function AlertsPanel({ open, onClose, liveEvents, connected, stale, role, onOpenCount }) {
  const [alerts, setAlerts] = useState([])
  const [allOpenCount, setAllOpenCount] = useState(0)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState('')
  const [filters, setFilters] = useState({ status: '', severity: '', category: '' })
  const [total, setTotal] = useState(0)
  const [notice, setNotice] = useState('')
  const [busy, setBusy] = useState('')
  const mayManage = canManage(role)

  const query = useMemo(() => {
    const params = new URLSearchParams({ page: '1', page_size: '100' })
    Object.entries(filters).forEach(([key, value]) => value && params.set(key, value))
    return params.toString()
  }, [filters])

  const refresh = useCallback(async () => {
    setLoading(true)
    setError('')
    try {
      const result = await apiFetch(`/api/v1/dashboard/alerts?${query}`)
      setAlerts(result.items ?? [])
      const resultAlerts = result.items ?? []
      setTotal(result.total ?? resultAlerts.length)
      if (!filters.status && !filters.severity && !filters.category) {
        const count = resultAlerts.filter((alert) => alert.status === 'OPEN').length
        setAllOpenCount(count)
        onOpenCount?.(count)
      }
    } catch (cause) {
      setError(cause.message || 'Could not load alerts')
    } finally {
      setLoading(false)
    }
  }, [query, filters, onOpenCount])

  useEffect(() => { refresh() }, [refresh])

  useEffect(() => {
    const event = liveEvents?.at(-1)
    if (!event) return
    setNotice(event.message || 'A new simulated planning alert arrived')
    const timeout = window.setTimeout(() => setNotice(''), 4500)
    refresh()
    return () => window.clearTimeout(timeout)
  }, [liveEvents, refresh])

  async function changeStatus(alert, status) {
    setBusy(alert.id)
    setError('')
    try {
      const updated = await apiFetch(`/api/v1/dashboard/alerts/${alert.id}`, {
        method: 'PATCH', body: JSON.stringify({ status }),
      })
      setAlerts((current) => current.map((item) => item.id === alert.id ? updated : item))
      if (alert.status === 'OPEN' && updated.status !== 'OPEN') {
        setAllOpenCount((count) => Math.max(0, count - 1))
        onOpenCount?.((count) => Math.max(0, count - 1))
      }
      setNotice(`Alert ${status.toLowerCase()}`)
      window.setTimeout(() => setNotice(''), 3000)
    } catch (cause) {
      setError(cause.message || 'Could not update alert')
    } finally {
      setBusy('')
    }
  }

  async function evaluate() {
    setBusy('evaluate')
    setError('')
    try {
      await apiFetch('/api/v1/dashboard/alerts/evaluate', { method: 'POST', body: JSON.stringify({}) })
      await refresh()
      setNotice('Evaluation complete')
      window.setTimeout(() => setNotice(''), 3000)
    } catch (cause) {
      setError(cause.message || 'Could not evaluate alerts')
    } finally {
      setBusy('')
    }
  }

  const openCount = alerts.filter((alert) => alert.status === 'OPEN').length
  return (
    <>
      {notice && <div className="alerts-toast" role="status"><span className="alerts-source">SIMULATED</span> {notice}</div>}
      {open && <>
        <button className="alerts-backdrop" aria-label="Close alerts" onClick={onClose} />
        <aside className="alerts-panel" role="dialog" aria-modal="true" aria-labelledby="alerts-title">
          <header className="alerts-header">
            <div><h2 id="alerts-title">Planning alerts</h2><p>{filters.status ? `${openCount} open in current results` : `${allOpenCount} open`}</p></div>
            <button aria-label="Close alerts panel" onClick={onClose}>×</button>
          </header>
          <p className={`alerts-connection ${connected ? 'is-connected' : 'is-stale'}`} role="status">
            {connected ? 'Live updates connected' : stale ? 'Offline · showing last available data' : 'Connecting to live updates'}
          </p>
          {mayManage && <button className="alerts-evaluate" onClick={evaluate} disabled={busy === 'evaluate'}>{busy === 'evaluate' ? 'Evaluating…' : 'Evaluate now'}</button>}
          <div className="alerts-filters" aria-label="Alert filters">
            <label>Status<select aria-label="Filter by status" value={filters.status} onChange={(e) => setFilters({ ...filters, status: e.target.value })}><option value="">All statuses</option>{['OPEN', 'ACKNOWLEDGED', 'RESOLVED'].map((x) => <option key={x}>{x}</option>)}</select></label>
            <label>Severity<select aria-label="Filter by severity" value={filters.severity} onChange={(e) => setFilters({ ...filters, severity: e.target.value })}><option value="">All severities</option>{['WARNING', 'CRITICAL'].map((x) => <option key={x}>{x}</option>)}</select></label>
            <label>Category<select aria-label="Filter by category" value={filters.category} onChange={(e) => setFilters({ ...filters, category: e.target.value })}><option value="">All categories</option>{CATEGORIES.map((x) => <option key={x}>{x}</option>)}</select></label>
          </div>
          {loading && <p className="alerts-state" role="status">Loading alerts…</p>}
          {!loading && error && <p className="alerts-state alerts-error" role="alert">Could not load alerts: {error} <button onClick={refresh}>Retry</button></p>}
          {!loading && !error && alerts.length === 0 && <p className="alerts-state">No alerts</p>}
          {!loading && !error && <div className="alerts-list">{alerts.map((alert) => {
            const entity = linkedEntity(alert)
            return <article className="alerts-card" key={alert.id}>
              <div className="alerts-card-meta"><span className={`alerts-severity severity-${alert.severity?.toLowerCase()}`}>{alert.severity}</span><span>{alert.category}</span><span className="alerts-source">{alert.data_source_type}</span></div>
              <p className="alerts-message">{alert.message}</p>
              <div className="alerts-card-details"><span>{formatAlertTime(alert.created_at)}</span><span>Status: {alert.status}</span><Link to={entity.to} onClick={onClose}>{entity.label}</Link></div>
              {mayManage && alert.status !== 'RESOLVED' && <div className="alerts-actions">{alert.status === 'OPEN' && <button disabled={busy === alert.id} onClick={() => changeStatus(alert, 'ACKNOWLEDGED')}>Acknowledge</button>}<button disabled={busy === alert.id} onClick={() => changeStatus(alert, 'RESOLVED')}>Resolve</button></div>}
            </article>
          })}</div>}
          {!loading && !error && total > alerts.length && <p className="alerts-more">Showing {alerts.length} of {total}. Use filters to narrow results.</p>}
        </aside>
      </>}
    </>
  )
}
