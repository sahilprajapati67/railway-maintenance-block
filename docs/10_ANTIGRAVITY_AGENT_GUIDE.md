# 10 --- Antigravity Coding Agent Guide

## 1. Role

You are the senior full-stack engineer implementing RailSync, an
academic AI-powered railway maintenance planning and block-scheduling
decision-support prototype.

Follow the product and technical documents in `/docs`. Treat them as the
source of truth. Do not silently change architecture, scope, API
contracts, data provenance or safety boundaries.

## 2. Non-negotiable project rules

1.  Build a real working application, not a static UI mockup.
2.  Frontend must call the FastAPI backend; do not keep the primary
    business data only in browser arrays.
3.  Use PostgreSQL and migrations.
4.  Use Python for backend, ML and OR-Tools optimisation.
5.  Use React + Vite + JavaScript + Tailwind for frontend.
6.  Use React Leaflet for the map.
7.  Train markers must move along route geometry, never randomly or in
    straight lines between unrelated coordinates.
8.  Show `SIMULATED` for generated train positions and generated
    operations.
9.  Use public data only where the source, age and licence are verified.
10. Do not claim access to private railway systems or live Indian
    Railways tracking.
11. Do not claim the optimiser grants real block permission or certifies
    safety.
12. Never let an LLM replace deterministic constraints, validation or
    human review.
13. Keep components modular and files reasonably sized.
14. Add tests for core business logic.
15. Do not mark a milestone complete unless its acceptance criteria
    pass.

## 3. First response expected from the agent

Before writing application code: - Read all docs. - Summarise
architecture. - Identify missing/ambiguous requirements. - Propose
repository tree. - List environment prerequisites. - List implementation
milestones. - Identify external data dependencies and fallback data. -
Do not invent live railway APIs. - Wait for user confirmation before
making large structural changes.

## 4. Prompt workflow

Use one prompt per milestone. At the end of each milestone, ask the
agent to: - Summarise files created/changed. - Explain architecture
decisions. - List commands run. - Report test results honestly. - List
known limitations. - Identify the next milestone. - Avoid modifying
unrelated files.

### Prompt 1 --- Scaffold only

Read `README.md`, `docs/01_PRD.md`, `docs/02_TRD.md`,
`docs/03_SYSTEM_ARCHITECTURE.md` and this guide.

Create only the repository scaffold, frontend Vite React JavaScript app,
FastAPI app, Docker Compose PostgreSQL, environment templates, lint/test
setup and health endpoint. Do not implement all features yet. Ensure
frontend and backend start successfully. Report exact commands and test
results.

### Prompt 2 --- Database and seed data

Read `docs/05_DATABASE_SCHEMA.md` and
`docs/08_DATA_SOURCES_AND_SIMULATION.md`.

Implement SQLAlchemy models, Alembic migrations, repositories, seed
scripts and demo data for a small corridor. Use clearly labelled
simulated operational data. Include source manifest for any public data.
Add tests. Do not build the dashboard yet.

### Prompt 3 --- Railway map and moving trains

Read `docs/04_UI_UX_DESIGN_SPEC.md`,
`docs/08_DATA_SOURCES_AND_SIMULATION.md` and map requirements in
`docs/02_TRD.md`.

Implement the Live Operations map: - React Leaflet. - local GeoJSON
track geometry. - station markers. - route-aware train movement. -
backend deterministic simulation. - WebSocket snapshots. -
play/pause/reset/speed controls. - train inspector. - attribution and
`SIMULATED` badges. Test that train positions remain on the route
geometry. If real geometry is unavailable, use a clearly labelled
synthetic corridor rather than inventing official track geometry.

### Prompt 4 --- Maintenance module

Implement maintenance task CRUD, assets, departments, resources,
validation, filters, task detail view and audit logging. Follow the
database and API docs. Add tests.

### Prompt 5 --- AI prioritisation

Read `docs/07_AI_ML_AND_OPTIMISATION.md`.

Implement weighted rule-based priority first with factor-level
explanations and versioning. Then add an optional sklearn pipeline
trained on clearly synthetic labels. Evaluate with appropriate metrics.
Never describe synthetic-label metrics as real-world performance. Add
tests.

### Prompt 6 --- Scheduling engine

Implement candidate windows, train occupancy intervals, resource
constraints, OR-Tools CP-SAT scheduling, solver statuses, unassigned
reasons and independent schedule validation. Persist schedule runs and
assignments. Add normal, train-disruption and resource-shortage tests.
Do not invent official railway operating rules.

### Prompt 7 --- Scheduling UI

Implement Gantt/timeline, train occupancy, maintenance blocks,
department filters, unassigned tasks, conflict explanations, baseline
comparison, draft saving and what-if scenario. Connect to backend APIs.

### Prompt 8 --- Approvals, reports and final QA

Implement reviewer workflow, audit history, dashboard KPIs, CSV export,
responsive polish, loading/error/empty states and end-to-end tests.
Verify all acceptance criteria in PRD.

## 5. Map implementation details

The map is the signature UI: - Render route GeoJSON as polylines. -
Render stations from station coordinates. - Render trains from route
progress. - Use geodesic segment lengths and cumulative distance. - Find
the current route segment from progress metres. - Interpolate marker
position between that segment's endpoints. - Derive bearing from the
segment. - Update only train marker layers at animation frequency. -
Keep map geometry static unless corridor changes. - On WebSocket loss,
show stale status and reconnect with backoff. - Do not show a train
marker if route geometry is missing. - Add selected-train route
highlight. - Add maintenance/track status layers and legend. - Include
map attribution and a local fallback.

## 6. Scheduling implementation details

Separate these modules: - `candidate_window_service.py` -
`traffic_occupancy_service.py` - `resource_availability_service.py` -
`ortools_scheduler.py` - `schedule_validator.py` -
`conflict_explainer.py`

Do not put all logic in one endpoint or one class. CP-SAT must return a
real solver status. Validate the solution independently before
persisting it as a valid proposal.

## 7. Code quality rules

-   Type hints for Python functions.
-   Pydantic schemas for API contracts.
-   No business logic inside FastAPI route functions.
-   No database queries directly inside React components.
-   Shared API client and query hooks.
-   Reusable UI components.
-   No placeholder buttons.
-   No fake "success" messages before API success.
-   No swallowed exceptions.
-   No hardcoded secrets.
-   No random train positions.
-   No frontend-only fake schedule generation.
-   Use deterministic fixtures in tests.

## 8. Final agent report template

At the end of each task, report:

### Completed

-   ...

### Files changed

-   ...

### Database/API changes

-   ...

### Tests and commands

-   ...

### Actual test results

-   ...

### Known limitations

-   ...

### Next recommended task

-   ...

Do not claim tests passed if they were not run.
