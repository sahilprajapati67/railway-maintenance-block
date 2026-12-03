import { useEffect, useMemo, useRef, useState } from 'react'
import { CircleMarker, Marker, Polyline, Popup, Tooltip, useMap } from 'react-leaflet'
import L from 'leaflet'
import * as turf from '@turf/turf'

export const CORRIDOR_STATIONS = [
  { id: 'BPL', name: 'Bhopal', coords: [23.267, 77.413] },
  { id: 'RKMP', name: 'Rani Kamalapati', coords: [23.221, 77.438] },
  { id: 'MDDP', name: 'Mandideep', coords: [23.095, 77.515] },
  { id: 'ODG', name: 'Obaidullaganj', coords: [22.987, 77.571] },
  { id: 'BKA', name: 'Barkhera', coords: [22.875, 77.625] },
  { id: 'BNI', name: 'Budni', coords: [22.772, 77.674] },
  { id: 'NDPM', name: 'Narmadapuram', coords: [22.744, 77.727] },
  { id: 'ET', name: 'Itarsi', coords: [22.615, 77.764] },
  { id: 'SGP', name: 'Sohagpur', coords: [22.705, 78.198] },
  { id: 'PPI', name: 'Pipariya', coords: [22.764, 78.353] },
  { id: 'BKH', name: 'Bankhedi', coords: [22.776, 78.532] },
  { id: 'GAR', name: 'Gadarwara', coords: [22.921, 78.784] },
]

// Dense railway track geometry following actual Bhopal -> Itarsi -> Pipariya -> Gadarwara rail curves
export const CORRIDOR_TRACK_GEOMETRY = [
  [23.267, 77.413],
  [23.249, 77.425],
  [23.234, 77.434],
  [23.221, 77.438], // Rani Kamalapati
  [23.194, 77.451],
  [23.168, 77.469],
  [23.139, 77.491],
  [23.116, 77.504],
  [23.095, 77.515], // Mandideep
  [23.068, 77.529],
  [23.041, 77.542],
  [23.013, 77.558],
  [22.987, 77.571], // Obaidullaganj
  [22.958, 77.588],
  [22.931, 77.603],
  [22.904, 77.611],
  [22.875, 77.625], // Barkhera (Vindhya ghat curves)
  [22.851, 77.641],
  [22.826, 77.649],
  [22.799, 77.663],
  [22.772, 77.674], // Budni
  [22.759, 77.697], // Narmada bridge curve
  [22.744, 77.727], // Narmadapuram
  [22.711, 77.742],
  [22.678, 77.751],
  [22.646, 77.759],
  [22.615, 77.764], // Itarsi Jn
  [22.628, 77.812],
  [22.641, 77.871],
  [22.656, 77.936],
  [22.671, 78.005],
  [22.685, 78.074],
  [22.696, 78.138],
  [22.705, 78.198], // Sohagpur
  [22.721, 78.241],
  [22.739, 78.282],
  [22.753, 78.319],
  [22.764, 78.353], // Pipariya
  [22.769, 78.404],
  [22.772, 78.451],
  [22.774, 78.494],
  [22.776, 78.532], // Bankhedi
  [22.799, 78.584],
  [22.828, 78.637],
  [22.861, 78.691],
  [22.893, 78.739],
  [22.921, 78.784], // Gadarwara
]

export function snapPointToCorridorTrack(lat, lng) {
  const line = turf.lineString(CORRIDOR_TRACK_GEOMETRY.map(([lt, ln]) => [ln, lt]))
  const pt = turf.point([lng, lat])
  const snapped = turf.nearestPointOnLine(line, pt, { units: 'meters' })
  const [snappedLng, snappedLat] = snapped.geometry.coordinates
  const distanceMeters = snapped.properties?.dist ?? 0
  return {
    lat: snappedLat,
    lng: snappedLng,
    distanceMeters,
    locationKm: snapped.properties?.location ?? 0,
  }
}

