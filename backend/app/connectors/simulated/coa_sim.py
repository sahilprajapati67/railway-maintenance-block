"""
SimulatedCoaAdapter — Controller of Availability (SIMULATED).

SAFETY (D-06): This adapter returns crew and equipment AVAILABILITY WINDOWS
only.  It does NOT grant block permission, does NOT issue operational
instructions, and does NOT connect to any real COA system.
Every response carries data_source_type="SIMULATED" and connector_version.

# SAFETY ASSERTION: this adapter returns scheduling availability only.
# It does NOT grant block permission.
"""

from __future__ import annotations

from datetime import datetime

from sqlalchemy.orm import Session

from app.connectors.base import CrewSlotDTO, EquipmentSlotDTO
from app.models.entities import Resource, ResourceAvailability

CONNECTOR_VERSION = "coa-sim-v1"


class SimulatedCoaAdapter:
    """
    Simulated implementation of CoaAdapter.

    Returns crew and equipment AVAILABILITY only — never block approvals.
    """

    def __init__(self, db: Session | None = None) -> None:
        self.db = db

    def fetch_crew_availability(
        self, department_id: str, from_time: datetime, to_time: datetime
    ) -> list[CrewSlotDTO]:
        """
        Return simulated crew availability windows for a department.
        SIMULATED — not operational data. No block permission implied.
        """
        if not self.db:
            return []

        slots = (
            self.db.query(ResourceAvailability)
            .join(Resource, ResourceAvailability.resource_id == Resource.id)
            .filter(
                Resource.department_id == department_id,
                Resource.resource_type.in_(["CREW", "GANG"]),
                ResourceAvailability.availability_status == "AVAILABLE",
                ResourceAvailability.available_from <= to_time,
                ResourceAvailability.available_to >= from_time,
            )
            .all()
        )

        results = []
        for s in slots:
            results.append(
                CrewSlotDTO(
                    resource_id=str(s.resource_id),
                    department_id=str(department_id),
                    available_from=s.available_from,
                    available_to=s.available_to,
                    data_source_type="SIMULATED",
                    connector_version=CONNECTOR_VERSION,
                )
            )
        return results

    def fetch_equipment_availability(
        self, equipment_id: str, from_time: datetime, to_time: datetime
    ) -> list[EquipmentSlotDTO]:
        """
        Return simulated equipment availability windows.
        SIMULATED — not operational data. No block permission implied.
        """
        if not self.db:
            return []

        slots = (
            self.db.query(ResourceAvailability)
            .join(Resource, ResourceAvailability.resource_id == Resource.id)
            .filter(
                Resource.id == equipment_id,
                ResourceAvailability.availability_status == "AVAILABLE",
                ResourceAvailability.available_from <= to_time,
                ResourceAvailability.available_to >= from_time,
            )
            .all()
        )

        results = []
        for s in slots:
            res = self.db.query(Resource).filter(Resource.id == equipment_id).first()
            dept_id = str(res.department_id) if res else "UNKNOWN"
            results.append(
                EquipmentSlotDTO(
                    equipment_id=str(s.resource_id),
                    department_id=dept_id,
                    available_from=s.available_from,
                    available_to=s.available_to,
                    data_source_type="SIMULATED",
                    connector_version=CONNECTOR_VERSION,
                )
            )
        return results
