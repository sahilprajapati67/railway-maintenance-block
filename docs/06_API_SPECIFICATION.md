# 06 --- API Specification

Base path: `/api/v1`\
Format: JSON\
Authentication: bearer token for protected endpoints.\
Time: ISO-8601 timestamps; store UTC; display Asia/Kolkata in frontend.

## 1. Standard response conventions

Success list:

``` json
{
  "items": [],
  "page": 1,
  "page_size": 20,
  "total": 0
}
```

Error:

``` json
{
  "error": {
    "code": "VALIDATION_ERROR",
    "message": "The request could not be processed.",
    "details": []
  }
}
```

Use appropriate HTTP status codes: 200, 201, 204, 400, 401, 403, 404,
409, 422, 500.

## 2. Health and authentication

  Method   Endpoint        Purpose
  -------- --------------- -----------------------
  GET      `/health`       Liveness
  GET      `/ready`        Database/readiness
  POST     `/auth/login`   Login and issue token
  GET      `/auth/me`      Current user

## 3. Dashboard

  Method   Endpoint                                  Purpose
  -------- ----------------------------------------- -----------------------------
  GET      `/dashboard/summary?corridor_id=&date=`   KPI summary
  GET      `/dashboard/alerts?corridor_id=`          Current demo alerts
  GET      `/dashboard/activity`                     Recent audit/activity items

Summary response should include counts and explicit data-mode labels.

## 4. Reference data

  -----------------------------------------------------------------------
  Method                  Endpoint                Purpose
  ----------------------- ----------------------- -----------------------
  GET                     `/corridors`            List corridors

  GET                     `/corridors/{id}`       Corridor details

  GET                     `/corridors/{id}/map`   GeoJSON corridor,
                                                  sections and stations

  GET                     `/stations`             Search stations

  GET                     `/sections`             Filter railway sections

  GET                     `/trains`               Search trains

  GET                     `/routes/{id}`          Route geometry and
                                                  stops
  -----------------------------------------------------------------------

`GET /corridors/{id}/map` response:

``` json
{
  "corridor_id": "uuid",
  "name": "Demo Corridor",
  "data_status": "MIXED",
  "attribution": ["© OpenStreetMap contributors"],
  "geojson": {
    "type": "FeatureCollection",
    "features": []
  },
  "stations": [],
  "sections": []
}
```

## 5. Train operations and simulation

  Method   Endpoint                           Purpose
  -------- ---------------------------------- --------------------------------
  GET      `/train-runs?corridor_id=&date=`   List train runs
  GET      `/train-runs/{id}`                 Train run detail
  GET      `/train-runs/{id}/position`        Current simulated position
  GET      `/simulation/state`                Current simulation state
  POST     `/simulation/start`                Start simulation
  POST     `/simulation/pause`                Pause
  POST     `/simulation/reset`                Reset to scenario start
  PATCH    `/simulation/speed`                Change speed multiplier
  POST     `/simulation/seek`                 Seek to a simulation timestamp

WebSocket: - `/api/v1/ws/operations`

Event format:

``` json
{
  "event": "train_positions",
  "simulation_time": "2026-11-20T10:30:00Z",
  "data_status": "SIMULATED",
  "trains": [
    {
      "train_run_id": "uuid",
      "train_number": "DEMO-12001",
      "latitude": 23.25,
      "longitude": 77.41,
      "bearing_deg": 85.0,
      "progress_m": 12000,
      "speed_kmph": 62,
      "next_station_id": "uuid",
      "simulated_delay_minutes": 4
    }
  ]
}
```

Simulation commands must be idempotent where practical. If no active
scenario exists, return a clear 409 error.

## 6. Maintenance

  Method   Endpoint                           Purpose
  -------- ---------------------------------- -------------------
  GET      `/maintenance/tasks`               List/filter tasks
  POST     `/maintenance/tasks`               Create task
  GET      `/maintenance/tasks/{id}`          Task detail
  PATCH    `/maintenance/tasks/{id}`          Update task
  POST     `/maintenance/tasks/{id}/status`   Change status
  GET      `/maintenance/assets`              List assets
  POST     `/maintenance/assets`              Create asset
  GET      `/departments`                     List departments
  GET      `/resources`                       List resources

Task creation request:

``` json
{
  "title": "Demo track inspection",
  "department_code": "ENG",
  "asset_id": "uuid",
  "section_id": "uuid",
  "defect_category": "TRACK_INSPECTION",
  "severity": "HIGH",
  "urgency": "URGENT",
  "estimated_duration_minutes": 120,
  "due_at": "2026-11-22T08:00:00Z",
  "required_skills": ["TRACK_INSPECTION"],
  "required_equipment": ["INSPECTION_KIT"],
  "data_source_type": "MANUAL_DEMO"
}
```

