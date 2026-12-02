import { memo, useCallback, useEffect, useMemo, useRef, useState } from 'react'
import { Link, useOutletContext } from 'react-router-dom'
import {
  CircleMarker,
  MapContainer,
  Marker,
  Polyline,
  Popup,
  TileLayer,
  Tooltip,
  useMap,
} from 'react-leaflet'
import 'leaflet/dist/leaflet.css'
import CorridorSimulationOverlay from './CorridorSimulationOverlay.jsx'

import SimulationClockNotice from '../../components/SimulationClockNotice.jsx'
import { apiFetch } from '../../lib/apiClient.js'
import { getStoredUser } from '../../lib/authStore.js'
import {
  bearingFromSegment,
  positionAtDistance,
} from '../../lib/geometry.js'
import { schedulingService } from '../../services/schedulingService.js'
import {
  STATUS_STYLES,
  formatIndiaDateTime,
  formatTime,
  mapGeoCoordinates,
  positionStyle,
  routeLineCoordinates,
  trainIcon,
  worksiteIcon,
} from './mapUtils.js'
import './map.css'

function FitCorridor({ bounds, trigger }) {
  const map = useMap()
  useEffect(() => {
    if (bounds?.length) map.fitBounds(bounds, { padding: [24, 24] })
  }, [map, bounds, trigger])
  return null
}

