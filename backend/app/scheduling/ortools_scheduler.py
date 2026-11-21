"""
OR-Tools CP-SAT scheduler.

Milestone 0: stub only.  Implemented in Milestone 5.

Builds the CP-SAT integer-programming model from candidate windows, task
weights, occupancy intervals, and resource constraints, then runs the solver
within the configured time limit.

Important:
- Do NOT claim these are official Indian Railways operating rules.
  They are explicit, simplified, documented demo constraints.
- CP-SAT must return a real solver status (OPTIMAL / FEASIBLE / INFEASIBLE /
  UNKNOWN / MODEL_INVALID).  Never display INFEASIBLE as a valid schedule.
- Run the independent ScheduleValidator after the solver returns.
"""


class OrtoolsScheduler:
    """
    Wraps Google OR-Tools CP-SAT solver for maintenance block assignment.

    Inputs (Milestone 5):
        - eligible tasks with priority weights and durations
        - candidate windows (from CandidateWindowService)
        - train occupancy intervals (from TrafficOccupancyService)
        - resource availability map (from ResourceAvailabilityService)
        - objective weights and time limit (from schedule run configuration)

    Output: SchedulerResult with solver_status, assignments, and
            unassigned_reasons.

    D-09: if candidate_pairs > MAX_CANDIDATE_PAIRS, decomposes by TIME
    (never by section) and rolls chronologically.
    """

    def solve(self, schedule_run_id: str, config: dict) -> dict:
        # TODO (Milestone 5): build CP-SAT model and run solver
        raise NotImplementedError("OrtoolsScheduler not yet implemented.")