## 7. AI prioritisation

  Method   Endpoint                               Purpose
  -------- -------------------------------------- -----------------------------------
  POST     `/ai/prioritisation/run`               Score selected/all eligible tasks
  GET      `/ai/prioritisation/results`           List scores
  GET      `/ai/prioritisation/tasks/{task_id}`   Latest task explanation
  GET      `/ai/models`                           Model metadata and versions

Response:

``` json
{
  "task_id": "uuid",
  "score": 86.5,
  "priority_band": "CRITICAL",
  "model_type": "RULE_BASED",
  "model_version": "priority-rules-v1",
  "explanation": [
    {"factor": "severity", "contribution": 30, "reason": "High severity"},
    {"factor": "asset_criticality", "contribution": 25, "reason": "Critical asset"}
  ],
  "data_status": "SIMULATED"
}
```

## 8. Scheduling and conflicts

  -------------------------------------------------------------------------------------
  Method                  Endpoint                              Purpose
  ----------------------- ------------------------------------- -----------------------
  POST                    `/scheduling/runs`                    Create optimisation run

  POST                    `/scheduling/runs/baseline`           Create naive baseline

  GET                     `/scheduling/runs`                    List schedule runs

  GET                     `/scheduling/runs/{id}`               Run details

  GET                     `/scheduling/runs/{id}/timeline`      Stored timeline inputs

  GET                     `/scheduling/runs/{id}/assignments`   Assignments

  GET                     `/scheduling/runs/{id}/conflicts`     Conflicts

  GET                     `/scheduling/runs/{id}/unassigned`    Unassigned tasks

  POST                    `/scheduling/runs/{id}/validate`      Revalidate schedule

  POST                    `/scheduling/runs/{id}/what-if`       Create scenario copy
                                                                and re-optimise

  GET                     `/scheduling/runs/{id}/compare/{other_id}` Compare runs

  GET                     `/scheduling/runs/{id}/metrics`       Stored-run metrics

  POST                    `/scheduling/runs/{id}/save-draft`    Save draft
  -------------------------------------------------------------------------------------

Optimisation request:

``` json
{
  "corridor_id": "uuid",
  "planning_start_at": "2026-11-21T00:00:00Z",
  "planning_end_at": "2026-11-22T00:00:00Z",
  "task_ids": [],
  "time_limit_seconds": 8,
  "objective_weights": {
    "priority": 100,
    "disruption": 30,
    "block_fragmentation": 15,
    "overdue_bonus": 10,
    "critical_bonus": 10
  },
  "scenario_id": "uuid",
  "planning_horizon": "DAY"
}
```

`planning_horizon` is optional and defaults to `DAY`; supported values are
`DAY`, `WEEK`, and `MONTH`. Omitted overdue/critical bonuses use the configured
defaults; explicit zero is valid. Each bonus must be a non-negative integer no
greater than the priority weight. The requested time limit is capped by
`SCHEDULER_MAX_TIME_LIMIT_SECONDS`.

Response:

``` json
{
  "schedule_run_id": "uuid",
  "status": "FEASIBLE",
  "solver_status": "FEASIBLE",
  "solve_time_ms": 1240,
  "total_time_ms": 1475,
  "scheduled_task_count": 12,
  "unassigned_task_count": 2,
  "validation": {
    "is_valid": true,
    "hard_constraint_violations": 0,
    "warnings": []
  },
  "validation_status": "VALID",
  "review_status": "NONE",
  "data_status": "MIXED",
  "data_source_type": "MIXED",
  "demo_disclaimer": "Proposed demo schedule — requires authorised operational review."
}
```

Never return `OPTIMAL` unless the solver actually reports optimal.
`FEASIBLE` means a valid solution was found but optimality was not
proven.

`GET /scheduling/runs/{id}/timeline` reads the run's immutable `input_snapshot`
and performs no database writes or timeline recalculation. It returns the run
ID, planning start/end and `DAY`/`WEEK`/`MONTH` horizon, the snapshot creation
time, ordered section IDs/codes/names, stored candidate windows (with the same
`window_id` used by assignments and blocks), and per-section train occupancy.
The assignment list exposes that same `window_id` alongside its persisted
`block_id`; each proposed block is created for one used candidate window.
Occupancy includes `train_run_id`, `train_number`, raw start/end, buffered
start/end, and `high_impact`. `high_impact=true` is a SIMULATED prioritisation
proxy for `EXPRESS` or `GOODS` train types; it is not operational severity or
a safety assessment. Timeline data is labelled `SIMULATED`; candidate windows
are `DERIVED` and occupancy is `SIMULATED/DERIVED`.