export const StaticMapLayers = memo(function StaticMapLayers({
  geojson,
  liveStatus,
  showTracks,
  showStations,
  stationLabels,
  showWorksites,
  showPlannedBlocks,
  selectedWorksiteId,
  onSelectWorksite,
  selectedRoute,
}) {
  const features = geojson?.features ?? []
  const trackFeatures = features.filter((feature) => feature.properties?.feature_type === 'track_section')
  const stationFeatures = features.filter((feature) => feature.properties?.feature_type === 'station')
  const selectedCoordinates = selectedRoute ? routeLineCoordinates(selectedRoute) : []

  const statusBySectionCode = useMemo(() => {
    const map = new Map()
    if (liveStatus?.sections) {
      for (const s of liveStatus.sections) {
        map.set(s.section_code, s)
      }
    }
    return map
  }, [liveStatus])

  const sectionCodeToGeo = useMemo(() => {
    const map = new Map()
    for (const f of trackFeatures) {
      if (f.properties?.section_code) {
        map.set(f.properties.section_code, f)
      }
    }
    return map
  }, [trackFeatures])

  return (
    <>
      {/* 1. Track Section Status Overlays (derived from data, colour AND pattern per §4) */}
      {showTracks && trackFeatures.map((feature, index) => {
        const secCode = feature.properties?.section_code
        const sectionInfo = statusBySectionCode.get(secCode)
        const statusKey = sectionInfo?.status ?? 'NORMAL'
        const style = STATUS_STYLES[statusKey] || STATUS_STYLES.NORMAL

        return (
          <Polyline
            key={`${secCode || 'sec'}-${index}`}
            positions={mapGeoCoordinates(feature)}
            pathOptions={{
              color: style.color,
              weight: style.weight,
              dashArray: style.dashArray,
              opacity: 0.9,
            }}
          >
            <Tooltip sticky>
              <div>
                <strong>{secCode}</strong> · {style.label}
                {sectionInfo?.train_ids?.length > 0 && (
                  <div>Train: {sectionInfo.train_ids.join(', ')}</div>
                )}
              </div>
            </Tooltip>
          </Polyline>
        )
      })}

      {/* 2. Stations Layer per §4: White circle (--map-station-fill), 2px dark stroke (--map-station-stroke) */}
      {showStations && stationFeatures.map((feature) => {
        const [lon, lat] = feature.geometry.coordinates
        const code = feature.properties.station_code
        // Filter out legacy synthetic STA codes (STA-00 through STA-08)
        if (typeof code === 'string' && /^STA-?0[0-8]$/i.test(code.trim())) {
          return null
        }
        return (
          <CircleMarker
            key={code}
            center={[lat, lon]}
            radius={5}
            pathOptions={{ color: '#0F172A', fillColor: '#FFFFFF', fillOpacity: 1, weight: 2 }}
          >
            {stationLabels && <Tooltip permanent direction="top">{feature.properties.station_name || code}</Tooltip>}
          </CircleMarker>
        )
      })}

      {/* 3. Planned Block Overlays */}
      {showPlannedBlocks && liveStatus?.sections?.map((sec) => {
        if (!sec.planned_block_ids?.length && !sec.active_block_ids?.length) return null
        const feat = sectionCodeToGeo.get(sec.section_code)
        if (!feat) return null
        const isActive = sec.active_block_ids?.length > 0
        return (
          <Polyline
            key={`block-overlay-${sec.section_id}`}
            positions={mapGeoCoordinates(feat)}
            pathOptions={{
              color: isActive ? '#EA580C' : '#D97706',
              weight: 8,
              opacity: 0.35,
            }}
          />
        )
      })}

      {/* 4. Selected Worksite Track Highlight */}
      {selectedWorksiteId && (() => {
        const worksite = liveStatus?.maintenance_worksites?.find((w) => w.task_id === selectedWorksiteId)
        if (!worksite) return null
        const feat = sectionCodeToGeo.get(worksite.section_code)
        if (!feat) return null
        return (
          <Polyline
            positions={mapGeoCoordinates(feat)}
            pathOptions={{
              color: '#1E4FD8',
              weight: 9,
              opacity: 0.45,
            }}
          />
        )
      })()}

      {/* 5. Maintenance Worksite Markers per §4: Orange wrench pin with task code */}
      {showWorksites && liveStatus?.maintenance_worksites?.map((site) => {
        const isSelected = selectedWorksiteId === site.task_id
        return (
          <Marker
            key={`worksite-${site.task_id}`}
            position={site.coordinates}
            icon={worksiteIcon(site.is_active, isSelected)}
            eventHandlers={{
              click: () => onSelectWorksite && onSelectWorksite(site),
            }}
          >
            <Popup>
              <div className="worksite-popup">
                <h3>{site.task_code}</h3>
                <dl>
                  <dt>Title</dt>
                  <dd>{site.task_title}</dd>
                  <dt>Section</dt>
                  <dd>{site.section_code}</dd>
                  <dt>Department</dt>
                  <dd>{site.department_code}</dd>
                  <dt>Priority</dt>
                  <dd>{site.priority_band} ({site.priority_score})</dd>
                  <dt>Window</dt>
                  <dd>
                    {new Date(site.window_starts_at).toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' })}
                    {' – '}
                    {new Date(site.window_ends_at).toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' })}
                  </dd>
                  <dt>Status</dt>
                  <dd>{site.is_active ? 'ACTIVE' : 'PLANNED'}</dd>
                </dl>
              </div>
            </Popup>
          </Marker>
        )
      })}

      {/* 6. Selected Train Route Highlight */}
      {selectedCoordinates.length > 0 && (
        <Polyline positions={selectedCoordinates} pathOptions={{ color: '#1E4FD8', weight: 8, opacity: 0.3 }} />
      )}
      {selectedCoordinates.length > 0 && (
        <Polyline positions={selectedCoordinates} pathOptions={{ color: '#1E4FD8', weight: 3, opacity: 0.9 }} />
      )}
    </>
  )
})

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
  const [hovered, setHovered] = useState(false)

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
  const showCallout = selected || hovered

  return (
    <Marker
      position={[located.latitude, located.longitude]}
      icon={trainIcon(bearing, selected)}
      eventHandlers={{
        click: () => onSelect(run, snapshot),
        mouseover: () => setHovered(true),
        mouseout: () => setHovered(false),
      }}
    >
      {showCallout && (
        <Tooltip permanent={selected} direction="top" offset={[0, -12]}>
          <span className="font-semibold">{run?.train?.train_number ?? snapshot.train_run_id.slice(0, 8)}</span>
          <span className="ml-1 text-xs text-slate-500">({Math.round(snapshot.speed_kmph ?? 0)} km/h)</span>
        </Tooltip>
      )}
    </Marker>
  )
})

