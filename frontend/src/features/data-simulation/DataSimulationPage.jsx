import { useCallback, useEffect, useState } from 'react'
import { apiFetch } from '../../lib/apiClient.js'
import { getStoredUser } from '../../lib/authStore.js'
import DataBadge from '../../components/ui/DataBadge.jsx'
import StatusPill from '../../components/ui/StatusPill.jsx'
import './data-simulation.css'

const canManage = (role) => ['PLANNER', 'ADMIN'].includes(role)
const provenanceTypes = ['PUBLIC_REFERENCE', 'SIMULATED', 'MANUAL_DEMO', 'DERIVED']

export default function DataSimulationPage() {
  const [sources, setSources] = useState(null)
  const [scenarios, setScenarios] = useState([])
  const [simulation, setSimulation] = useState(null)
  const [selectedDataset, setSelectedDataset] = useState(null)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState('')
  const [actionError, setActionError] = useState('')
  const [busy, setBusy] = useState('')
  const [result, setResult] = useState(null)
  const user = getStoredUser()
  const mayManage = canManage(user?.role)

  const loadPage = useCallback(async () => {
    setLoading(true)
    setError('')
    try {
      const [sourceData, scenarioData, simulationState] = await Promise.all([
        apiFetch('/api/v1/data/sources'),
        apiFetch('/api/v1/simulation/scenarios'),
        apiFetch('/api/v1/simulation/state').catch(() => null),
      ])
      setSources(sourceData)
      setScenarios(scenarioData.items ?? [])
      setSimulation(simulationState)
    } catch (cause) {
      setError(cause.message || 'Could not load data and simulation information')
    } finally {
      setLoading(false)
    }
  }, [])

  useEffect(() => { loadPage() }, [loadPage])

  async function runAction(action, key, confirmMessage) {
    if (confirmMessage && !window.confirm(confirmMessage)) return
    setBusy(key)
    setActionError('')
    setResult(null)
    try {
      const response = await action()
      setResult(response)
      if (key.startsWith('activate:')) {
        setSimulation(response)
        setScenarios((items) => items.map((item) => ({ ...item, is_active: item.id === response.scenario_id })))
      } else {
        setSimulation(response)
      }
    } catch (cause) {
      setActionError(cause.message || 'The server could not complete this action')
    } finally {
      setBusy('')
    }
  }

  async function changeSpeed(speed_multiplier) {
    await runAction(() => apiFetch('/api/v1/simulation/speed', {
      method: 'PATCH', body: JSON.stringify({ speed_multiplier }),
    }), `speed:${speed_multiplier}`)
  }

  const scale = sources?.simulation_time_scale
  const connectorList = sources?.connectors ?? []
  const datasets = sources?.datasets ?? []
  const counts = sources?.provenance_counts ?? {}

  return (
    <div className="data-simulation-page">
      <header className="data-simulation-heading">
        <div>
          <h1 className="text-page-heading text-rs-text font-bold">Data &amp; Simulation</h1>
          <p className="text-rs-muted text-sm mt-1">Inspect dataset provenance and control the deterministic demo simulation.</p>
        </div>
        <DataBadge type="SIMULATED" />
      </header>

      {loading && <div className="data-sim-state" role="status"><span className="sr-only">Loading data sources and scenarios…</span><span className="data-sim-loading-skeleton" /><span className="data-sim-loading-skeleton" /><span className="data-sim-loading-skeleton" /></div>}
      {!loading && error && <div className="data-sim-error" role="alert">{error}<button onClick={loadPage}>Retry</button></div>}
      {!loading && !error && <>
        {actionError && <p className="data-sim-error" role="alert">{actionError}</p>}
        {result && <section className="data-sim-result" aria-label="Server action result">
          <strong>Server confirmed the action</strong>
          <span>Scenario: {result.scenario_id}</span><span>Status: {result.status}</span>
          <span>Simulation time: {new Date(result.simulation_time).toLocaleString('en-IN', { timeZone: 'Asia/Kolkata', timeZoneName: 'short' })}</span>
          <span>Speed: {result.speed_multiplier}× · {result.data_status}</span>
        </section>}

        <section className="data-sim-section" aria-labelledby="simulation-controls-title">
          <div className="data-sim-section-heading"><div><h2 id="simulation-controls-title">Simulation controls</h2><p>Deterministic demo clock · all outputs are SIMULATED</p></div>
            {simulation && <StatusPill status={simulation.status} label={`${simulation.status} · SIMULATED`} />}
          </div>
          {scale && <p className="data-sim-timescale">{scale.explanation} Base rate: {scale.base_rate_sim_seconds_per_real_second} simulated seconds per real second.</p>}
          <div className="data-sim-controls">
            <button disabled={!mayManage || !simulation || busy !== '' || simulation.status === 'RUNNING'} onClick={() => runAction(() => apiFetch('/api/v1/simulation/start', { method: 'POST' }), 'start')}>Start</button>
            <button disabled={!mayManage || !simulation || busy !== '' || simulation.status !== 'RUNNING'} onClick={() => runAction(() => apiFetch('/api/v1/simulation/pause', { method: 'POST' }), 'pause')}>Pause</button>
            <button disabled={!mayManage || !simulation || busy !== ''} onClick={() => runAction(() => apiFetch('/api/v1/simulation/reset', { method: 'POST' }), 'reset', 'Reset the active simulated scenario to its start time?')}>Reset</button>
            <label>Speed<select aria-label="Simulation speed" disabled={!mayManage || busy !== ''} value={simulation?.speed_multiplier ?? 1} onChange={(event) => changeSpeed(Number(event.target.value))}>{[0.5, 1, 2, 5].map((speed) => <option key={speed} value={speed}>{speed}×</option>)}</select></label>
            {!mayManage && <span className="data-sim-readonly">Read-only access</span>}
          </div>
        </section>

        <section className="data-sim-section" aria-labelledby="scenario-packs-title">
          <div className="data-sim-section-heading"><div><h2 id="scenario-packs-title">Scenario packs</h2><p>Seeded scenario configurations for repeatable demonstrations.</p></div></div>
          {scenarios.length === 0 ? <div className="data-sim-state"><p>No scenario packs available.</p><button type="button" onClick={loadPage}>Reload data and scenarios</button></div> : <div className="data-sim-scenarios">{scenarios.map((scenario) => <article className="data-sim-scenario" key={scenario.id}>
            <div><div className="data-sim-scenario-title"><h3>{scenario.name.replaceAll('_', ' ')}</h3>{scenario.is_active && <span className="data-sim-active">Active</span>}</div><p>{scenario.description || 'No description provided.'}</p><span>Seed: <strong>{scenario.seed}</strong> · SIMULATED</span></div>
            <button disabled={!mayManage || scenario.is_active || busy !== ''} onClick={() => runAction(() => apiFetch(`/api/v1/simulation/scenarios/${scenario.id}/activate`, { method: 'POST' }), `activate:${scenario.id}`)}>{scenario.is_active ? 'Active' : 'Activate'}</button>
          </article>)}</div>}
        </section>

        <section className="data-sim-section" aria-labelledby="datasets-title">
          <div className="data-sim-section-heading"><div><h2 id="datasets-title">Dataset information</h2><p>Metadata comes from the checked-in source manifest. Unknown dates and URLs remain undisclosed.</p></div></div>
          {datasets.length === 0 ? <div className="data-sim-state"><p>No dataset records are listed in the source manifest.</p><button type="button" onClick={loadPage}>Reload source manifest</button></div> : <div className="data-sim-datasets">{datasets.map((dataset) => <article className="data-sim-dataset" key={dataset.id}>
            <div><DataBadge type={dataset.data_source_type} /><h3>{dataset.display_name || dataset.name}</h3><p>{dataset.classification}</p></div>
            <button onClick={() => setSelectedDataset(dataset)}>Dataset details</button>
          </article>)}</div>}
        </section>

        <section className="data-sim-section" aria-labelledby="provenance-title">
          <div className="data-sim-section-heading"><div><h2 id="provenance-title">Provenance by table</h2><p>Current row counts grouped by provenance label.</p></div></div>
          <div className="data-sim-legend">{provenanceTypes.map((type) => <DataBadge key={type} type={type} />)}</div>
          <div className="data-sim-table-wrap"><table className="data-sim-table"><thead><tr><th>Table</th>{provenanceTypes.map((type) => <th key={type}>{type}</th>)}</tr></thead><tbody>{Object.entries(counts).map(([table, tableCounts]) => <tr key={table}><th>{table}</th>{provenanceTypes.map((type) => <td key={type}>{tableCounts[type] ?? 0}</td>)}</tr>)}</tbody></table></div>
        </section>

        <section className="data-sim-section" aria-labelledby="connectors-title">
          <div className="data-sim-section-heading"><div><h2 id="connectors-title">Simulated connectors</h2><p>Deterministic local adapters; no external railway system connection.</p></div></div>
          <div className="data-sim-connectors">{connectorList.map((connector) => <article key={connector.name}><span>{connector.name}</span><strong>{connector.connector_version}</strong><small>SIMULATED adapter</small></article>)}</div>
        </section>

        <p className="data-sim-attribution"><strong>Map attribution:</strong> {sources?.map_attribution || 'Attribution unavailable.'}</p>
      </>}

      {selectedDataset && <div className="data-sim-drawer-backdrop" onMouseDown={(event) => event.target === event.currentTarget && setSelectedDataset(null)}>
        <aside className="data-sim-drawer" role="dialog" aria-modal="true" aria-labelledby="dataset-detail-title">
          <header><div><h2 id="dataset-detail-title">Dataset details</h2><p>{selectedDataset.data_source_type}</p></div><button aria-label="Close dataset details" onClick={() => setSelectedDataset(null)}>×</button></header>
          <dl>{[
            ['Name', selectedDataset.display_name || selectedDataset.name], ['Provider', selectedDataset.provider],
            ['Source URL', selectedDataset.source_url || 'Not recorded'], ['Retrieval date', selectedDataset.retrieval_date || 'Not recorded'],
            ['Licence', selectedDataset.licence || 'Not recorded'], ['Update date', selectedDataset.update_date || 'Not recorded'],
            ['Classification', selectedDataset.classification], ['Limitations', selectedDataset.limitations || 'Not recorded'],
            ['Record counts', selectedDataset.record_counts ? JSON.stringify(selectedDataset.record_counts) : `See provenance table counts. Stations: ${selectedDataset.station_count ?? 'unknown'}`],
          ].map(([label, value]) => <div key={label}><dt>{label}</dt><dd>{value}</dd></div>)}</dl>
          <p className="data-sim-timescale">All generated corridor and operational records are labelled SIMULATED.</p>
        </aside>
      </div>}
    </div>
  )
}
