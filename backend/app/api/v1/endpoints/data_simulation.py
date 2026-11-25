"""Read-only source manifest and provenance summaries for the demo UI."""

import json
from pathlib import Path
from typing import Any

from fastapi import APIRouter, Depends
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.auth import get_current_user
from app.core.config import settings
from app.core.database import Base, get_db
from app.models.entities import User  # noqa: F401 - loads mapped metadata

router = APIRouter()
SOURCE_MANIFEST = Path(__file__).resolve().parents[5] / "data" / "source_manifest.json"


def _provenance_counts(db: Session) -> dict[str, dict[str, int]]:
    counts: dict[str, dict[str, int]] = {}
    provenance_types = ("PUBLIC_REFERENCE", "SIMULATED", "MANUAL_DEMO", "DERIVED")
    for table in Base.metadata.sorted_tables:
        if "data_source_type" not in table.c:
            continue
        rows = db.execute(
            select(table.c.data_source_type, func.count())
            .group_by(table.c.data_source_type)
        ).all()
        observed = {source_type: int(count) for source_type, count in rows}
        counts[table.name] = {source_type: observed.get(source_type, 0) for source_type in provenance_types}
    return counts


@router.get("/data/sources")
def list_data_sources(
    db: Session = Depends(get_db), _user: User = Depends(get_current_user)
) -> dict[str, Any]:
    """Return checked-in dataset metadata and live per-table provenance counts."""
    with SOURCE_MANIFEST.open(encoding="utf-8") as manifest_file:
        manifest = json.load(manifest_file)
    provenance_counts = _provenance_counts(db)
    datasets = []
    for source in manifest.get("datasets", []):
        source_type = source.get("data_source_type", "SIMULATED")
        datasets.append(
            {
                **source,
                "provider": source.get("provider", "RailSync project (authored dataset)"),
                "source_url": source.get("source_url"),
                "retrieval_date": source.get("retrieval_date"),
                "licence": source.get("licence", source.get("license")),
                "update_date": source.get("update_date"),
                "limitations": source.get("limitations", source.get("notes")),
                "classification": (
                    "real public reference"
                    if source_type == "PUBLIC_REFERENCE"
                    else "simulated"
                    if source_type == "SIMULATED"
                    else source_type.lower().replace("_", " ")
                ),
                "display_name": "Synthetic — authored for this project"
                if source.get("id") == "DEMO-CORRIDOR-01"
                else source.get("name"),
                "record_counts": {
                    table: sum(table_counts.values())
                    for table, table_counts in provenance_counts.items()
                    if table in {"stations", "railway_sections", "routes", "train_runs"}
                },
            }
        )
    return {
        "datasets": datasets,
        "provenance_counts": provenance_counts,
        "provenance_types": ["PUBLIC_REFERENCE", "SIMULATED", "MANUAL_DEMO", "DERIVED"],
        "connectors": [
            {"name": "TMS", "connector_version": "tms-sim-v1", "label": "SIMULATED adapter"},
            {"name": "SMMS", "connector_version": "smms-sim-v1", "label": "SIMULATED adapter"},
            {"name": "TDMS", "connector_version": "tdms-sim-v1", "label": "SIMULATED adapter"},
            {"name": "COA", "connector_version": "coa-sim-v1", "label": "SIMULATED adapter"},
            {"name": "Timetable", "connector_version": "timetable-sim-v1", "label": "SIMULATED adapter"},
            {"name": "Forecast", "connector_version": "forecast-sim-v1", "label": "SIMULATED adapter"},
        ],
        "map_attribution": "© OpenStreetMap contributors (ODbL) · "
        + (settings.map_attribution or manifest.get("datasets", [{}])[0].get("attribution", "RailSync synthetic data")),
        "simulation_time_scale": {
            "base_rate_sim_seconds_per_real_second": settings.simulation_base_rate_sim_seconds_per_real_second,
            "explanation": "At 1×, 1 real minute = 1 simulated hour.",
        },
        "data_status": "SIMULATED",
    }
