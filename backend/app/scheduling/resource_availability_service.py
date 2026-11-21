"""
ResourceAvailabilityService — check crew and equipment calendars.

Milestone 0: stub only.  Implemented in Milestone 5.

Queries resource_availability records (from the DB and CoaAdapter) and
returns a map of resource_id → available time intervals for the planning
horizon.  Validates resource IDs against the resources table (D-10).
"""


class ResourceAvailabilityService:
    """
    Builds resource availability maps for a scheduling run.

    Inputs (Milestone 5):
        - list of resource IDs required by eligible tasks
        - planning horizon
        - CoaAdapter (crew/equipment availability — NOT block approvals)

    Output: dict mapping resource_id → list of (available_from, available_to).

    D-10: validates all resource IDs against the resources table before
    returning.  Invalid IDs raise ValueError.
    """

    def build_availability_map(
        self, resource_ids: list[str], planning_start, planning_end
    ) -> dict:
        # TODO (Milestone 5): query resource_availability + CoaAdapter
        raise NotImplementedError("ResourceAvailabilityService not yet implemented.")
