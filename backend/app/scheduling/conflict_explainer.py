"""
ConflictExplainer — classify and explain scheduling constraint violations.

Milestone 0: stub only.  Implemented in Milestone 5.

After validation, produces human-readable conflict records with:
- conflict type
- severity
- affected entities (task IDs, train run IDs, section ID)
- time range
- description
- suggested resolution (heuristic only — not authoritative)

Unassigned task reason codes (07_AI_ML §4.7):
  NO_CANDIDATE_WINDOW | TRAIN_OCCUPANCY | RESOURCE_UNAVAILABLE |
  DURATION_EXCEEDS_WINDOW | SECTION_CONFLICT | INCOMPATIBLE_TASKS |
  SOLVER_LIMIT_REACHED | UNKNOWN
"""


class ConflictExplainer:
    """
    Generates conflict and unassigned-task explanation records.

    Inputs (Milestone 5):
        - ValidationResult from ScheduleValidator
        - Solver assignments and unassigned task IDs
        - Candidate windows and occupancy intervals (for context)

    Output: list of conflict dicts and list of unassigned-reason dicts,
            ready to persist to scheduling_conflicts and return via API.
    """

    def explain(self, validation_result: dict, solver_result: dict) -> dict:
        # TODO (Milestone 5): implement conflict classification and explanation
        raise NotImplementedError("ConflictExplainer not yet implemented.")
