"""
Generate deterministic, curved synthetic corridor GeoJSON per Decision D-02:
- Corridor: DEMO-CORRIDOR-01 ("Central Demo Division — SIMULATED")
- 8 Stations: STA-01 through STA-08 (fictional names)
- Curved track geometries with >= 30 vertices per section
- Branch/loop topology so at least 2 distinct routes share a section
- Total route extent ~120-150 km
- Outputs data/seed/corridor.geojson, frontend/public/data/corridor.geojson,
  and data/source_manifest.json with explicit SIMULATED labels.
"""

import json
import math
import os
import shutil

from app.core.config import settings


def haversine_distance_km(lon1: float, lat1: float, lon2: float, lat2: float) -> float:
    """Calculate the great circle distance between two points in kilometers."""
    R = 6371.0
    phi1 = math.radians(lat1)
    phi2 = math.radians(lat2)
    delta_phi = math.radians(lat2 - lat1)
    delta_lambda = math.radians(lon2 - lon1)
    a = (
        math.sin(delta_phi / 2.0) ** 2
        + math.cos(phi1) * math.cos(phi2) * math.sin(delta_lambda / 2.0) ** 2
    )
    c = 2 * math.atan2(math.sqrt(a), math.sqrt(1 - a))
    return R * c


def generate_curved_polyline(
    lon1: float,
    lat1: float,
    lon2: float,
    lat2: float,
    num_vertices: int = 35,
    arc_factor: float = 0.015,
) -> list[list[float]]:
    """
    Generate an array of [longitude, latitude] coordinates forming a gentle curve
    between two endpoints with at least num_vertices vertices.
    """
    coords = []
    dx = lon2 - lon1
    dy = lat2 - lat1
    perp_x = -dy
    perp_y = dx
    length = math.sqrt(perp_x**2 + perp_y**2)
    if length > 0:
        perp_x /= length
        perp_y /= length

    for i in range(num_vertices):
        t = i / (num_vertices - 1)
        displacement = math.sin(math.pi * t) * arc_factor
        lon = lon1 + t * dx + displacement * perp_x
        lat = lat1 + t * dy + displacement * perp_y
        coords.append([round(lon, 6), round(lat, 6)])

    return coords