export const TrainLayer = memo(function TrainLayer({ snapshots, runs, routes, selectedId, onSelect, showTrains = true }) {
  const runMap = useMemo(() => new Map(runs.map((run) => [String(run.id), run])), [runs])
  const routeMap = useMemo(() => new Map(routes.map((route) => [String(route.id), route])), [routes])

  if (!showTrains) return null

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

export function LiveOperationsTimeline({
  timeline,
  sections = [],
  currentTime,
}) {
  if (!timeline?.sections?.length) return null

  const rangeStart = new Date(timeline.planning_start_at).getTime()
  const rangeEnd = new Date(timeline.planning_end_at).getTime()
  const totalDuration = Math.max(1, rangeEnd - rangeStart)
  const dayCount = Math.max(1, Math.ceil(totalDuration / (24 * 60 * 60 * 1000)))
  const timelineWidth = dayCount === 1 ? 960 : dayCount * 230
  const sectionById = new Map(sections.map((s) => [s.id, s]))

  const currentMillis = currentTime ? new Date(currentTime).getTime() : rangeStart
  const cursorLeftPercent = Math.max(0, Math.min(100, ((currentMillis - rangeStart) / totalDuration) * 100))

  const hourTicks = Array.from({ length: 7 }, (_, index) => ({
    label: `${String(index * 4).padStart(2, '0')}:00`,
    position: (index / 6) * 100,
  }))

  return (
    <div className="live-ops-timeline-panel" aria-label="Live Operations timeline">
      <div className="live-ops-timeline-header">
        <div>
          <span className="text-xs font-semibold text-rs-primary">SYNCHRONIZED TIMELINE</span>
          <h2 className="text-sm font-semibold text-rs-text">Corridor Traffic & Maintenance Lanes</h2>
        </div>
        <div className="flex items-center gap-2">
          <span className="text-xs text-rs-muted">Simulation Clock:</span>
          <span className="text-xs font-mono font-semibold text-rs-amber">{formatIndiaDateTime(currentTime)} IST</span>
        </div>
      </div>

      <div className="sched-timeline-scroll" tabIndex={0} aria-label="Timeline scrollable container">
        <div className="sched-timeline-canvas" style={{ width: `${timelineWidth + 172}px`, position: 'relative' }}>
          {/* Synchronized Now Cursor per §4: --map-now (#0F172A), labeled "Now" (never red) */}
          <div
            className="live-now-cursor"
            style={{ left: `calc(172px + ((${timelineWidth}px) * ${cursorLeftPercent / 100}))` }}
            data-testid="live-now-cursor"
          >
            <span className="live-now-badge">Now</span>
          </div>

          <div className="sched-axis-row">
            <div className="sched-section-label sched-axis-label">SECTION</div>
            <div className="sched-axis-track" style={{ width: `${timelineWidth}px` }}>
              {hourTicks.map((tick) => (
                <span key={tick.label} className="sched-axis-tick" style={{ left: `${tick.position}%` }}>
                  {tick.label}
                </span>
              ))}
            </div>
          </div>

          {timeline.sections.map((timelineSection) => {
            const sectionId = timelineSection.id
            const secInfo = sectionById.get(sectionId)
            const occupancies = (timeline.occupancies || []).filter((o) => o.section_id === sectionId)
            const windows = (timeline.candidate_windows || []).filter((w) => w.section_id === sectionId)

            return (
              <div className="sched-lane-row" key={sectionId}>
                <div className="sched-section-label">
                  <strong>{timelineSection.code || secInfo?.section_code || sectionId.slice(0, 8)}</strong>
                  <span>{secInfo?.status || 'OPERATIONAL'}</span>
                </div>
                <div
                  className="sched-lane-track"
                  style={{
                    width: `${timelineWidth}px`,
                    minHeight: '48px',
                    position: 'relative',
                  }}
                >
                  {/* Candidate Windows */}
                  {windows.map((w) => (
                    <div
                      key={w.window_id}
                      className="sched-window-interval"
                      style={positionStyle(w.starts_at, w.ends_at, rangeStart, rangeEnd)}
                      title={`Candidate window: ${formatIndiaDateTime(w.starts_at)}–${formatIndiaDateTime(w.ends_at)}`}
                      aria-label="Candidate window"
                    />
                  ))}
                  {/* Train occupancies */}
                  {occupancies.map((occ, idx) => (
                    <div
                      key={`occ-${occ.train_run_id}-${idx}`}
                      className="sched-occupancy-interval"
                      style={positionStyle(occ.buffered_starts_at, occ.buffered_ends_at, rangeStart, rangeEnd)}
                      title={`Train ${occ.train_number || occ.train_run_id}: ${formatIndiaDateTime(occ.raw_starts_at)}–${formatIndiaDateTime(occ.raw_ends_at)}`}
                      aria-label={`Train occupancy ${occ.train_number || occ.train_run_id}`}
                    />
                  ))}
                </div>
              </div>
            )
          })}
        </div>
      </div>
    </div>
  )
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
          <span className="text-xs text-rs-primary font-semibold">SELECTED TRAIN</span>
          <h2 className="text-lg font-semibold mt-1 text-rs-text">{train?.train_number ?? selected.train_run_id.slice(0, 8)}</h2>
          <p className="text-sm text-rs-muted">{train?.train_name ?? 'Simulated train'}</p>
        </div>
        <button className="text-rs-muted hover:text-rs-text p-1 text-lg font-bold" onClick={onClose} aria-label="Close train inspector">×</button>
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
        <span className="px-2 py-1 rounded border border-rs-amber/30 text-rs-amber font-semibold">SIMULATED</span>
        <span className="text-rs-muted">Synthetic route provenance</span>
      </div>
    </aside>
  )
}

export default function LiveOperationsPage() {
  const simulation = useOutletContext()
  const user = getStoredUser()
  const [corridor, setCorridor] = useState(null)
  const [mapData, setMapData] = useState(null)
  const [liveStatus, setLiveStatus] = useState(null)
  const [timelineData, setTimelineData] = useState(null)
  const [latestProposalTimeline, setLatestProposalTimeline] = useState(null)
  const [serviceDate, setServiceDate] = useState(null)
  const [serviceDateError, setServiceDateError] = useState('')
  const [proposalError, setProposalError] = useState('')
  const [runs, setRuns] = useState([])
  const [routes, setRoutes] = useState([])

  const [selectedId, setSelectedId] = useState(null)
  const [selectedSnapshot, setSelectedSnapshot] = useState(null)
  const [selectedRun, setSelectedRun] = useState(null)
  const [selectedRoute, setSelectedRoute] = useState(null)
  const [selectedWorksiteId, setSelectedWorksiteId] = useState(null)

  // Layer toggles
  const [showTracks, setShowTracks] = useState(false)
  const [showStations, setShowStations] = useState(false)
  const [stationLabels, setStationLabels] = useState(false)
  const [showWorksites, setShowWorksites] = useState(true)
  const [showPlannedBlocks, setShowPlannedBlocks] = useState(true)
  const [showTrains, setShowTrains] = useState(true)
  const [layerFilter, setLayerFilter] = useState('ALL')
  const [focusTarget, setFocusTarget] = useState(null)

  const [search, setSearch] = useState('')
  const [tileFailed, setTileFailed] = useState(false)
  const [fitTrigger, setFitTrigger] = useState(0)
  const [mapStatus, setMapStatus] = useState('loading')
  const [mapError, setMapError] = useState('')

  const loadMap = useCallback(async (signal) => {
    setMapStatus('loading')
    setMapError('')
    try {
      const corridors = await apiFetch('/api/v1/corridors?page=1&page_size=100')
      if (signal?.aborted) return
      if (!corridors.items?.length) {
        setMapData(null)
        setMapStatus('empty')
        return
      }
      const selectedCorridor = corridors.items[0]
      setCorridor(selectedCorridor)

      const [map, trainRuns, trains] = await Promise.all([
        apiFetch(`/api/v1/corridors/${selectedCorridor.id}/map`),
        apiFetch('/api/v1/train-runs?page=1&page_size=100'),
        apiFetch('/api/v1/trains?page=1&page_size=100'),
      ])
      if (signal?.aborted) return
      setMapData(map)
      const trainMap = new Map((trains.items ?? []).map((train) => [String(train.id), train]))
      setRuns((trainRuns.items ?? []).map((run) => ({ ...run, train: trainMap.get(String(run.train_id)) ?? null })))
      const uniqueRouteIds = [...new Set((trainRuns.items ?? []).map((run) => run.route_id))]
      const routeDetails = await Promise.all(uniqueRouteIds.map((routeId) => apiFetch(`/api/v1/routes/${routeId}`)))
      if (signal?.aborted) return
      setRoutes(routeDetails)
      setMapStatus(map.geojson?.features?.length ? 'ready' : 'empty')
    } catch (cause) {
      if (signal?.aborted) return
      setMapData(null)
      setMapError(cause.message || 'Could not load simulated corridor data')
      setMapStatus('error')
    }
  }, [])

  useEffect(() => {
    const controller = new AbortController()
    loadMap(controller.signal)
    return () => controller.abort()
  }, [loadMap])

  useEffect(() => {
    if (!corridor?.id) return undefined
    let active = true
    setServiceDateError('')
    setProposalError('')
    apiFetch('/api/v1/dashboard/summary')
      .then((summary) => {
        if (!active) return
        setServiceDate(summary.date ?? null)
        if (!summary.date) {
          setServiceDateError('The API did not return the active scenario service date.')
        }
      })
      .catch((error) => {
        if (!active) return
        setServiceDate(null)
        setServiceDateError(error.message || 'The scenario service date could not be loaded.')
      })
    schedulingService.getRuns(corridor.id)
      .then(async (response) => {
        const latestValidRun = (response.items ?? []).find((run) => (
          ['OPTIMAL', 'FEASIBLE'].includes(run.status)
          && run.validation_status === 'VALID'
        ))
        if (!latestValidRun) {
          if (active) setLatestProposalTimeline(null)
          return
        }
        const timeline = await schedulingService.getTimeline(latestValidRun.schedule_run_id)
        if (active) setLatestProposalTimeline(timeline)
      })
      .catch((error) => {
        if (!active) return
        setLatestProposalTimeline(null)
        setProposalError(error.message || 'The latest proposal timeline could not be loaded.')
      })
    return () => {
      active = false
    }
  }, [corridor?.id])

  // Polling / fetching corridor live status when simulation minute changes
  const simTimeIso = simulation?.simulationState?.simulation_time
  const currentSimMinute = simTimeIso ? simTimeIso.slice(0, 16) : null
  const lastFetchedMinuteRef = useRef(null)

  useEffect(() => {
    if (!corridor?.id || !simTimeIso) return
    if (lastFetchedMinuteRef.current === currentSimMinute) return
    lastFetchedMinuteRef.current = currentSimMinute

    let isMounted = true
    schedulingService.getCorridorLiveStatus(corridor.id, simTimeIso)
      .then((data) => {
        if (!isMounted) return
        setLiveStatus(data)
        // If there's a schedule run, fetch its timeline once
        if (data.source_schedule_run_id) {
          schedulingService.getTimeline(data.source_schedule_run_id)
            .then((tl) => {
              if (isMounted) setTimelineData(tl)
            })
            .catch(() => {})
        }
      })
      .catch(() => {})

    return () => {
      isMounted = false
    }
  }, [corridor?.id, currentSimMinute, simTimeIso])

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
    if (!search.trim()) return simulation?.snapshots ?? []
    const needle = search.trim().toLowerCase()
    return (simulation?.snapshots ?? []).filter((snapshot) => {
      const run = runs.find((item) => String(item.id) === String(snapshot.train_run_id))
      const number = run?.train?.train_number ?? snapshot.train_run_id
      return String(number).toLowerCase().includes(needle)
    })
  }, [search, simulation?.snapshots, runs])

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

  function handleSelectWorksite(site) {
    setSelectedWorksiteId((prev) => (prev === site.task_id ? null : site.task_id))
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
    const current = simulation?.simulationState?.simulation_time
      ? new Date(simulation.simulationState.simulation_time)
      : new Date()
    current.setHours(Math.floor(seconds / 3600), Math.floor((seconds % 3600) / 60), seconds % 60, 0)
    await simulation?.seek(current.toISOString())
  }

  const commandDisabled = !simulation?.connected
  const canCommand = ['PLANNER', 'ADMIN'].includes(user?.role)
  const hasMaintenanceOverlap = liveStatus?.sections?.some(
    (section) => section.active_block_ids?.length > 0,
  )
  const showProposalNotice = Boolean(
    liveStatus && latestProposalTimeline && !hasMaintenanceOverlap,
  )

  return (
    <div className="operations-page">
      <div className="flex items-start justify-between gap-4 mb-4">
        <div>
          {/* Page title says "Live Map", never "Live Operations" (binding §6 & task description) */}
          <h1 className="text-page-heading text-rs-text font-bold">Live Map</h1>
          <p className="text-rs-muted text-sm mt-1">
            Synthetic corridor and simulated train movement ·{' '}
            <span className="text-rs-primary font-medium">DERIVED from simulation and the latest proposal</span>
          </p>
        </div>
        <div className="flex items-center gap-2">
          <span className="px-2 py-1 rounded border border-rs-amber/30 text-rs-amber text-xs font-semibold">SIMULATED</span>
          <span className={simulation?.stale ? 'text-rs-amber text-xs' : simulation?.connected ? 'text-rs-green text-xs' : 'text-rs-muted text-xs'} role="status">
            {simulation?.stale ? 'STALE · reconnecting' : simulation?.connected ? 'CONNECTED' : 'DISCONNECTED'}
          </span>
        </div>
      </div>

      <SimulationClockNotice
        simulationTime={simulation?.simulationState?.simulation_time}
        serviceDate={serviceDate}
        canReset={canCommand}
        onReset={simulation?.reset}
      />

      {serviceDateError && (
        <p className="operations-map-state operations-map-error" role="alert">
          Demo day could not be confirmed: {serviceDateError}
        </p>
      )}
      {proposalError && (
        <p className="operations-map-state operations-map-error" role="alert">
          Latest proposal range could not be loaded: {proposalError}
        </p>
      )}

      {showProposalNotice && (
        <section className="simulation-clock-notice" role="status">
          <p>
            No maintenance block overlaps the simulated time. The latest proposal covers{' '}
            {formatIndiaDateTime(latestProposalTimeline.planning_start_at)} —{' '}
            {formatIndiaDateTime(latestProposalTimeline.planning_end_at)} IST.
          </p>
          {canCommand && (
            <button
              type="button"
              onClick={() => simulation?.seek(latestProposalTimeline.planning_start_at)}
              disabled={commandDisabled}
            >
              Jump to proposal start
            </button>
          )}
        </section>
      )}

      {mapStatus === 'loading' && <div className="operations-map-state" role="status"><span className="operations-state-skeleton" /><span>Loading simulated corridor and train data…</span></div>}
      {mapStatus === 'error' && <div className="operations-map-state operations-map-error" role="alert"><span>{mapError}</span><button type="button" onClick={() => loadMap()}>Retry corridor data</button></div>}
      {mapStatus === 'empty' && <div className="operations-map-state" role="status"><span>No corridor map data is available.</span><Link to="/data-simulation">Review data sources</Link></div>}

      <div className="operations-toolbar">
        <button disabled={commandDisabled || !canCommand} onClick={() => simulation?.start()} aria-label="Play simulation">▶</button>
        <button disabled={commandDisabled || !canCommand} onClick={() => simulation?.pause()} aria-label="Pause simulation">Ⅱ</button>
        <button disabled={commandDisabled || !canCommand} onClick={() => simulation?.reset()} aria-label="Reset simulation">↺</button>
        {[0.5, 1, 2, 5].map((speed) => (
          <button
            key={speed}
            disabled={commandDisabled || !canCommand}
            onClick={() => simulation?.setSpeed(speed)}
            className={simulation?.simulationState?.speed_multiplier === speed ? 'speed-active' : ''}
          >
            {speed}×
          </button>
        ))}
        <input
          aria-label="Simulation time scrubber"
          type="range"
          min="0"
          max="86399"
          value={secondsSinceMidnight(simulation?.simulationState?.simulation_time)}
          onChange={scrub}
          disabled={commandDisabled || !canCommand}
          className="scrubber"
        />
        <span className="text-xs font-mono text-rs-muted">{formatTime(simulation?.simulationState?.simulation_time)}</span>
        <input
          aria-label="Search station or train"
          value={search}
          onChange={(event) => setSearch(event.target.value)}
          placeholder="Search train..."
          className="search-input"
        />
      </div>

      <div className={`operations-layout ${selectedSnapshot ? 'has-inspector' : ''}`}>
        <div className="map-shell">
          <div className="map-layers flex flex-wrap items-center gap-2" aria-label="Map layer controls">
            {[
              { id: 'ALL', label: 'All Layers' },
              { id: 'TRAINS', label: 'Moving Trains (8)' },
              { id: 'MAINTENANCE', label: 'Maintenance Required (4)' },
              { id: 'STATIONS', label: 'Stations' },
            ].map((pill) => (
              <button
                key={pill.id}
                type="button"
                onClick={() => setLayerFilter(pill.id)}
                className={`px-3 py-1 rounded-full text-xs font-semibold border transition-colors ${
                  layerFilter === pill.id
                    ? '!bg-[#38BDF8] !text-[#0F172A] !border-[#38BDF8]'
                    : '!bg-[#1E293B] !text-[#E2E8F0] !border-[#334155] hover:!bg-[#334155] hover:!text-white'
                }`}
              >
                {pill.label}
              </button>
            ))}
            <button type="button" onClick={fitCorridor} className="ml-auto">Fit corridor</button>
          </div>
          <MapContainer
            center={[23.1, 77.9]}
            zoom={9}
            className="operations-map neutral-map"
            attributionControl
          >
            {!tileFailed && (
              <>
                <TileLayer
                  url="https://{s}.basemaps.cartocdn.com/dark_nolabels/{z}/{x}/{y}{r}.png"
                  opacity={0.35}
                  attribution='&copy; <a href="https://carto.com/">CARTO</a>'
                  eventHandlers={{ tileerror: () => setTileFailed(true) }}
                />
                <TileLayer
                  url="https://{s}.tiles.openrailwaymap.org/standard/{z}/{x}/{y}.png"
                  opacity={0.95}
                  attribution='&copy; <a href="https://www.openrailwaymap.org/">OpenRailwayMap</a>'
                />
              </>
            )}
            <FitCorridor bounds={bounds} trigger={fitTrigger} />
            <StaticMapLayers
              geojson={mapData?.geojson}
              liveStatus={liveStatus}
              showTracks={showTracks}
              showStations={showStations}
              stationLabels={stationLabels}
              showWorksites={showWorksites}
              showPlannedBlocks={showPlannedBlocks}
              selectedWorksiteId={selectedWorksiteId}
              onSelectWorksite={handleSelectWorksite}
              selectedRoute={selectedRoute}
            />
            <CorridorSimulationOverlay
              isRunning={(simulation?.simulationState?.status ?? 'RUNNING') === 'RUNNING'}
              speedMultiplier={simulation?.simulationState?.speed_multiplier ?? 1}
              showTracks={layerFilter === 'ALL' || layerFilter === 'STATIONS' || layerFilter === 'MAINTENANCE'}
              showStations={layerFilter === 'ALL' || layerFilter === 'STATIONS'}
              showTrains={layerFilter === 'ALL' || layerFilter === 'TRAINS'}
              showMaintenance={layerFilter === 'ALL' || layerFilter === 'MAINTENANCE'}
              focusTarget={focusTarget}
              onScheduleBlock={(site) => navigate(`/scheduling?section=${encodeURIComponent(site.id)}`)}
            />
            <TrainLayer
              snapshots={visibleSnapshots}
              runs={runs}
              routes={routes}
              selectedId={selectedId}
              onSelect={selectTrain}
              showTrains={showTrains}
            />
          </MapContainer>
          <div className="map-legend" aria-label="Map legend">
            <span><i className="legend-line legend-line-normal" /> Normal</span>
            <span><i className="legend-line legend-line-occupied" /> Occupied</span>
            <span><i className="legend-line legend-line-planned" /> Planned maintenance</span>
            <span><i className="legend-line legend-line-active" /> Active maintenance</span>
            <span><i className="legend-line legend-line-restricted" /> Restricted</span>
            <span><i className="legend-pin-station" /> Station</span>
            <span><i className="legend-pin-train" /> Train</span>
            <span><i className="legend-pin-worksite">🔧</i> Worksite</span>
            <span><i className="legend-pin-block" /> Planned block</span>
          </div>
        </div>
        <Inspector
          selected={selectedSnapshot}
          run={selectedRun}
          route={selectedRoute}
          onClose={() => {
            setSelectedId(null)
            setSelectedSnapshot(null)
            setSelectedRoute(null)
          }}
        />
      </div>

      {/* Bottom Timeline with train and work-block lanes */}
      {timelineData && (
        <LiveOperationsTimeline
          timeline={timelineData}
          sections={mapData?.sections || []}
          currentTime={simulation?.simulationState?.simulation_time}
        />
      )}
    </div>
  )
}
