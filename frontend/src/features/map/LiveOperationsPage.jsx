import { memo, useEffect, useMemo, useRef, useState } from 'react'
import {
  CircleMarker,
  MapContainer,
  Marker,
  Polyline,
  TileLayer,
  Tooltip,
  useMap,
} from 'react-leaflet'
import 'leaflet/dist/leaflet.css'
import L from 'leaflet'

import { apiFetch } from '../../lib/apiClient.js'
import { getStoredUser } from '../../lib/authStore.js'
import {
  bearingFromSegment,
  positionAtDistance,
} from '../../lib/geometry.js'
import useSimulation from './useSimulation.js'

function mapGeoCoordinates(feature) {
  if (!feature?.geometry) return []
  if (feature.geometry.type === 'LineString') return feature.geometry.coordinates.map(([lon, lat]) => [lat, lon])
  return []
}

function routeLineCoordinates(route) {
  if (route?.geometry?.type === 'LineString') {
    return route.geometry.coordinates.map(([lon, lat]) => [lat, lon])
  }
  return []
}

function FitCorridor({ bounds, trigger }) {
  const map = useMap()
  useEffect(() => {
    if (bounds?.length) map.fitBounds(bounds, { padding: [24, 24] })
  }, [map, bounds, trigger])
  return null
}

export const StaticMapLayers = memo(function StaticMapLayers({
  geojson,
  showTracks,
  showStations,
  stationLabels,
  selectedRoute,
}) {
  const features = geojson?.features ?? []
  const trackFeatures = features.filter((feature) => feature.properties?.feature_type === 'track_section')
  const stationFeatures = features.filter((feature) => feature.properties?.feature_type === 'station')
  const selectedCoordinates = selectedRoute ? routeLineCoordinates(selectedRoute) : []

  return (
    <>
      {showTracks && trackFeatures.map((feature, index) => (
        <Polyline
          key={`${feature.properties?.section_code}-${index}`}
          positions={mapGeoCoordinates(feature)}
          pathOptions={{ color: '#91A0B7', weight: 3, opacity: 0.8 }}
        />
      ))}
      {showStations && stationFeatures.map((feature) => {
        const [lon, lat] = feature.geometry.coordinates
        return (
          <CircleMarker
            key={feature.properties.station_code}
            center={[lat, lon]}
            radius={5}
            pathOptions={{ color: '#22D3EE', fillColor: '#0B1220', fillOpacity: 1, weight: 2 }}
          >
            {stationLabels && <Tooltip permanent direction="top">{feature.properties.station_code}</Tooltip>}
          </CircleMarker>
        )
      })}
      {selectedCoordinates.length > 0 && (
        <Polyline positions={selectedCoordinates} pathOptions={{ color: '#22D3EE', weight: 9, opacity: 0.35 }} />
      )}
      {selectedCoordinates.length > 0 && (
        <Polyline positions={selectedCoordinates} pathOptions={{ color: '#22D3EE', weight: 3, opacity: 1 }} />
      )}
    </>
  )
})

function trainIcon(bearing, selected) {
  return L.divIcon({
    className: '',
    html: `<div class="${selected ? 'rail-sync-train rail-sync-train-selected' : 'rail-sync-train'}" style="transform: rotate(${bearing}deg)" aria-label="Simulated train"><span></span></div>`,
    iconSize: [28, 28],
    iconAnchor: [14, 14],
  })
}

