"""
CandidateWindowService — generate candidate maintenance block windows.

Milestone 0: stub only.  Implemented in Milestone 5.

Generates time windows within the planning horizon during which a track
section is available for maintenance (i.e., not occupied by trains plus
configured safety buffer, and within department operating hours).
"""


class CandidateWindowService:
    """
    Builds the list of candidate maintenance windows for a scheduling run.

    Inputs (Milestone 5):
        - corridor/section scope
        - planning horizon (start, end, preset)
        - train occupancy intervals (from TrafficOccupancyService)
        - configured safety buffers

    Output: list of CandidateWindow objects, each with section_id, starts_at,
    ends_at, and available capacity.
    """

    def generate(self, corridor_id: str, planning_start, planning_end) -> list:
        # TODO (Milestone 5): implement window generation
        raise NotImplementedError("CandidateWindowService not yet implemented.")
