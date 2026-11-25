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

JSON success and error responses include `Content-Type: application/json;
charset=utf-8`. Other response types retain their appropriate media type.

## 2. Health and authentication

  Method   Endpoint        Purpose
  -------- --------------- -----------------------
  GET      `/health`       Liveness
  GET      `/ready`        Database/readiness
  POST     `/auth/login`   Login and issue token
  GET      `/auth/me`      Current user

  `GET /ready` returns 503 with error code `DATABASE_MIGRATIONS_PENDING` when
  the current database Alembic revision set differs from the repository heads.
  The response includes the current and expected revision IDs. Readiness never
  upgrades a database automatically.

## 2.1 Settings and admin user management

  Method   Endpoint                            Access       Purpose
  -------- ----------------------------------- ------------ --------------------------------
  GET      `/settings/system`                  Authenticated Read-only environment and defaults
  GET      `/admin/users?page=&page_size=`     ADMIN        Paginated user list
  POST     `/admin/users`                      ADMIN        Create a user
  PATCH    `/admin/users/{user_id}/status`      ADMIN        Activate or deactivate a user

`GET /settings/system` returns the app version and environment, API/database
status, readiness status, current and expected migration heads, connector backend, and the
read-only scheduler defaults. Scheduler defaults include the default and cap
for time limit, train-occupancy safety buffer and minimum window, default
objective weights and bonuses, and configured thresholds. It never returns
secrets. `migration_state` is `CURRENT` or `PENDING`; this endpoint does not
apply migrations.

`GET /admin/users` returns `id`, `email`, `full_name`, `role`,
`department_id`, `department_name`, and `is_active`. Passwords and password
hashes are never returned.

`POST /admin/users` accepts `email`, optional `full_name`, `role`,
optional `department_id`, and `password`. Roles are `ADMIN`, `PLANNER`,
`DEPARTMENT_COORDINATOR`, and `REVIEWER`. Passwords must contain at least 12
characters, including an uppercase letter, a lowercase letter, and a digit,
and must not exceed 72 UTF-8 bytes (the bcrypt input limit).
Emails are trimmed and lower-cased. The server hashes passwords before
storage and never includes credentials in audit data or responses. User
creation is audit-logged. Duplicate email returns 409; invalid fields or a
nonexistent department return 422.

`PATCH /admin/users/{user_id}/status` accepts `{"is_active":true|false}`.
Real status changes and their audit rows are atomic. Repeating the current
state returns the unchanged user without another audit row. Self-deactivation
and deactivation of the last active ADMIN return 409; an unknown user returns
404. These account-management endpoints do not alter user roles or passwords.

## 3. Dashboard

    Method   Endpoint                                          Purpose
    -------- ------------------------------------------------- -------------------------------
    GET      `/dashboard/summary?corridor_id=&date=`           SIMULATED/DERIVED KPI summary
    GET      `/dashboard/alerts?corridor_id=&status=&severity=&category=` Paginated alert list
    PATCH    `/dashboard/alerts/{id}`                          Acknowledge or resolve an alert
    POST     `/dashboard/alerts/evaluate`                      Evaluate one/latest run on demand
    GET      `/dashboard/activity`                             Recent readable audit activity

  Dashboard summary reports trains in corridor, open and critical tasks, latest
  valid run, schedule counts, average section block utilisation, open conflicts
  and alerts, and on-time performance. Open conflicts are scoped to the latest
  valid run (zero when no valid run exists); open alerts count all open alert
  records in the corridor. The dashboard identifies alert records tied to a
  run other than the latest valid run as stale, and breaks open alerts down by
  category. On-time performance is the share of
  `RUNNING` train runs whose simulated delay is at most five minutes by default;
  the threshold is configurable with
  `DASHBOARD_ON_TIME_DELAY_THRESHOLD_MINUTES`. The response marks each data
  group as SIMULATED or DERIVED. It never represents live railway conditions.

  Alert categories are `TRAIN_DELAY_BLOCK_IMPACT`, `RESOURCE_SHORTAGE`,
  `OVERDUE_CRITICAL_TASK`, `BLOCK_CONFLICT`, `LOW_UTILISATION`, and
  `SOLVER_INFEASIBLE`. Low utilisation is strictly below
  `ALERT_LOW_UTILISATION_THRESHOLD_PCT` (default 40%). Overdue evaluation uses
  the scenario simulation timestamp. Alerts are deduplicated by a stable
  category/entity/corridor-date key; each alert has status `OPEN`,
  `ACKNOWLEDGED`, or `RESOLVED` and source `SIMULATED` or `DERIVED`. Messages
  describe simulated or derived demo outcomes and imply no real hazard. New
  alerts are pushed as authenticated `alert` events on `/api/v1/ws/operations`;
  clients re-fetch to see status changes.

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
  GET      `/simulation/scenarios`             List SIMULATED scenario packs
  POST     `/simulation/scenarios/{id}/activate` Activate a pack (PLANNER/ADMIN)

