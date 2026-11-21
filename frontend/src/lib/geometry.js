export const EARTH_RADIUS_M = 6371000

export function haversine(lon1, lat1, lon2, lat2) {
  const toRad = (value) => (value * Math.PI) / 180
  const phi1 = toRad(lat1)
  const phi2 = toRad(lat2)
  const deltaPhi = toRad(lat2 - lat1)
  const deltaLon = toRad(lon2 - lon1)
  const a =
    Math.sin(deltaPhi / 2) ** 2 +
    Math.cos(phi1) * Math.cos(phi2) * Math.sin(deltaLon / 2) ** 2
  return 2 * EARTH_RADIUS_M * Math.atan2(Math.sqrt(a), Math.sqrt(1 - a))
}

export function segmentLengths(coordinates) {
  return coordinates.slice(1).map((end, index) =>
    haversine(coordinates[index][0], coordinates[index][1], end[0], end[1]),
  )
}

export function cumulativeSegmentLengths(coordinates) {
  const cumulative = [0]
  let total = 0
  for (const length of segmentLengths(coordinates)) {
    total += length
    cumulative.push(total)
  }
  return cumulative
}

export function positionAtDistance(coordinates, distanceM) {
  if (!coordinates?.length) throw new Error('Polyline coordinates are required')
  if (coordinates.length === 1) return { longitude: coordinates[0][0], latitude: coordinates[0][1], fraction: 0, segmentIndex: 0 }

  const cumulative = cumulativeSegmentLengths(coordinates)
  const total = cumulative.at(-1)
  const distance = Math.min(Math.max(distanceM, 0), total)

  for (let index = 0; index < coordinates.length - 1; index += 1) {
    const segmentStart = cumulative[index]
    const segmentEnd = cumulative[index + 1]
    const segmentLength = segmentEnd - segmentStart
    if (distance <= segmentEnd || index === coordinates.length - 2) {
      const fraction = segmentLength === 0
        ? 0
        : Math.min(Math.max((distance - segmentStart) / segmentLength, 0), 1)
      const start = coordinates[index]
      const end = coordinates[index + 1]
      return {
        longitude: start[0] + (end[0] - start[0]) * fraction,
        latitude: start[1] + (end[1] - start[1]) * fraction,
        fraction,
        segmentIndex: index,
      }
    }
  }

  return {
    longitude: coordinates.at(-1)[0],
    latitude: coordinates.at(-1)[1],
    fraction: 1,
    segmentIndex: coordinates.length - 2,
  }
}

export function bearingFromSegment(start, end) {
  const toRad = (value) => (value * Math.PI) / 180
  const lon1 = toRad(start[0])
  const lat1 = toRad(start[1])
  const lon2 = toRad(end[0])
  const lat2 = toRad(end[1])
  const deltaLon = lon2 - lon1
  const y = Math.sin(deltaLon) * Math.cos(lat2)
  const x =
    Math.cos(lat1) * Math.sin(lat2) -
    Math.sin(lat1) * Math.cos(lat2) * Math.cos(deltaLon)
  return (Math.atan2(y, x) * 180 / Math.PI + 360) % 360
}
