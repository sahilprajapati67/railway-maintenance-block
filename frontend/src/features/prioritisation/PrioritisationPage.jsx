import { useState } from 'react'
import {
  Bar,
  BarChart,
  CartesianGrid,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts'
import { useCurrentUser } from '../../hooks/useMaintenance.js'
import StatusPill from '../../components/ui/StatusPill.jsx'
import DataBadge from '../../components/ui/DataBadge.jsx'
import DeptTag from '../../components/ui/DeptTag.jsx'
import './prioritisation.css'
import {
  usePrioritisationDepartments,
  usePrioritisationModels,
  usePrioritisationResults,
  usePrioritisationTask,
  useRunPrioritisation,
} from '../../hooks/usePrioritisation.js'

const PAGE_SIZE = 20
const BAND_ICONS = {
  LOW: '○',
  MEDIUM: '◐',
  HIGH: '▲',
  CRITICAL: '◆',
}

function canRun(role) {
  return role === 'PLANNER' || role === 'ADMIN'
}

function PriorityBand({ band }) {
  return (
    <span className={`priority-band priority-band-${band?.toLowerCase() ?? 'unknown'}`}>
      <span aria-hidden="true">{BAND_ICONS[band] ?? '•'}</span>
      <StatusPill status={band} label={band ?? 'UNKNOWN'} />
    </span>
  )
}

function ResultsSkeleton() {
  return (
    <div className="priority-table-wrap" role="status" aria-label="Loading priority results">
      <table className="priority-table">
        <thead><tr>{['Task', 'Department', 'Score', 'Priority band', 'Model', 'Source'].map((name) => <th key={name}>{name}</th>)}</tr></thead>
        <tbody>
          {Array.from({ length: 5 }, (_, row) => (
            <tr key={row}>{Array.from({ length: 6 }, (_, cell) => <td key={cell}><span className="priority-skeleton" /></td>)}</tr>
          ))}
        </tbody>
      </table>
    </div>
  )
}

function ExplanationDrawer({ taskId, onClose }) {
  const query = usePrioritisationTask(taskId)
  const result = query.data
  const isMl = result?.model_type === 'ML'
  const factors = isMl
    ? result?.rule_reference?.factors ?? []
    : result?.explanation ?? []
  const chartData = factors
    .filter((factor) => Number.isFinite(Number(factor.contribution)))
    .map((factor) => ({
      factor: ({
        severity: 'Severity',
        asset_criticality: 'Asset criticality',
        urgency: 'Urgency',
        overdue: 'Overdue',
        impact: 'Operational impact',
        condition_score: 'Condition score',
      })[factor.factor] ?? factor.factor,
      contribution: Number(factor.contribution),
    }))
  const featureValues = result?.feature_values ?? {}

  return (
    <div
      className="priority-overlay"
      role="presentation"
      onMouseDown={(event) => {
        if (event.target === event.currentTarget) onClose()
      }}
    >
      <aside className="priority-drawer" role="dialog" aria-modal="true" aria-labelledby="priority-drawer-title">
        <header className="priority-drawer-header">
          <div>
            <p className="priority-eyebrow">TASK EXPLANATION</p>
            <h2 id="priority-drawer-title">{result?.task_code ?? 'Priority details'}</h2>
            {result?.title && <p className="priority-drawer-subtitle">{result.title}</p>}
          </div>
          <button type="button" className="priority-close" aria-label="Close explanation" onClick={onClose}>×</button>
        </header>

        {query.isLoading && <p className="priority-drawer-message" role="status">Loading task explanation…</p>}
        {query.isError && (
          <div className="priority-drawer-message" role="alert">
            <p>{query.error.message}</p>
            <button type="button" className="maintenance-secondary-button" onClick={() => query.refetch()}>Retry</button>
          </div>
        )}
        {result && (
          <div className="priority-drawer-body">
            <div className="priority-result-summary">
              <PriorityBand band={result.priority_band} />
              <strong>{Number(result.score).toFixed(2)} / 100</strong>
            </div>
            <p className="priority-safety-note">Planning aid only — not a safety assessment.</p>

            <section className="priority-detail-section" aria-labelledby="priority-factors-heading">
              <h3 id="priority-factors-heading">
                {isMl ? 'Rule-based reference breakdown' : 'Factor contributions'}
              </h3>
              {chartData.length > 0 && (
                <div
                  className="priority-chart"
                  role="img"
                  aria-label={`${isMl ? 'Rule-based reference breakdown' : 'Factor contribution chart'}: ${chartData.map((item) => `${item.factor} ${item.contribution} points`).join(', ')}`}
                >
                  <ResponsiveContainer width="100%" height={Math.max(150, chartData.length * 38)}>
                    <BarChart data={chartData} layout="vertical" margin={{ left: 18, right: 12, top: 4, bottom: 4 }}>
                      <CartesianGrid strokeDasharray="3 3" stroke="var(--color-border)" />
                      <XAxis type="number" domain={[0, 'dataMax']} stroke="var(--color-text-muted)" />
                      <YAxis dataKey="factor" type="category" width={150} stroke="var(--color-text-muted)" />
                      <Tooltip />
                      <Bar dataKey="contribution" fill="var(--color-ai)" radius={[0, 4, 4, 0]} />
                    </BarChart>
                  </ResponsiveContainer>
                </div>
              )}
              {isMl && result.rule_reference && (
                <p className="priority-drawer-subtitle">
                  {result.rule_reference.label}: {Number(result.rule_reference.score).toFixed(2)} / 100 · {result.rule_reference.priority_band}
                </p>
              )}
              <ul className="priority-factor-list">
                {factors.map((factor, index) => (
                  <li key={`${factor.factor}-${index}`}>
                    <div className="priority-factor-heading">
                      <strong>{factor.factor}</strong>
                      <span>{Number(factor.contribution).toFixed(2)} points</span>
                    </div>
                    <p>{factor.reason}</p>
                  </li>
                ))}
              </ul>
            </section>

            <section className="priority-detail-section">
              <h3>Derived inputs and provenance</h3>
              <dl className="priority-detail-grid">
                <div><dt>Operational impact</dt><dd>{featureValues.operational_impact ? `DERIVED · ${featureValues.operational_impact}` : 'Not returned'}</dd></div>
                <div><dt>Train runs counted</dt><dd>{featureValues.operational_impact_train_run_count ?? 'Not returned'}</dd></div>
                <div><dt>Condition score</dt><dd>{featureValues.null_substituted ? 'NULL treated as 50' : featureValues.condition_score ?? 'Not returned'}</dd></div>
                <div><dt>as_of</dt><dd>{result.as_of ?? 'Not returned by API'}</dd></div>
              </dl>
            </section>

            <section className="priority-detail-section">
              <h3>{isMl ? 'ML result' : 'Scoring model'}</h3>
              <p>{result.model_type} · {result.model_version}</p>
              {isMl && (
                <>
                  <p>{result.priority_band} · {Number(result.score).toFixed(2)} / 100</p>
                  {(result.notices ?? []).map((notice) => (
                    <p className="priority-disclosure" key={notice}>{notice}</p>
                  ))}
                </>
              )}
              {result.model_type === 'RULE_BASED' && (
                <p className="priority-fallback">Rule-based fallback: {result.model_version}.</p>
              )}
            </section>
          </div>
        )}
      </aside>
    </div>
  )
}

function ConfusionMatrix({ matrix }) {
  if (!matrix?.labels?.length || !matrix?.matrix?.length) return null
  return (
    <div className="priority-matrix-wrap">
      <table className="priority-matrix">
        <caption>Confusion matrix · actual rows, predicted columns</caption>
        <thead>
          <tr><th scope="col">Actual ↓ / Predicted →</th>{matrix.labels.map((label) => <th scope="col" key={label}>{label}</th>)}</tr>
        </thead>
        <tbody>
          {matrix.matrix.map((row, index) => (
            <tr key={matrix.labels[index]}>
              <th scope="row">{matrix.labels[index]}</th>
              {row.map((count, cell) => <td key={`${index}-${cell}`}>{count}</td>)}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  )
}

function ModelsSection({ query }) {
  const models = query.data?.models ?? []
  return (
    <section className="priority-models-card" aria-labelledby="priority-models-title">
      <div className="priority-section-heading">
        <div>
          <p className="priority-eyebrow">MODEL INFORMATION</p>
          <h2 id="priority-models-title">Models</h2>
        </div>
        <span className="priority-synthetic-label">Synthetic labels — not real-world performance</span>
      </div>
      {query.isLoading && <p role="status">Loading model metadata…</p>}
      {query.isError && (
        <div className="priority-inline-error" role="alert">
          <span>{query.error.message}</span>
          <button type="button" className="maintenance-text-button" onClick={() => query.refetch()}>Retry</button>
        </div>
      )}
      {!query.isLoading && !query.isError && models.length === 0 && (
        <p className="priority-muted">No trained model artifact is available. Rule-based scoring remains the active fallback.</p>
      )}
      {models.map((model) => (
        <article className="priority-model" key={model.model_version}>
          <h3>{model.model_version}</h3>
          <dl className="priority-model-metrics">
            <div><dt>Training date</dt><dd>{model.training_date}</dd></div>
            <div><dt>Feature schema</dt><dd>{model.feature_schema_version}</dd></div>
            <div><dt>Macro F1</dt><dd>{Number(model.macro_f1).toFixed(3)}</dd></div>
            <div><dt>Macro precision</dt><dd>{Number(model.macro_precision).toFixed(3)}</dd></div>
            <div><dt>Macro recall</dt><dd>{Number(model.macro_recall).toFixed(3)}</dd></div>
            <div><dt>Per-class precision / recall</dt><dd>
              {model.confusion_matrix?.labels?.map((label) => (
                <span className="priority-class-metric" key={label}>
                  {label}: {Number(model.per_class_precision?.[label] ?? 0).toFixed(2)} / {Number(model.per_class_recall?.[label] ?? 0).toFixed(2)}
                </span>
              ))}
            </dd></div>
          </dl>
          <ConfusionMatrix matrix={model.confusion_matrix} />
        </article>
      ))}
    </section>
  )
}

export default function PrioritisationPage() {
  const [departmentId, setDepartmentId] = useState('')
  const [priorityBand, setPriorityBand] = useState('')
  const [page, setPage] = useState(1)
  const [selectedTaskId, setSelectedTaskId] = useState(null)
  const [runError, setRunError] = useState('')
  const [runNotice, setRunNotice] = useState('')
  const userQuery = useCurrentUser()
  const departmentQuery = usePrioritisationDepartments()
  const modelsQuery = usePrioritisationModels()
  const filters = { department_id: departmentId, priority_band: priorityBand, page, page_size: PAGE_SIZE }
  const resultsQuery = usePrioritisationResults(filters)
  const runMutation = useRunPrioritisation()
  const user = userQuery.data
  const mayRun = canRun(user?.role)
  const results = resultsQuery.data?.items ?? []
  const total = resultsQuery.data?.total ?? 0
  const pages = Math.max(1, Math.ceil(total / PAGE_SIZE))

  function updateFilter(setter, value) {
    setter(value)
    setPage(1)
  }

  async function recalculate() {
    setRunError('')
    setRunNotice('')
    try {
      const scored = await runMutation.mutateAsync()
      setRunNotice(`Prioritisation run confirmed for ${scored.length} eligible task${scored.length === 1 ? '' : 's'}.`)
    } catch (error) {
      setRunError(error.message || 'Prioritisation could not be recalculated.')
    }
  }

  return (
    <main className="prioritisation-page">
      <header className="prioritisation-header">
        <div>
          <p className="priority-eyebrow">AI DECISION SUPPORT</p>
          <h1 className="text-page-heading text-rs-text font-bold">AI Prioritisation</h1>
          <p className="text-rs-muted text-sm mt-1">Explainable task scoring for planning support. Scores are not certainty or a safety assessment.</p>
        </div>
        {mayRun && (
          <button
            type="button"
            className="maintenance-primary-button"
            onClick={recalculate}
            disabled={runMutation.isPending}
          >
            {runMutation.isPending ? 'Recalculating…' : 'Recalculate'}
          </button>
        )}
      </header>

      <div className="priority-simulated-note">
        <span className="priority-simulated-badge">SIMULATED</span>
        Scores and model results are simulated decision-support outputs.
      </div>

      {runError && <p className="priority-inline-error" role="alert">{runError}</p>}
      {runNotice && <p className="priority-inline-success" role="status">{runNotice}</p>}
      {userQuery.isError && (
        <div className="priority-inline-error" role="alert">
          <span>{userQuery.error.message}</span>
          <button type="button" className="maintenance-text-button" onClick={() => userQuery.refetch()}>Retry account</button>
        </div>
      )}

      <section className="priority-filter-card" aria-label="Prioritisation filters">
        <label>
          <span>Department</span>
          <select value={departmentId} onChange={(event) => updateFilter(setDepartmentId, event.target.value)}>
            <option value="">All departments</option>
            {(departmentQuery.data?.items ?? []).map((department) => (
              <option key={department.id} value={department.id}>{department.code}</option>
            ))}
          </select>
        </label>
        <label>
          <span>Priority band</span>
          <select value={priorityBand} onChange={(event) => updateFilter(setPriorityBand, event.target.value)}>
            <option value="">All bands</option>
            {['LOW', 'MEDIUM', 'HIGH', 'CRITICAL'].map((band) => <option key={band} value={band}>{band}</option>)}
          </select>
        </label>
        <span className="priority-result-count">{resultsQuery.isFetching ? 'Refreshing…' : `${total} scored task${total === 1 ? '' : 's'}`}</span>
      </section>

      {resultsQuery.isLoading && <ResultsSkeleton />}
      {resultsQuery.isError && (
        <section className="priority-error-state" role="alert">
          <h2>Priority results could not be loaded</h2>
          <p>{resultsQuery.error.message}</p>
          <button type="button" className="maintenance-secondary-button" onClick={() => resultsQuery.refetch()}>Retry loading results</button>
        </section>
      )}
      {!resultsQuery.isLoading && !resultsQuery.isError && results.length === 0 && (
        <section className="priority-empty-state">
          <h2>No priority results yet</h2>
          <p>{mayRun ? 'Run prioritisation to score eligible OPEN and ASSESSED tasks.' : 'A planner or admin must run prioritisation before results appear.'}</p>
          {mayRun && (
            <button type="button" className="maintenance-primary-button" onClick={recalculate} disabled={runMutation.isPending}>
              {runMutation.isPending ? 'Recalculating…' : 'Run prioritisation'}
            </button>
          )}
        </section>
      )}
      {!resultsQuery.isLoading && !resultsQuery.isError && results.length > 0 && (
        <>
          <div className="priority-table-wrap">
            <table className="priority-table">
              <thead>
                <tr>
                  <th scope="col">Task</th>
                  <th scope="col">Department</th>
                  <th scope="col">Score</th>
                  <th scope="col">Priority band</th>
                  <th scope="col">Model</th>
                  <th scope="col">Source</th>
                </tr>
              </thead>
              <tbody>
                {results.map((result) => (
                  <tr key={result.id}>
                    <td>
                      <button type="button" className="priority-task-link" onClick={() => setSelectedTaskId(result.task_id)}>
                        <strong>{result.task_code}</strong>
                        <span>{result.title}</span>
                      </button>
                    </td>
                    <td><DeptTag code={result.department_code} /></td>
                    <td className="priority-score">{Number(result.score).toFixed(2)} / 100</td>
                    <td><PriorityBand band={result.priority_band} /></td>
                    <td><span>{result.model_type}</span><small>{result.model_version}</small></td>
                    <td>
                      <span className="priority-ai-badge">AI-generated</span>
                      <DataBadge type={result.data_status || 'DERIVED'} />
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          <nav className="priority-pagination" aria-label="Priority result pages">
            <span>Page {page} of {pages}</span>
            <div>
              <button type="button" className="maintenance-secondary-button" disabled={page <= 1} onClick={() => setPage((value) => value - 1)}>Previous</button>
              <button type="button" className="maintenance-secondary-button" disabled={page >= pages} onClick={() => setPage((value) => value + 1)}>Next</button>
            </div>
          </nav>
        </>
      )}

      <ModelsSection query={modelsQuery} />
      {selectedTaskId && <ExplanationDrawer taskId={selectedTaskId} onClose={() => setSelectedTaskId(null)} />}
    </main>
  )
}
