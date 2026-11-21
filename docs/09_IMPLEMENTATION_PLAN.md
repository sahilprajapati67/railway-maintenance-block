# 09 --- Implementation Plan and Delivery Checklist

## 1. Delivery strategy

Build a working vertical slice first, then expand. Do not ask the coding
agent to generate the entire application in one enormous prompt. Use
small milestones with acceptance checks and Git commits.

## 2. Milestones

### Milestone 0 --- Repository and design foundation

-   [ ] Create repository structure.
-   [ ] Add documentation.
-   [ ] Configure frontend and backend environments.
-   [ ] Add Docker Compose for PostgreSQL.
-   [ ] Add `.env.example` and `.gitignore`.
-   [ ] Add linting and test commands.
-   [ ] Add README setup instructions.

**Exit criteria:** frontend, backend and database start locally; health
endpoint works.

### Milestone 1 --- Database and seeded domain data

-   [ ] SQLAlchemy models.
-   [ ] Alembic initial migration.
-   [ ] Seed departments and demo users.
-   [ ] Seed stations, corridor, sections and route geometry.
-   [ ] Seed trains, routes and train runs.
-   [ ] Seed assets, resources and maintenance tasks.
-   [ ] Add provenance fields to all applicable entities.
-   [ ] Add seed/reset scripts.

**Exit criteria:** API can list seeded corridors, stations, trains and
maintenance tasks.

### Milestone 2 --- Railway map and train simulation

-   [ ] Load local GeoJSON corridor.
-   [ ] Render railway track geometry.
-   [ ] Render station markers.
-   [ ] Implement route progress calculation.
-   [ ] Implement train position interpolation.
-   [ ] Implement backend simulation clock.
-   [ ] Implement WebSocket train snapshot stream.
-   [ ] Add play/pause/reset/speed controls.
-   [ ] Add train inspector panel.
-   [ ] Add offline fallback and map attribution.

**Exit criteria:** at least three train markers move along their route
geometry; positions stay on the line; simulation controls work.

### Milestone 3 --- Maintenance management

-   [ ] Maintenance task list, search and filters.
-   [ ] Create/edit task form.
-   [ ] Asset and department selectors.
-   [ ] Task detail drawer.
-   [ ] Status transitions.
-   [ ] Backend validation and audit events.

**Exit criteria:** users can create tasks for Engineering, Traction and
S&T and see them persisted after refresh.

### Milestone 4 --- AI priority

-   [ ] Feature extraction.
-   [ ] Weighted rule-based scoring.
-   [ ] Priority band mapping.
-   [ ] Factor-level explanation.
-   [ ] Store score and model version.
-   [ ] Synthetic labelled dataset generator.
-   [ ] Optional sklearn baseline model.
-   [ ] Evaluation report and model metadata.

**Exit criteria:** every scored task has a reproducible score and
explanation. ML output is clearly distinguished from rule-based output.

### Milestone 5 --- Block scheduling engine

-   [ ] Candidate maintenance window generation.
-   [ ] Train occupancy window generation.
-   [ ] Resource availability checks.
-   [ ] CP-SAT task/block assignment model.
-   [ ] Objective function.
-   [ ] Solver status handling.
-   [ ] Independent schedule validator.
-   [ ] Unassigned reason reporting.
-   [ ] Persist schedule runs and assignments.

**Exit criteria:** normal scenario returns a valid schedule;
disruption/resource shortage scenarios produce explainable changes or
unassigned tasks.

### Milestone 6 --- Scheduling UI and conflicts

-   [ ] Gantt/timeline view.
-   [ ] Train occupancy lanes.
-   [ ] Maintenance assignment cards.
-   [ ] Department filters.
-   [ ] Conflict list and detail drawer.
-   [ ] Baseline vs optimised comparison.
-   [ ] Save draft.
-   [ ] What-if scenario UI.

**Exit criteria:** planner can run, inspect, compare and save a proposed
schedule.

### Milestone 7 --- Approval, reports and polish

-   [ ] Review queue.
-   [ ] Approve/reject with comment.
-   [ ] Audit history.
-   [ ] KPI dashboard.
-   [ ] CSV export.
-   [ ] Responsive layout.
-   [ ] Loading/empty/error states.
-   [ ] Accessibility pass.
-   [ ] Demo reset and scripted walkthrough.

**Exit criteria:** complete end-to-end demonstration can be performed
without manual database edits.

## 3. Recommended weekly execution

Use a practical sequence rather than parallelising all modules: - Week
1: repo, architecture, DB and seed. - Week 2: railway map and train
simulation. - Week 3: maintenance management and API integration. - Week
4: priority scoring and model evaluation. - Week 5: CP-SAT scheduling
and validation. - Week 6: Gantt, conflict management and what-if. - Week
7: approval, reports, testing and presentation.

Adjust based on actual available time. Map geometry and scheduling may
take longer than expected.

## 4. Testing strategy

### Backend unit tests

-   priority score bounds and monotonicity
-   overdue factor cap
-   train position interpolation
-   midnight timetable rollover
-   task duration validation
-   resource capacity
-   no-overlap constraints
-   schedule validator
-   solver status mapping
-   provenance requirements

### Backend integration tests

-   create/list/update maintenance task
-   run prioritisation
-   create schedule run
-   fetch assignments/conflicts
-   run what-if without changing baseline
-   approve/reject schedule with audit log

### Frontend tests

-   map renders route and stations
-   selected train opens inspector
-   simulation controls update state
-   data status badge visible
-   task form validation
-   filters work
-   schedule results render assigned/unassigned tasks
-   errors and empty states are understandable

### End-to-end tests

1.  Login as planner.
2.  Open Live Operations.
3.  Start simulation and select a train.
4.  Create a maintenance request.
5.  Run prioritisation.
6.  Generate block schedule.
7.  Inspect conflicts/unassigned work.
8.  Run what-if scenario.
9.  Submit schedule for review.
10. Login as reviewer and record decision.

## 5. Definition of done

A task is done only when: - Code is implemented in the correct module. -
API contract and database migration are updated if needed. - Tests
pass. - UI includes loading/error/empty states. - Simulated data is
labelled. - No secrets are committed. - Documentation is updated. -
Agent reports files changed, commands run and test results. - Changes
are reviewed and committed.

## 6. Final evaluation metrics

Measure from actual test runs: - scheduled task count -
priority-weighted task coverage - unassigned task count - hard
constraint violations (must be zero for valid result) - conflict count
before/after optimisation - number of maintenance blocks - schedule
solve time - train disruption proxy - resource utilisation

Do not claim a percentage improvement unless computed from a documented
baseline and the same scenario inputs.