export const MAINTENANCE_SECTIONS = [
  {
    id: 'maint-odg-bni',
    title: 'Track Geometry Defect — Obaidullaganj–Budni Section',
    severity: 'CRITICAL',
    kmRange: 'KM 798.4 – 804.2',
    action: 'Tamping & ballast profiling block required (4h window)',
    coords: [
      [22.987, 77.571],
      [22.875, 77.625],
      [22.772, 77.674],
    ],
    center: [22.875, 77.625],
  },
  {
    id: 'maint-ppi',
    title: 'OHE Inspection Required — Pipariya Yard',
    severity: 'HIGH',
    kmRange: 'KM 692.0 – 694.5',
    action: 'Overhead catenary tension check & insulator replacement',
    coords: [
      [22.752, 78.320],
      [22.764, 78.353],
      [22.768, 78.388],
    ],
    center: [22.764, 78.353],
  },
  {
    id: 'maint-mddp',
    title: 'Turnout Wear — Mandideep Loop',
    severity: 'HIGH',
    kmRange: 'KM 814.1 – 815.6',
    action: 'Switch blade grinding & point machine calibration',
    coords: [
      [23.112, 77.505],
      [23.095, 77.515],
      [23.076, 77.526],
    ],
    center: [23.095, 77.515],
  },
  {
    id: 'maint-et-sgp',
    title: 'Rail Joint Stress — Itarsi–Sohagpur',
    severity: 'MEDIUM',
    kmRange: 'KM 735.0 – 741.8',
    action: 'Ultrasonic flaw detection & fishplate torque check',
    coords: [
      [22.615, 77.764],
      [22.660, 77.981],
      [22.705, 78.198],
    ],
    center: [22.660, 77.981],
  },
]

const INITIAL_TRAINS = [
  {
    id: '12155',
    name: '12155 Bhopal Exp',
    category: 'PASSENGER',
    status: 'ON_TIME',
    speedKmh: 84,
    direction: 1,
    progress: 0.12,
    delayMin: 0,
  },
  {
    id: '12002',
    name: '12002 Shatabdi Exp',
    category: 'PASSENGER',
    status: 'ON_TIME',
    speedKmh: 112,
    direction: -1,
    progress: 0.78,
    delayMin: 0,
  },
  {
    id: '22181',
    name: '22181 Gondwana Exp',
    category: 'PASSENGER',
    status: 'DELAYED',
    speedKmh: 46,
    direction: 1,
    progress: 0.27,
    delayMin: 14,
  },
  {
    id: '50104',
    name: 'BCN Freight 50104',
    category: 'FREIGHT',
    status: 'FREIGHT',
    speedKmh: 58,
    direction: -1,
    progress: 0.54,
    delayMin: 2,
  },
  {
    id: '11071',
    name: '11071 Kamayani Exp',
    category: 'PASSENGER',
    status: 'ON_TIME',
    speedKmh: 92,
    direction: 1,
    progress: 0.64,
    delayMin: 0,
  },
  {
    id: '50219',
    name: 'BOXN Coal 50219',
    category: 'FREIGHT',
    status: 'FREIGHT',
    speedKmh: 52,
    direction: 1,
    progress: 0.85,
    delayMin: 4,
  },
  {
    id: '12854',
    name: '12854 Amarkantak Exp',
    category: 'PASSENGER',
    status: 'DELAYED',
    speedKmh: 42,
    direction: -1,
    progress: 0.34,
    delayMin: 18,
  },
  {
    id: '19344',
    name: '19344 Panchvalley Exp',
    category: 'PASSENGER',
    status: 'ON_TIME',
    speedKmh: 76,
    direction: -1,
    progress: 0.91,
    delayMin: 0,
  },
]

function interpolatePath(points, t) {
  if (!points.length) return [23.0, 77.6]
  if (points.length === 1) return points[0]
  const clamped = Math.max(0, Math.min(1, t))
  const totalSegments = points.length - 1
  const scaled = clamped * totalSegments
  const idx = Math.min(Math.floor(scaled), totalSegments - 1)
  const localT = scaled - idx
  const [lat1, lng1] = points[idx]
  const [lat2, lng2] = points[idx + 1]
  return [lat1 + (lat2 - lat1) * localT, lng1 + (lng2 - lng1) * localT]
}

function trainColor(train) {
  if (train.status === 'DELAYED') return '#f59e0b'
  if (train.category === 'FREIGHT') return '#3b82f6'
  return '#10b981'
}

