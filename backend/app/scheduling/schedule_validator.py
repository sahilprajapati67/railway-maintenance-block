"""
ScheduleValidator — independent post-solver hard-constraint check.

Milestone 0: stub only.  Implemented in Milestone 5.

After the CP-SAT solver returns assignments, this module re-validates every
hard constraint in ordinary Python (no solver dependency).  If any hard
violation exists, the run is marked invalid and must NOT be presented as a
valid proposed schedule.

Also validates assigned_resource_ids in each assignment against the resources
table (D-10 — service-layer validation).
"""


class ScheduleValidator:
    """
    Validates a solver result against all hard constraints.

    Checks (Milestone 5):
        - interval boundaries (ends_at > starts_at, fits in block)
        - train occupancy overlap (no overlap with occupancy + buffer)
        - section compatibility (task on correct section)
        - resource capacity (no over-allocation)
        - duplicate task assignment (at most one per task)
        - window fit (task duration <= block duration)
        - task/section consistency (asset belongs to section)
        - resource ID validity (D-10: all IDs exist in resources table)

    Returns: ValidationResult with is_valid, hard_constraint_violations,
             warnings.
    """

    def validate(self, schedule_run_id: str, assignments: list) -> dict:
        # TODO (Milestone 5): implement full constraint re-check
        raise NotImplementedError("ScheduleValidator not yet implemented.")
