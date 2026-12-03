import { useEffect, useMemo, useState } from 'react'
import { Link } from 'react-router-dom'
import {
  MapContainer,
  TileLayer,
  useMap,
} from 'react-leaflet'
import 'leaflet/dist/leaflet.css'
import { StaticMapLayers } from '../map/LiveOperationsPage.jsx'
import CorridorSimulationOverlay from '../map/CorridorSimulationOverlay.jsx'
import { useDashboardMap } from '../../hooks/useDashboard.js'

function mapPoints(geojson) {
  const points = []
  for (const feature of geojson?.features ?? []) {
    if (feature.geometry?.type === 'Point') {
      const [longitude, latitude] = feature.geometry.coordinates
      points.push([latitude, longitude])
    } else if (feature.geometry?.type === 'LineString') {
      for (const [longitude, latitude] of feature.geometry.coordinates) {
        points.push([latitude, longitude])
      }
    }
  }
  return points
}

function FitMapBounds({ points }) {
  const map = useMap()
  useEffect(() => {
    if (points.length) map.fitBounds(points, { padding: [18, 18] })
  }, [map, points])
  return null
}

export default function DashboardMapCard({ corridorId }) {
  const query = useDashboardMap(corridorId)
  const [tileFailed, setTileFailed] = useState(false)
  const points = useMemo(() => mapPoints(query.data?.geojson), [query.data])

  return (
    <section className="dashboard-card" aria-labelledby="dashboard-map-title">
      <header className="dashboard-card-header">
        <div>
          <h2 id="dashboard-map-title">Corridor map</h2>
          <p>{query.data?.name ?? 'SIMULATED corridor overview'}</p>
        </div>
        <DataStatusBadge status={query.data?.data_status} />
      </header>
      {query.isLoading && <CardSkeleton label="Loading corridor map" />}
      {query.isError && (
        <CardError
          message={query.error.message}
          onRetry={() => query.refetch()}
        />
      )}
      {!query.isLoading && !query.isError && !points.length && (
        <CardEmpty
          message={corridorId ? 'No corridor geometry is available.' : 'No corridor is available yet.'}
          actionLabel="Open full map"
          to="/operations"
        />
      )}
      {!query.isLoading && !query.isError && points.length > 0 && (
        <>
          <div className="dashboard-map-frame">
            <MapContainer
              center={points[0]}
              zoom={9}
              className="dashboard-map neutral-map dark-rail-map"
              aria-label="Railway corridor map"
              attributionControl
            >
              {!tileFailed && (
                <>
                  <TileLayer
                    url="https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png"
                    opacity={0.75}
                    attribution='&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a> contributors'
                    eventHandlers={{ tileerror: () => setTileFailed(true) }}
                  />
                  <TileLayer
                    url="https://{s}.tiles.openrailwaymap.org/standard/{z}/{x}/{y}.png"
                    opacity={0.9}
                    attribution='&copy; <a href="https://www.openrailwaymap.org/">OpenRailwayMap</a>'
                  />
                </>
              )}
              <FitMapBounds points={points} />
              <StaticMapLayers
                geojson={query.data.geojson}
                showTracks
                showStations
                stationLabels={false}
                selectedRoute={null}
              />
              <CorridorSimulationOverlay isRunning speedMultiplier={1} />
            </MapContainer>
          </div>
          <p className="dashboard-map-attribution">
            {query.data.attribution?.join(' · ') || 'SIMULATED map data'}
          </p>
        </>
      )}
      <Link className="dashboard-card-link" to="/operations">Open full map</Link>
    </section>
  )
}

export function DataStatusBadge({ status }) {
  return (
    <span className="dashboard-data-status" aria-label={`Data status: ${status || 'not returned'}`}>
      {status || 'STATUS —'}
    </span>
  )
}

export function CardSkeleton({ label }) {
  return (
    <div className="dashboard-skeleton" role="status" aria-label={label}>
      <span />
      <span />
      <span />
    </div>
  )
}

export function CardError({ message, onRetry }) {
  return (
    <div className="dashboard-card-state" role="alert">
      <p>{message || 'This data could not be loaded.'}</p>
      <button type="button" onClick={onRetry}>Retry</button>
    </div>
  )
}

export function CardEmpty({ message, actionLabel, to }) {
  return (
    <div className="dashboard-card-state">
      <p>{message}</p>
      {actionLabel && to && <Link className="dashboard-card-link" to={to}>{actionLabel}</Link>}
    </div>
  )
}