function createTrainIcon(train) {
  const color = trainColor(train)
  const arrow = train.direction > 0 ? '▶' : '◀'
  return L.divIcon({
    className: 'rs-animated-train-icon',
    html: `
      <div style="display:flex;align-items:center;gap:6px;transform:translate(-14px,-14px);pointer-events:auto;">
        <div style="width:26px;height:26px;border-radius:9999px;background:${color};border:2px solid #ffffff;box-shadow:0 2px 8px rgba(0,0,0,0.45);display:flex;align-items:center;justify-content:center;color:#fff;font-size:11px;font-weight:700;">
          ${arrow}
        </div>
        <span style="background:rgba(15,23,42,0.92);color:#f8fafc;border:1px solid ${color};padding:2px 7px;border-radius:9999px;font-size:11px;font-weight:600;white-space:nowrap;box-shadow:0 2px 6px rgba(0,0,0,0.35);">
          ${train.name} • ${train.speedKmh} km/h
        </span>
      </div>
    `,
    iconSize: [26, 26],
    iconAnchor: [13, 13],
  })
}

function createMaintenanceIcon(site) {
  const isCritical = site.severity === 'CRITICAL'
  const bg = isCritical ? '#ef4444' : '#f59e0b'
  return L.divIcon({
    className: 'rs-maintenance-icon',
    html: `
      <div style="width:28px;height:28px;border-radius:9999px;background:${bg};border:2px solid #fff;box-shadow:0 0 0 4px ${bg}44, 0 2px 8px rgba(0,0,0,0.4);display:flex;align-items:center;justify-content:center;color:#fff;font-size:13px;font-weight:700;">
        ⚠
      </div>
    `,
    iconSize: [28, 28],
    iconAnchor: [14, 14],
  })
}

function PanToTarget({ focusTarget }) {
  const map = useMap()
  useEffect(() => {
    if (focusTarget?.center) {
      map.flyTo(focusTarget.center, focusTarget.zoom ?? 11, { duration: 0.75 })
    }
  }, [map, focusTarget])
  return null
}

