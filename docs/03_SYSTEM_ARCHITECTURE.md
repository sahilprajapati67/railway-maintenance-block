# 03 --- System Architecture

## 1. Architecture style

Use a modular monolith for the minor project. Do not introduce
microservices, Kafka, Kubernetes or distributed infrastructure unless a
real requirement emerges.

The system has: 1. React single-page application. 2. FastAPI
application. 3. PostgreSQL database. 4. ML inference service/module
inside backend. 5. Scheduling optimisation module inside backend. 6.
Train simulation module inside backend. 7. Optional external/public data
ingestion scripts.

## 2. High-level architecture

``` mermaid
flowchart TB
    U[Planner / Coordinator / Reviewer]
    FE[React + Vite + Tailwind]
    MAP[Leaflet Railway Map + Train Animation]
    API[FastAPI REST API]
    WS[FastAPI WebSocket]
    AUTH[Auth + RBAC]
    SVC[Application Services]
    DB[(PostgreSQL)]
    ML[Priority / Delay ML Pipeline]
    OPT[OR-Tools CP-SAT Scheduler]
    VAL[Schedule Validator + Conflict Explainer]
    SIM[Deterministic Train Simulation]
    DATA[Public Data Import + Demo Seed Generator]

    U --> FE
    FE --> MAP
    FE --> API
    FE <--> WS
    API --> AUTH
    API --> SVC
    SVC <--> DB
    SVC --> ML
    SVC --> OPT
    OPT --> VAL
    SVC --> SIM
    DATA --> DB
    WS <--> SIM
    SIM <--> DB
```

## 3. Main backend modules

### 3.1 Identity and access

Authentication, roles, user profile and permissions.

### 3.2 Reference data

Stations, corridors, railway sections, track geometry, trains, route
definitions and departments.

### 3.3 Maintenance management

Assets, maintenance requests, task status, work duration, skill
requirements and resources.

### 3.4 Traffic and simulation

Timetable import, train route sequence, simulation clock, train progress
and movement snapshots.

### 3.5 AI prioritisation

Feature generation, score/model inference, priority band and
explanation.

### 3.6 Scheduling

Candidate block generation, CP-SAT model creation, solver run, schedule
persistence and schedule versioning.

### 3.7 Conflict management

Independent feasibility validation, conflict classification, severity
and remediation explanation.

### 3.8 Approvals and audit

Draft submission, review, approve/reject, comments and immutable audit
events.

### 3.9 Analytics and reporting

KPI aggregates, utilisation, completion, unassigned work and CSV export.

## 4. Data flow

### Data ingestion

1.  Load a public timetable/reference dataset or prepared sample.
2.  Validate column names, station codes, times and coordinates.
3.  Map imported records to canonical internal IDs.
4.  Record source, source URL, licence, retrieval date and dataset
    version.
5.  Load generated maintenance tasks and simulated movement data.
6.  Mark each record with provenance.

### Train map flow

1.  Backend loads route geometry and ordered route edges.
2.  Simulation engine advances train progress according to speed and
    scenario events.
3.  Backend emits train snapshots over WebSocket.
4.  Frontend updates marker positions along local route geometry.
5.  Clicking a marker fetches or displays train detail.

### Schedule flow

1.  Planner requests an optimisation run.
2.  Service loads eligible tasks, traffic windows, blocks and resource
    calendars.
3.  Priority model supplies task weights.
4.  Scheduler builds CP-SAT variables and constraints.
5.  Solver returns assignments and status.
6.  Independent validator re-checks all hard constraints.
7.  Service persists run, schedule version, assignments, warnings and
    unassigned reasons.
8.  UI displays results for human review.

## 5. Scheduling model concept

For task `i` and candidate block `j`, define binary assignment variable:

`x[i,j] = 1` when task i is assigned to block j; otherwise 0.

For each task: `sum_j x[i,j] <= 1`

For every candidate assignment: - task fits in block duration - block
belongs to the task's section - task does not overlap prohibited train
occupancy - required resources are available - incompatible work does
not overlap

Objective: Maximise weighted scheduled task value minus disruption and
fragmentation penalties.

Do not create one giant model that mixes all unknown railway operational
details. Keep constraints in separately testable functions and label
assumptions.

## 6. Deployment topology

Development: - Docker Compose: PostgreSQL. - Backend: local Uvicorn
process. - Frontend: Vite dev server.

Demo deployment: - Frontend static hosting. - FastAPI hosting. - Managed
PostgreSQL. - Environment-configured map tiles. - Seed/reset command for
demo scenario.

No external dependency should be mandatory for the core demo after seed
data and corridor GeoJSON have been downloaded.

## 7. Failure handling

  -----------------------------------------------------------------------
  Failure                             Expected behaviour
  ----------------------------------- -----------------------------------
  Map tile provider unavailable       Keep local route geometry and
                                      stations visible

  WebSocket disconnected              Show stale/offline badge; reconnect
                                      with backoff

  No route geometry for train         Do not animate; show "route
                                      geometry unavailable"

  Optimiser infeasible                Show infeasible status and explain
                                      violated/unsatisfied requirements
                                      where possible

  Solver time limit                   Show FEASIBLE if solver found a
                                      valid solution; otherwise UNKNOWN

  ML model unavailable                Use documented deterministic
                                      baseline score and label it

  No public timetable data            Use simulated timetable and label
                                      it

  Database unavailable                Show service unavailable; do not
                                      silently use frontend fake data
  -----------------------------------------------------------------------

## 8. Observability

Log: - API request ID and duration. - schedule run ID, solver status and
solve duration. - count of tasks assigned/unassigned. - validation
errors. - simulation start/pause/reset events. - model version and
feature schema version.

Do not log secrets or sensitive information.