const AnimatedTrainMarker = memo(function AnimatedTrainMarker({
  snapshot,
  run,
  route,
  selected,
  onSelect,
}) {
  const coordinates = route?.geometry?.coordinates
  const progressRef = useRef(snapshot.progress_m ?? 0)
  const targetRef = useRef(snapshot.progress_m ?? 0)
  const frameRef = useRef(null)
  const lastFrameRef = useRef(performance.now())
  const [renderPosition, setRenderPosition] = useState({ progress_m: snapshot.progress_m ?? 0 })

  useEffect(() => {
    targetRef.current = snapshot.progress_m ?? 0
  }, [snapshot.progress_m])

  useEffect(() => {
    if (!coordinates?.length) return undefined
    function animate(now) {
      const elapsedSeconds = Math.min((now - lastFrameRef.current) / 1000, 0.1)
      lastFrameRef.current = now
      const target = targetRef.current
      const metresPerSecond = (snapshot.speed_kmph * 1000) / 3600
      if (Math.abs(target - progressRef.current) > 100) {
        progressRef.current = target
      } else if (progressRef.current < target) {
        progressRef.current = Math.min(target, progressRef.current + metresPerSecond * elapsedSeconds)
      } else if (progressRef.current > target) {
        progressRef.current = target
      }
      setRenderPosition({ progress_m: progressRef.current })
      frameRef.current = requestAnimationFrame(animate)
    }
    frameRef.current = requestAnimationFrame(animate)
    return () => cancelAnimationFrame(frameRef.current)
  }, [coordinates, snapshot.speed_kmph])

  if (!coordinates?.length) return null
  const located = positionAtDistance(coordinates, renderPosition.progress_m)
  const segmentStart = coordinates[located.segmentIndex]
  const segmentEnd = coordinates[Math.min(located.segmentIndex + 1, coordinates.length - 1)]
  const bearing = bearingFromSegment(segmentStart, segmentEnd)

  return (
    <Marker
      position={[located.latitude, located.longitude]}
      icon={trainIcon(bearing, selected)}
      eventHandlers={{ click: () => onSelect(run, snapshot) }}
    >
      <Tooltip>{run?.train?.train_number ?? snapshot.train_run_id.slice(0, 8)}</Tooltip>
    </Marker>
  )
})

const TrainLayer = memo(function TrainLayer({ snapshots, runs, routes, selectedId, onSelect }) {
  const runMap = useMemo(() => new Map(runs.map((run) => [String(run.id), run])), [runs])
  const routeMap = useMemo(() => new Map(routes.map((route) => [String(route.id), route])), [routes])

  return (
    <>
      {snapshots.map((snapshot) => {
        const run = runMap.get(String(snapshot.train_run_id))
        if (!run) return null
        const route = routeMap.get(String(run.route_id))
        if (!route?.geometry?.coordinates?.length) return null
        return (
          <AnimatedTrainMarker
            key={snapshot.train_run_id}
            snapshot={snapshot}
            run={run}
            route={route}
            selected={selectedId === String(snapshot.train_run_id)}
            onSelect={onSelect}
          />
        )
      })}
    </>
  )
})

function formatTime(value) {
  if (!value) return '--:--'
  const date = new Date(value)
  return Number.isNaN(date.getTime())
    ? '--:--'
    : date.toLocaleTimeString([], { hour: '2-digit', minute: '2-digit', second: '2-digit' })
}

export function Inspector({ selected, run, route, onClose }) {
  if (!selected) return null
  const train = run?.train
  const routeStops = route?.stops ?? []
  const origin = routeStops[0]?.station_id ?? 'Unknown'
  const destination = routeStops.at(-1)?.station_id ?? 'Unknown'

  return (
    <aside className="train-inspector" aria-label="Selected train inspector">
      <div className="flex items-start justify-between gap-3">
        <div>
          <span className="text-xs text-rs-cyan font-semibold">SELECTED TRAIN</span>
          <h2 className="text-lg font-semibold mt-1">{train?.train_number ?? selected.train_run_id.slice(0, 8)}</h2>
          <p className="text-sm text-rs-muted">{train?.train_name ?? 'Simulated train'}</p>
        </div>
        <button className="text-rs-muted hover:text-rs-text" onClick={onClose} aria-label="Close train inspector">×</button>
      </div>
      <div className="grid grid-cols-2 gap-3 mt-5 text-sm">
        <div><span className="inspector-label">Category</span><strong>{train?.train_type ?? 'DEMO'}</strong></div>
        <div><span className="inspector-label">Speed</span><strong>{selected.speed_kmph?.toFixed(1)} km/h</strong></div>
        <div><span className="inspector-label">Origin</span><strong>{String(origin).slice(0, 8)}</strong></div>
        <div><span className="inspector-label">Destination</span><strong>{String(destination).slice(0, 8)}</strong></div>
        <div><span className="inspector-label">Next station</span><strong>{selected.next_station_id ? String(selected.next_station_id).slice(0, 8) : 'End of route'}</strong></div>
        <div><span className="inspector-label">Delay</span><strong>{selected.simulated_delay_minutes} min</strong></div>
        <div><span className="inspector-label">Progress</span><strong>{(selected.progress_m / 1000).toFixed(1)} km</strong></div>
        <div><span className="inspector-label">Simulation time</span><strong>{formatTime(selected.simulation_time)}</strong></div>
      </div>
      <div className="mt-4 flex items-center gap-2 text-xs">
        <span className="px-2 py-1 rounded border border-rs-amber/30 text-rs-amber">SIMULATED</span>
        <span className="text-rs-muted">Synthetic route provenance</span>
      </div>
    </aside>
  )
}