Optional `from` and `to` ISO-8601 query parameters must be timezone-aware,
ordered, and within the stored planning range. Returned windows and occupancy
are limited to intervals intersecting that half-open range. MONTH responses
are limited to 2 MiB; request a smaller `from`/`to` range when exceeded. The
endpoint is available to all authenticated roles.

Response shape:

```json
{
  "schedule_run_id": "uuid",
  "planning_start_at": "2026-11-21T00:00:00Z",
  "planning_end_at": "2026-11-22T00:00:00Z",
  "planning_horizon": "DAY",
  "snapshot_created_at": "2026-11-20T12:00:00Z",
  "from_at": "2026-11-21T00:00:00Z",
  "to_at": "2026-11-22T00:00:00Z",
  "sections": [{"id": "uuid", "code": "SEC-01", "name": "Demopur — Synthabad", "display_order": 0}],
  "candidate_windows": [{"window_id": "window-id", "section_id": "uuid", "starts_at": "2026-11-21T00:00:00Z", "ends_at": "2026-11-21T01:00:00Z", "disruption_cost": 0, "nearby_high_impact_train_ids": []}],
  "occupancies": [{"section_id": "uuid", "train_run_id": "uuid", "train_number": "DEMO-12001", "raw_starts_at": "2026-11-21T01:00:00Z", "raw_ends_at": "2026-11-21T01:30:00Z", "buffered_starts_at": "2026-11-21T00:55:00Z", "buffered_ends_at": "2026-11-21T01:35:00Z", "high_impact": true}],
  "priorities": {},
  "high_impact_definition": "SIMULATED proxy definition",
  "data_status": "SIMULATED",
  "provenance": {"candidate_windows": "DERIVED", "occupancies": "SIMULATED/DERIVED"}
}
```

The naive baseline uses `solver_name=MANUAL_BASELINE_GREEDY`,
`data_source_type=DERIVED`, and the label `naive baseline`; it is a
deterministic first-fit evaluation baseline, not a real planner's schedule.
The what-if request contains a non-empty `changes` list. Each change has a
`kind` of `TRAIN_DELAY_ADJUSTMENT`, `TASK_DURATION_CHANGE`,
`RESOURCE_UNAVAILABLE`, `WINDOW_CLOSED`, or `TASK_PRIORITY_CHANGE`, with the
fields specified by that kind. Intervals use timezone-aware `from` and `to`
values, are half-open, and must be within the stored planning horizon.
The service validates IDs against the baseline's stored snapshot, copies that
snapshot, and does not reload mutable source rows. `change_penalty` is
optional; omission uses 10,000, explicit zero disables it, and values above
1,000,000 are rejected. The response explains that this integer stability
term can prefer a minimally changed schedule over a higher raw objective.
The baseline remains unchanged, including when its review state is APPROVED.

`total_time_ms` is server-side run handling through core run commit and response
assembly; it excludes network transit and the separate timing-metadata write.
`solve_time_ms` counts CP-SAT `Solve()` calls only. Stage timings are stored in
the run configuration.

Run comparison returns newly scheduled/unassigned tasks, moves, resource
changes, conflict and objective deltas, both statuses, and flags for differing
seed, objective weights, or horizon. Different corridors return 409.
`GET /scheduling/runs/{id}/metrics` computes evaluation metrics from the
stored snapshot and persisted run rows, including the D-08 asset availability
KPI and secondary asset-health snapshot. These are SIMULATED/DERIVED planning
metrics, not operational performance or authority.

## 9. Approvals and reports

  Method   Endpoint                           Purpose
  -------- ---------------------------------- -----------------
  POST     `/approvals`                       Submit decision
  GET      `/approvals?status=`               Review queue
  GET      `/approvals/{id}`                  Approval detail
  GET      `/reports/summary`                 Analytics
  GET      `/reports/schedule/{run_id}.csv`   CSV export
  GET      `/audit-logs`                      Audit history

Approval request:

``` json
{
  "schedule_run_id": "uuid",
  "decision": "APPROVED",
  "comment": "Reviewed for academic demonstration."
}
```

The API must include a response field or UI copy clarifying that this is
a demo approval, not a railway operational authorisation.

## 10. Pagination and filtering

List endpoints should support: - `page` - `page_size` (maximum 100) -
`search` - relevant filters such as `status`, `department_id`,
`corridor_id`, `priority_band`

## 11. API implementation rules

-   Validate UUIDs and enum values.
-   Validate time ranges.
-   Prevent negative duration and impossible speed values.
-   Add request IDs to logs.
-   Use response schemas.
-   Do not leak stack traces.
-   Add OpenAPI descriptions and examples.
-   Add tests for success, validation failure, unauthorised access and
    missing records.