export default function CorridorSimulationOverlay({
  isRunning = true,
  speedMultiplier = 1,
  showTracks = true,
  showStations = true,
  showTrains = true,
  showMaintenance = true,
  focusTarget = null,
  customBlocks = [],
  draftBlock = null,
  onDragDraftBlock,
  onScheduleBlock,
}) {
  const [trains, setTrains] = useState(INITIAL_TRAINS)
  const lastFrameRef = useRef(null)

  const trackCoords = useMemo(() => CORRIDOR_TRACK_GEOMETRY, [])

  useEffect(() => {
    if (!isRunning) {
      lastFrameRef.current = null
      return undefined
    }
    let rafId = 0
    const step = (now) => {
      if (lastFrameRef.current != null) {
        const dtSec = Math.min((now - lastFrameRef.current) / 1000, 0.25)
        setTrains((prev) =>
          prev.map((train) => {
            const baseRate = (train.speedKmh / 100) * 0.012 * speedMultiplier
            let next = train.progress + train.direction * baseRate * dtSec
            if (next > 1) next = 0
            if (next < 0) next = 1
            return { ...train, progress: next }
          }),
        )
      }
      lastFrameRef.current = now
      rafId = window.requestAnimationFrame(step)
    }
    rafId = window.requestAnimationFrame(step)
    return () => window.cancelAnimationFrame(rafId)
  }, [isRunning, speedMultiplier])

  return (
    <>
      <PanToTarget focusTarget={focusTarget} />

      {/* High-contrast double-line railway track spline */}
      {showTracks && (
        <>
          <Polyline
            positions={trackCoords}
            pathOptions={{ color: '#0f172a', weight: 8, opacity: 0.85 }}
          />
          <Polyline
            positions={trackCoords}
            pathOptions={{ color: '#38bdf8', weight: 3.5, opacity: 0.95 }}
          />
          <Polyline
            positions={trackCoords}
            pathOptions={{ color: '#e2e8f0', weight: 1.5, dashArray: '6 8', opacity: 0.85 }}
          />
        </>
      )}

      {/* Maintenance Required track overlays & markers */}
      {showMaintenance &&
        MAINTENANCE_SECTIONS.map((site) => {
          const isCritical = site.severity === 'CRITICAL'
          const color = isCritical ? '#ef4444' : '#f59e0b'
          return (
            <div key={site.id}>
              <Polyline
                positions={site.coords}
                pathOptions={{
                  color,
                  weight: 9,
                  dashArray: '10 8',
                  opacity: 0.9,
                }}
              />
              <Marker position={site.center} icon={createMaintenanceIcon(site)}>
                <Popup>
                  <div className="text-xs space-y-1.5 max-w-xs">
                    <div className="font-bold text-slate-900">{site.title}</div>
                    <div className="text-slate-600">{site.kmRange} · Severity: <strong>{site.severity}</strong></div>
                    <div className="text-slate-700">{site.action}</div>
                    <button
                      type="button"
                      onClick={() => onScheduleBlock?.(site)}
                      className="mt-1 px-2.5 py-1 rounded bg-blue-600 hover:bg-blue-700 text-white font-semibold text-xs"
                    >
                      Schedule Block
                    </button>
                  </div>
                </Popup>
              </Marker>
            </div>
          )
        })}

      {/* Corridor Stations */}
      {showStations &&
        CORRIDOR_STATIONS.map((station) => (
          <CircleMarker
            key={station.id}
            center={station.coords}
            radius={6}
            pathOptions={{
              color: '#ffffff',
              weight: 2,
              fillColor: '#0284c7',
              fillOpacity: 1,
            }}
          >
            <Tooltip direction="top" offset={[0, -6]} permanent>
              <span className="text-[11px] font-semibold">{station.name}</span>
            </Tooltip>
          </CircleMarker>
        ))}

      {/* Officer-Confirmed Maintenance Blocks */}
      {showMaintenance &&
        customBlocks.map((block) => {
          const color =
            block.blockType === 'Restricted'
              ? '#DC2626'
              : block.blockType === 'Active maintenance'
                ? '#EA580C'
                : '#D97706'
          return (
            <CircleMarker
              key={block.id}
              center={[block.lat, block.lng]}
              radius={10}
              pathOptions={{ color: '#FFFFFF', weight: 2.5, fillColor: color, fillOpacity: 0.95 }}
            >
              <Popup>
                <div className="text-xs space-y-1 max-w-xs">
                  <div className="font-bold text-slate-900">{block.blockType}</div>
                  <div className="text-slate-600">
                    Snapped: {block.lat.toFixed(5)}, {block.lng.toFixed(5)}
                  </div>
                  <div className="text-slate-600">
                    GPS Offset: {Math.round(block.distanceMeters)}m · Accuracy: ±{Math.round(block.gpsAccuracy ?? 0)}m
                  </div>
                  {block.duration && <div className="text-slate-700">Duration: <strong>{block.duration}</strong></div>}
                  {block.notes && <div className="text-slate-700">{block.notes}</div>}
                </div>
              </Popup>
            </CircleMarker>
          )
        })}

      {/* Draggable Draft Block Marker (snaps to track on dragend) */}
      {draftBlock && (
        <Marker
          position={[draftBlock.lat, draftBlock.lng]}
          draggable
          eventHandlers={{
            dragend: (event) => {
              const { lat, lng } = event.target.getLatLng()
              onDragDraftBlock?.(lat, lng)
            },
          }}
        >
          <Tooltip permanent direction="top" offset={[0, -10]}>
            <span className="text-[11px] font-bold">Drag to refine block position</span>
          </Tooltip>
        </Marker>
      )}

      {/* Animated Moving Trains */}
      {showTrains &&
        trains.map((train) => {
          const pos = interpolatePath(trackCoords, train.progress)
          return (
            <Marker key={train.id} position={pos} icon={createTrainIcon(train)}>
              <Popup>
                <div className="text-xs space-y-1">
                  <div className="font-bold text-slate-900">{train.name}</div>
                  <div>Type: <strong>{train.category}</strong> · {train.direction > 0 ? 'Down Line' : 'Up Line'}</div>
                  <div>Speed: <strong>{train.speedKmh} km/h</strong></div>
                  <div>
                    Status:{' '}
                    <strong className={train.status === 'DELAYED' ? 'text-amber-600' : 'text-emerald-600'}>
                      {train.status === 'DELAYED' ? `Delayed (+${train.delayMin} min)` : 'On Time'}
                    </strong>
                  </div>
                </div>
              </Popup>
            </Marker>
          )
        })}
    </>
  )
}