export default function LiveOperationsPage() {
  const simulation = useSimulation()
  const user = getStoredUser()
  const [mapData, setMapData] = useState(null)
  const [runs, setRuns] = useState([])
  const [routes, setRoutes] = useState([])
  const [selectedId, setSelectedId] = useState(null)
  const [selectedSnapshot, setSelectedSnapshot] = useState(null)
  const [selectedRun, setSelectedRun] = useState(null)
  const [selectedRoute, setSelectedRoute] = useState(null)
  const [showTracks, setShowTracks] = useState(true)
  const [showStations, setShowStations] = useState(true)
  const [stationLabels, setStationLabels] = useState(true)
  const [search, setSearch] = useState('')
  const [tileFailed, setTileFailed] = useState(false)
  const [fitTrigger, setFitTrigger] = useState(0)

  useEffect(() => {
    let cancelled = false
    async function load() {
      try {
        const corridors = await apiFetch('/api/v1/corridors?page=1&page_size=100')
        if (cancelled || !corridors.items?.length) return
        const selectedCorridor = corridors.items[0]
        const [map, trainRuns, trains] = await Promise.all([
          apiFetch(`/api/v1/corridors/${selectedCorridor.id}/map`),
          apiFetch('/api/v1/train-runs?page=1&page_size=100'),
          apiFetch('/api/v1/trains?page=1&page_size=100'),
        ])
        if (cancelled) return
        setMapData(map)
        const trainMap = new Map((trains.items ?? []).map((train) => [String(train.id), train]))
        setRuns((trainRuns.items ?? []).map((run) => ({
          ...run,
          train: trainMap.get(String(run.train_id)) ?? null,
        })))

        const uniqueRouteIds = [...new Set((trainRuns.items ?? []).map((run) => run.route_id))]
        const routeDetails = await Promise.all(
          uniqueRouteIds.map((routeId) => apiFetch(`/api/v1/routes/${routeId}`)),
        )
        if (!cancelled) setRoutes(routeDetails)
      } catch {
        if (!cancelled) setMapData(null)
      }
    }
    load()
    return () => { cancelled = true }
  }, [])

  useEffect(() => {
    const handler = () => window.location.assign('/login')
    window.addEventListener('railsync:unauthorized', handler)
    return () => window.removeEventListener('railsync:unauthorized', handler)
  }, [])

  const bounds = useMemo(() => {
    const points = []
    for (const feature of mapData?.geojson?.features ?? []) {
      if (feature.geometry?.type === 'Point') {
        points.push([feature.geometry.coordinates[1], feature.geometry.coordinates[0]])
      }
      if (feature.geometry?.type === 'LineString') {
        for (const [lon, lat] of feature.geometry.coordinates) points.push([lat, lon])
      }
    }
    return points
  }, [mapData])

  const visibleSnapshots = useMemo(() => {
    if (!search.trim()) return simulation.snapshots
    const needle = search.trim().toLowerCase()
    return simulation.snapshots.filter((snapshot) => {
      const run = runs.find((item) => String(item.id) === String(snapshot.train_run_id))
      const number = run?.train?.train_number ?? snapshot.train_run_id
      return String(number).toLowerCase().includes(needle)
    })
  }, [search, simulation.snapshots, runs])

  async function selectTrain(run, snapshot) {
    setSelectedId(String(snapshot.train_run_id))
    setSelectedSnapshot(snapshot)
    setSelectedRun(run)
    try {
      const route = await apiFetch(`/api/v1/routes/${run.route_id}`)
      setSelectedRoute(route)
    } catch {
      setSelectedRoute(null)
    }
  }

  async function fitCorridor() {
    if (bounds.length) setFitTrigger((value) => value + 1)
  }

  function secondsSinceMidnight(value) {
    if (!value) return 0
    const date = new Date(value)
    return date.getHours() * 3600 + date.getMinutes() * 60 + date.getSeconds()
  }

  async function scrub(event) {
    const seconds = Number(event.target.value)
    const current = simulation.simulationState?.simulation_time
      ? new Date(simulation.simulationState.simulation_time)
      : new Date()
    current.setHours(Math.floor(seconds / 3600), Math.floor((seconds % 3600) / 60), seconds % 60, 0)
    await simulation.seek(current.toISOString())
  }

  const commandDisabled = !simulation.connected
  const canCommand = ['PLANNER', 'ADMIN'].includes(user?.role)

  return (
    <div className="operations-page">
      <div className="flex items-start justify-between gap-4 mb-4">
        <div>
          <h1 className="text-page-heading text-rs-text font-bold">Live Operations</h1>
          <p className="text-rs-muted text-sm mt-1">Synthetic corridor and simulated train movement</p>
        </div>
        <div className="flex items-center gap-2">
          <span className="px-2 py-1 rounded border border-rs-amber/30 text-rs-amber text-xs font-semibold">SIMULATED</span>
          <span className={simulation.stale ? 'text-rs-amber text-xs' : 'text-rs-green text-xs'} role="status">
            {simulation.stale ? 'STALE · reconnecting' : simulation.connected ? 'LIVE · connected' : 'DISCONNECTED'}
          </span>
        </div>
      </div>

      <div className="operations-toolbar">
        <button disabled={commandDisabled || !canCommand} onClick={() => simulation.start()} aria-label="Play simulation">▶</button>
        <button disabled={commandDisabled || !canCommand} onClick={() => simulation.pause()} aria-label="Pause simulation">Ⅱ</button>
        <button disabled={commandDisabled || !canCommand} onClick={() => simulation.reset()} aria-label="Reset simulation">↺</button>
        {[0.5, 1, 2, 5].map((speed) => (
          <button
            key={speed}
            disabled={commandDisabled || !canCommand}
            onClick={() => simulation.setSpeed(speed)}
            className={simulation.simulationState?.speed_multiplier === speed ? 'speed-active' : ''}
          >
            {speed}×
          </button>
        ))}
        <input
          aria-label="Simulation time scrubber"
          type="range"
          min="0"
          max="86399"
          value={secondsSinceMidnight(simulation.simulationState?.simulation_time)}
          onChange={scrub}
          disabled={commandDisabled || !canCommand}
          className="scrubber"
        />
        <span className="text-xs font-mono text-rs-muted">{formatTime(simulation.simulationState?.simulation_time)}</span>
        <input
          aria-label="Search station or train"
          value={search}
          onChange={(event) => setSearch(event.target.value)}
          placeholder="Search train..."
          className="search-input"
        />
      </div>

      <div className="operations-layout">
        <div className="map-shell">
          <div className="map-layers" aria-label="Map layer controls">
            <label><input type="checkbox" checked={showTracks} onChange={(event) => setShowTracks(event.target.checked)} /> Tracks</label>
            <label><input type="checkbox" checked={showStations} onChange={(event) => setShowStations(event.target.checked)} /> Stations</label>
            <label><input type="checkbox" checked={stationLabels} onChange={(event) => setStationLabels(event.target.checked)} /> Labels</label>
            <button onClick={fitCorridor}>Fit corridor</button>
          </div>
          <MapContainer
            center={[23.1, 77.9]}
            zoom={9}
            className={tileFailed ? 'operations-map neutral-map' : 'operations-map'}
            attributionControl
          >
            {!tileFailed && (
              <TileLayer
                url="https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png"
                attribution='&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a> contributors'
                eventHandlers={{ tileerror: () => setTileFailed(true) }}
              />
            )}
            <FitCorridor bounds={bounds} trigger={fitTrigger} />
            <StaticMapLayers
              geojson={mapData?.geojson}
              showTracks={showTracks}
              showStations={showStations}
              stationLabels={stationLabels}
              selectedRoute={selectedRoute}
            />
            <TrainLayer
              snapshots={visibleSnapshots}
              runs={runs}
              routes={routes}
              selectedId={selectedId}
              onSelect={selectTrain}
            />
          </MapContainer>
          <div className="map-legend" aria-label="Map legend">
            <span><i className="legend-track" /> Track</span>
            <span><i className="legend-station" /> Station</span>
            <span><i className="legend-train" /> Train</span>
            <span><i className="legend-selected" /> Selected route</span>
          </div>
        </div>
        <Inspector selected={selectedSnapshot} run={selectedRun} route={selectedRoute} onClose={() => { setSelectedId(null); setSelectedSnapshot(null); setSelectedRoute(null) }} />
      </div>
    </div>
  )
}
