"""Pure route geometry helpers for the deterministic train simulation."""

import math


EARTH_RADIUS_M = 6_371_000.0


def haversine(lon1: float, lat1: float, lon2: float, lat2: float) -> float:
    """Return the geodesic distance in metres between two [lon, lat] points."""
    phi1, phi2 = math.radians(lat1), math.radians(lat2)
    delta_phi = math.radians(lat2 - lat1)
    delta_lon = math.radians(lon2 - lon1)
    a = (
        math.sin(delta_phi / 2.0) ** 2
        + math.cos(phi1) * math.cos(phi2) * math.sin(delta_lon / 2.0) ** 2
    )
    return 2.0 * EARTH_RADIUS_M * math.atan2(math.sqrt(a), math.sqrt(max(0.0, 1.0 - a)))


def segment_lengths(coordinates: list[list[float]]) -> list[float]:
    """Return the length of every consecutive polyline segment."""
    return [
        haversine(start[0], start[1], end[0], end[1])
        for start, end in zip(coordinates, coordinates[1:])
    ]


def cumulative_segment_lengths(coordinates: list[list[float]]) -> list[float]:
    """Return cumulative endpoints: [0, len(segment1), len(segment1 + 2), ...]."""
    cumulative = [0.0]
    total = 0.0
    for length in segment_lengths(coordinates):
        total += length
        cumulative.append(total)
    return cumulative


def position_at_distance(
    coordinates: list[list[float]], distance_m: float
) -> tuple[float, float, float, int]:
    """Interpolate a position at a clamped distance along a polyline.

    Returns (longitude, latitude, segment_fraction, segment_index).
    """
    if not coordinates:
        raise ValueError("A route polyline requires at least one coordinate")

    if len(coordinates) == 1:
        return coordinates[0][0], coordinates[0][1], 0.0, 0

    cumulative = cumulative_segment_lengths(coordinates)
    total = cumulative[-1]
    distance = min(max(distance_m, 0.0), total)

    for index, (start, end) in enumerate(zip(coordinates, coordinates[1:])):
        segment_start = cumulative[index]
        segment_end = cumulative[index + 1]
        segment_length = segment_end - segment_start
        if distance <= segment_end or index == len(coordinates) - 2:
            fraction = 0.0 if segment_length == 0 else (distance - segment_start) / segment_length
            fraction = min(max(fraction, 0.0), 1.0)
            lon = start[0] + (end[0] - start[0]) * fraction
            lat = start[1] + (end[1] - start[1]) * fraction
            return lon, lat, fraction, index

    return coordinates[-1][0], coordinates[-1][1], 1.0, len(coordinates) - 2


def bearing_from_segment(
    start: list[float], end: list[float]
) -> float:
    """Return initial bearing in degrees clockwise from north."""
    lon1, lat1 = map(math.radians, (start[0], start[1]))
    lon2, lat2 = map(math.radians, (end[0], end[1]))
    delta_lon = lon2 - lon1
    y = math.sin(delta_lon) * math.cos(lat2)
    x = math.cos(lat1) * math.sin(lat2) - math.sin(lat1) * math.cos(lat2) * math.cos(delta_lon)
    return (math.degrees(math.atan2(y, x)) + 360.0) % 360.0