def build_corridor(seed: int = 42) -> dict:
    stations = [
        {"code": "STA-01", "name": "Demopur Central", "lon": 77.4000, "lat": 23.2500},
        {"code": "STA-02", "name": "Synthabad Junction", "lon": 77.6200, "lat": 23.1800},
        {"code": "STA-03", "name": "Narmada Demo Ghat", "lon": 77.8500, "lat": 23.0800},
        {"code": "STA-04", "name": "Satpura Way", "lon": 78.1000, "lat": 22.9500},
        {"code": "STA-05", "name": "Testgarh South", "lon": 78.3500, "lat": 22.8200},
        {"code": "STA-06", "name": "Simulnagar Terminus", "lon": 78.6000, "lat": 22.7000},
        {"code": "STA-07", "name": "Vindhya Loop East", "lon": 78.0500, "lat": 23.2000},
        {"code": "STA-08", "name": "Pachmarhi Link", "lon": 78.2800, "lat": 23.0500},
    ]

    section_defs = [
        ("SEC-01", "STA-01", "STA-02", 2, 0.012),
        ("SEC-02", "STA-02", "STA-03", 2, -0.015),
        ("SEC-03", "STA-03", "STA-04", 2, 0.010),
        ("SEC-04", "STA-04", "STA-05", 2, -0.012),
        ("SEC-05", "STA-05", "STA-06", 2, 0.015),
        ("SEC-06", "STA-03", "STA-07", 1, 0.018),
        ("SEC-07", "STA-07", "STA-08", 1, -0.015),
        ("SEC-08", "STA-08", "STA-05", 1, 0.012),
    ]

    features = []
    sta_map = {s["code"]: s for s in stations}
    for s in stations:
        features.append({
            "type": "Feature",
            "geometry": {
                "type": "Point",
                "coordinates": [s["lon"], s["lat"]],
            },
            "properties": {
                "feature_type": "station",
                "station_code": s["code"],
                "station_name": s["name"],
                "data_source_type": "SIMULATED",
                "source": "RailSync Synthetic Corridor Generator",
            },
        })

    total_length_km = 0.0
    for code, from_code, to_code, tracks, arc in section_defs:
        s_from = sta_map[from_code]
        s_to = sta_map[to_code]
        coords = generate_curved_polyline(
            s_from["lon"], s_from["lat"], s_to["lon"], s_to["lat"], num_vertices=35, arc_factor=arc
        )
        sec_length = 0.0
        for i in range(len(coords) - 1):
            sec_length += haversine_distance_km(
                coords[i][0], coords[i][1], coords[i + 1][0], coords[i + 1][1]
            )
        total_length_km += sec_length

        features.append({
            "type": "Feature",
            "geometry": {
                "type": "LineString",
                "coordinates": coords,
            },
            "properties": {
                "feature_type": "track_section",
                "section_code": code,
                "from_station_code": from_code,
                "to_station_code": to_code,
                "track_count": tracks,
                "distance_km": round(sec_length, 3),
                "vertex_count": len(coords),
                "data_source_type": "SIMULATED",
                "source": "RailSync Synthetic Corridor Generator",
            },
        })

    geojson = {
        "type": "FeatureCollection",
        "corridor_code": "DEMO-CORRIDOR-01",
        "name": "Central Demo Division — SIMULATED",
        "provenance": {
            "data_source_type": "SIMULATED",
            "source_name": "generate_corridor.py",
            "seed": seed,
            "total_network_km": round(total_length_km, 2),
        },
        "features": features,
    }
    return geojson


def main():
    seed = settings.corridor_seed
    geojson = build_corridor(seed=seed)
    station_features = [
        feature
        for feature in geojson["features"]
        if feature["properties"].get("feature_type") == "station"
    ]
    station_codes = [
        feature["properties"]["station_code"]
        for feature in station_features
    ]

    repo_root = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
    data_seed_dir = os.path.join(repo_root, "data", "seed")
    os.makedirs(data_seed_dir, exist_ok=True)

    out_file = os.path.join(data_seed_dir, "corridor.geojson")
    with open(out_file, "w", encoding="utf-8") as f:
        json.dump(geojson, f, indent=2)
    print(f"Generated {out_file}")

    fe_public_data = os.path.join(repo_root, "frontend", "public", "data")
    os.makedirs(fe_public_data, exist_ok=True)
    fe_out_file = os.path.join(fe_public_data, "corridor.geojson")
    shutil.copyfile(out_file, fe_out_file)
    print(f"Copied to {fe_out_file}")

    manifest = {
        "datasets": [
            {
                "id": "DEMO-CORRIDOR-01",
                "name": "Central Demo Division Corridor Geometry",
                "data_source_type": "SIMULATED",
                "license": "Public Domain / CC0 - Synthetic Academic Dataset",
                "attribution": "RailSync Project - Fully Synthetic Track Model",
                "version": "1.0.0",
                "generator_script": "scripts/generate_corridor.py",
                "seed": seed,
                "station_count": len(station_features),
                "station_codes": station_codes,
                "notes": "Generated with curved bezier polylines (>=30 vertices/section) to demonstrate railway tracking without operational data.",
            }
        ]
    }
    manifest_file = os.path.join(repo_root, "data", "source_manifest.json")
    with open(manifest_file, "w", encoding="utf-8") as f:
        json.dump(manifest, f, indent=2)
    shutil.copyfile(manifest_file, os.path.join(fe_public_data, "source_manifest.json"))
    print(f"Generated {manifest_file}")


if __name__ == "__main__":
    main()
