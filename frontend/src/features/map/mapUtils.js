import L from 'leaflet'

export const STATUS_STYLES = {
  NORMAL: {
    color: '#16A34A', // var(--map-normal)
    dashArray: null,
    weight: 3,
    label: 'Normal',
  },
  OCCUPIED: {
    color: '#2563EB', // var(--map-occupied)
    dashArray: null,
    weight: 4,
    label: 'Occupied',
  },
  PLANNED_MAINTENANCE: {
    color: '#D97706', // var(--map-planned)
    dashArray: '8, 6',
    weight: 4,
    label: 'Planned maintenance',
  },
  ACTIVE_MAINTENANCE: {
    color: '#EA580C', // var(--map-active)
    dashArray: '10, 5',
    weight: 5,
    label: 'Active maintenance',
  },
  RESTRICTED: {
    color: '#DC2626', // var(--map-blocked)
    dashArray: '2, 7',
    weight: 5,
    label: 'Restricted',
  },
}

export function mapGeoCoordinates(feature) {
  if (!feature?.geometry) return []
  if (feature.geometry.type === 'LineString') {
    return feature.geometry.coordinates.map(([lon, lat]) => [lat, lon])
  }
  return []
}

export function routeLineCoordinates(route) {
  if (route?.geometry?.type === 'LineString') {
    return route.geometry.coordinates.map(([lon, lat]) => [lat, lon])
  }
  return []
}

export function worksiteIcon(isActive, isSelected) {
  const activeClass = isActive ? 'worksite-marker-active' : ''
  const selectedClass = isSelected ? 'worksite-marker-selected' : ''
  return L.divIcon({
    className: '',
    html: `<div class="worksite-marker-pin ${activeClass} ${selectedClass}" aria-label="Maintenance worksite">🔧</div>`,
    iconSize: [24, 24],
    iconAnchor: [12, 12],
  })
}

export function trainIcon(bearing, selected) {
  return L.divIcon({
    className: '',
    html: `<div class="${selected ? 'rail-sync-train rail-sync-train-selected' : 'rail-sync-train'}" style="transform: rotate(${bearing}deg)" aria-label="Simulated train"><span></span></div>`,
    iconSize: [28, 28],
    iconAnchor: [14, 14],
  })
}

export function formatTime(value) {
  if (!value) return '--:--'
  const date = new Date(value)
  return Number.isNaN(date.getTime())
    ? '--:--'
    : date.toLocaleTimeString([], { hour: '2-digit', minute: '2-digit', second: '2-digit' })
}

export function formatIndiaDateTime(value) {
  if (!value) return '--:--'
  const date = new Date(value)
  return Number.isNaN(date.getTime())
    ? '--:--'
    : date.toLocaleString('en-IN', {
        timeZone: 'Asia/Kolkata',
        hour: '2-digit',
        minute: '2-digit',
      })
}

export function positionStyle(startValue, endValue, rangeStart, rangeEnd) {
  const start = new Date(startValue).getTime()
  const end = new Date(endValue).getTime()
  const total = Math.max(1, rangeEnd - rangeStart)
  const left = Math.max(0, Math.min(100, ((start - rangeStart) / total) * 100))
  const right = Math.max(0, Math.min(100, ((end - rangeStart) / total) * 100))
  const width = Math.max(0.6, right - left)
  return { left: `${left}%`, width: `${width}%` }
}
