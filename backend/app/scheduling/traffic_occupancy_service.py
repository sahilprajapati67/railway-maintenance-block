"""
TrafficOccupancyService — build simulated train occupancy intervals.

Milestone 0: stub only.  Implemented in Milestone 5.

Converts train run schedules (from TimetableAdapter + TdmsAdapter) into
time intervals during which each track section is occupied by a moving train,
including the configured safety buffer before and after each run.
"""


class TrafficOccupancyService:
    """
    Builds train occupancy intervals for a section and time window.

    Inputs (Milestone 5):
        - corridor_id
        - planning horizon
        - TimetableAdapter / TdmsAdapter output
        - configured safety buffer (minutes)

    Output: list of OccupancyInterval objects keyed by section_id.
    """

    def build_intervals(
        self, corridor_id: str, planning_start, planning_end, safety_buffer_minutes: int = 15
    ) -> list:
        # TODO (Milestone 5): implement using timetable and delay adapter data
        raise NotImplementedError("TrafficOccupancyService not yet implemented.")
