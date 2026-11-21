"""
SimulatedSmmsAdapter — Signal & Maintenance Management System (SIMULATED).

Returns SIMULATED maintenance defect records seeded from demo data.
Does NOT connect to any real SMMS.
Every response carries data_source_type="SIMULATED" and connector_version.
"""

from __future__ import annotations

from sqlalchemy.orm import Session

from app.connectors.base import DefectDTO
from app.models.entities import MaintenanceTask, RailwaySection

CONNECTOR_VERSION = "smms-sim-v1"


class SimulatedSmmsAdapter:
    """
    Simulated implementation of SmmsAdapter.
    """

    def __init__(self, db: Session | None = None) -> None:
        self.db = db

    def fetch_maintenance_defects(self, corridor_id: str) -> list[DefectDTO]:
        """
        Return simulated open maintenance defect records for a corridor.
        All records are SIMULATED — not operational data.
        """
        if not self.db:
            return []

        tasks = (
            self.db.query(MaintenanceTask)
            .join(RailwaySection, MaintenanceTask.section_id == RailwaySection.id)
            .filter(
                RailwaySection.corridor_id == corridor_id,
                MaintenanceTask.status.in_(["OPEN", "SCHEDULED"]),
                MaintenanceTask.external_reference.is_(None),
            )
            .all()
        )

        defects = []
        for t in tasks:
            defects.append(
                DefectDTO(
                    defect_id=str(t.id),
                    section_id=str(t.section_id),
                    asset_id=str(t.asset_id),
                    severity=t.severity,
                    description=t.title,
                    reported_at=t.reported_at,
                    data_source_type="SIMULATED",
                    connector_version=CONNECTOR_VERSION,
                )
            )
        return defects
