"""
Scheduling module — CP-SAT block scheduler, validator and conflict explainer.

All six service files are present as stubs in Milestone 0.
Full implementation in Milestone 5.

Module responsibilities (per 10_ANTIGRAVITY_AGENT_GUIDE §6):
  candidate_window_service   — generate candidate maintenance windows
  traffic_occupancy_service  — build train occupancy intervals
  resource_availability_service — check crew/equipment calendars
  ortools_scheduler          — CP-SAT model, solve, return assignments
  schedule_validator         — independent Python re-check of hard constraints
  conflict_explainer         — classify and explain constraint violations
"""
