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

  GET                     `/scheduling/runs`                    List schedule runs

  GET                     `/scheduling/runs/{id}`               Run details

  GET                     `/scheduling/runs/{id}/assignments`   Assignments

  GET                     `/scheduling/runs/{id}/conflicts`     Conflicts

  GET                     `/scheduling/runs/{id}/unassigned`    Unassigned tasks

  POST                    `/scheduling/runs/{id}/validate`      Revalidate schedule

  POST                    `/scheduling/runs/{id}/what-if`       Create scenario copy
                                                                and re-optimise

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
    "block_fragmentation": 15
  },
  "scenario_id": "uuid"
}
```

Response:

``` json
{
  "schedule_run_id": "uuid",
  "solver_status": "FEASIBLE",
  "solve_time_ms": 1240,
  "scheduled_task_count": 12,
  "unassigned_task_count": 2,
  "validation": {
    "is_valid": true,
    "hard_constraint_violations": 0,
    "warnings": []
  },
  "data_status": "MIXED"
}
```

Never return `OPTIMAL` unless the solver actually reports optimal.
`FEASIBLE` means a valid solution was found but optimality was not
proven.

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