`GET /data/sources` returns the checked-in `data/source_manifest.json` dataset
metadata, per-table provenance counts, simulated connector versions, map
attribution, and the configured simulation time scale. It is read-only and
available to authenticated users. Missing source dates and URLs are returned
as null; they must not be inferred. `GET /simulation/scenarios` is also
available to authenticated users. Scenario activation is restricted to
PLANNER/ADMIN and returns the resulting SIMULATED state.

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
  "rule_reference": null,
  "notices": [],
  "data_status": "SIMULATED"
}
```

`model_type` identifies the scorer that produced `score` and
`priority_band`. For `RULE_BASED`, `explanation` contains the capped,
unscaled rule contributions. For `ML`, `score` is the model's expected
priority value on a 0–100 scale: the sum of each class probability times its
documented representative value (LOW 12.5, MEDIUM 37, HIGH 62, CRITICAL
87.5); `priority_band` is the predicted class. ML `explanation` is empty.
Its separate `rule_reference` contains the unscaled rule score, band and
factors, labelled `Rule-based reference score`. `notices` carries synthetic
training disclosures separately from factors. Legacy ML results without a
stored rule reference do not present their historical scaled factors as rule
explanations.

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

  PATCH                   `/scheduling/conflicts/{conflict_id}` Update conflict triage status

  GET                     `/scheduling/runs/{id}/unassigned`    Unassigned tasks

  POST                    `/scheduling/runs/{id}/validate`      Revalidate schedule

  POST                    `/scheduling/runs/{id}/what-if`       Create scenario copy
                                                                and re-optimise

  GET                     `/scheduling/runs/{id}/compare/{other_id}` Compare runs

  GET                     `/scheduling/runs/{id}/metrics`       Stored-run metrics

  POST                    `/scheduling/runs/{id}/save-draft`    Save draft
  -------------------------------------------------------------------------------------

`GET /scheduling/runs/{id}/conflicts` accepts optional exact-match `category`,
`severity`, and `status` filters. Conflict responses include `status_comment`,
`status_updated_by`, `status_updated_at`, and `triage_only: true`.

`PATCH /scheduling/conflicts/{conflict_id}` is available only to PLANNER and
ADMIN. Its body is `{"status":"OPEN|RESOLVED|DISMISSED","comment":"optional"}`.
The comment is trimmed, limited to 1000 characters, and required to be
non-blank for `DISMISSED`. Repeating the current status is a 200 no-op and
does not write an audit row. Changes on an APPROVED run return 409. A hard
validator violation (`severity=CRITICAL` except `UNASSIGNED_TASK`) cannot be
dismissed and returns 409; warning and unassigned-reason conflicts may be
dismissed. Each real change is audit-logged in the same transaction with
before/after status and comment.

Conflict status is triage metadata only. It never changes the run's solver
status, `validation_status`, or `review_status`; the update response includes
`triage_only: true`. Revalidation preserves triage metadata when the generated
conflict matches on conflict type, reason code, category, sorted task IDs,
sorted train-run IDs, and section ID. Conflicts not present in the new
validation result are replaced as usual.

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
`DAY`, `WEEK`, and `MONTH`. `time_limit_seconds` is optional and defaults to
8 seconds; the server caps it at 30 seconds. The Block Scheduling UI requests
15 seconds by default and allows the planner to edit that value up to the
server cap. A short limit can return a valid `FEASIBLE` schedule without
proving optimality; a longer limit may allow the solver to prove `OPTIMAL`.
Omitted overdue/critical bonuses use the configured defaults; explicit zero
is valid. Each bonus must be a non-negative integer no greater than the
priority weight.

The run record and response keep `solve_time_ms` (solver time only) separate
from `total_time_ms` (end-to-end run handling). Run `configuration.timings_ms`
contains non-solver stage timings, including `addability_checks_ms`,
`conflict_explanation_ms`, and `conflict_persistence_ms`. Each unassigned-task
addability check is capped at 50 ms; an indeterminate check remains `UNKNOWN`.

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

  Method   Endpoint                                     Purpose
  -------- -------------------------------------------- ----------------------------
  POST     `/scheduling/runs/{id}/submit`               Submit valid draft for review
  POST     `/approvals`                                 Record reviewer decision
  GET      `/approvals?status=&page=&page_size=`        Paginated review queue
  GET      `/approvals/{id}`                            Approval detail
  GET      `/scheduling/runs/{id}/approvals`            Run approval history
  GET      `/reports/summary`                           Derived analytics
  GET      `/reports/schedule/{run_id}.csv`             Safe CSV export
  GET      `/audit-logs`                                Filtered audit history

Submission is restricted to PLANNER/ADMIN and requires an OPTIMAL/FEASIBLE,
VALID run in DRAFT review state. Review decisions are restricted to REVIEWER
or ADMIN, require a SUBMITTED run, and require a non-empty comment for
REJECTED or CHANGES_REQUESTED. Approval independently revalidates the stored
snapshot and returns 409 if it is no longer valid. A submitter cannot approve
their own submission (403). APPROVED updates the run and its blocks to
APPROVED_DEMO/APPROVED in one transaction; task statuses do not change.
Every decision response carries
`Demo approval only — not a railway operational authorisation. Requires authorised operational review.`
Queue reads,
detail reads, and per-run history are available to every authenticated role.

`GET /reports/summary` returns task counts by department/priority band,
completed and overdue counts (overdue as of the simulation date), section
block utilisation, latest valid-run scheduled/unassigned counts, conflict
counts, a baseline/optimised disruption-proxy pair when matching runs exist,
and D-08 asset availability/health metrics. Asset availability is read from
the existing schedule metrics calculation, not recalculated by the report.

The CSV header includes task code, section, department, UTC and
Asia/Kolkata start/end, resources, assignment/run/validation statuses, and a
disclaimer column. Every data row states
`SIMULATED — demo schedule, requires authorised operational review`. Cells
starting with `=`, `+`, `-`, or `@` (including after leading whitespace) are
prefixed with an apostrophe. Failed or invalid runs are labelled
`NOT_VALID`/`NO_ASSIGNMENTS`; they are not exported as valid plans. CSV access
is PLANNER/ADMIN/REVIEWER. Audit logs are ADMIN/PLANNER only and accept
`entity_type`, `entity_id`, `page`, and `page_size` filters.

Approval request:

``` json
{
  "schedule_run_id": "uuid",
  "decision": "APPROVED",
  "comment": "Reviewed for academic demonstration."
}
```

The submit and decision responses include the demo approval disclaimer; this
workflow is not a railway operational authorisation.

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
