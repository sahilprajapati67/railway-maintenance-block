# RailSync --- Project Documentation Pack

**Project:** AI-Powered Railway Maintenance Planning and Block
Scheduling\
**Project type:** Academic minor project / decision-support prototype\
**Data strategy:** Hybrid --- public geographical/timetable reference
data + clearly labelled simulated operational data\
**System status:** Demonstration prototype; not connected to railway
operational control systems.

## What RailSync does

RailSync combines railway network reference data, train
timetable/movement data, maintenance requests, asset information,
departmental resources and operational constraints. It prioritises
maintenance tasks, proposes feasible maintenance blocks, detects
conflicts and presents schedules for human review.

The system is a **decision-support prototype**. It does not issue real
railway block permissions, control trains, interface with
signalling/interlocking, or replace authorised railway personnel.

## Documentation index

  -------------------------------------------------------------------------
  File                                  Purpose
  ------------------------------------- -----------------------------------
  `01_PRD.md`                           Product requirements, users, scope,
                                        user stories and acceptance
                                        criteria

  `02_TRD.md`                           Technical requirements and
                                        technology decisions

  `03_SYSTEM_ARCHITECTURE.md`           Component architecture, data flow
                                        and deployment

  `04_UI_UX_DESIGN_SPEC.md`             Visual system, pages, live map and
                                        interaction design

  `05_DATABASE_SCHEMA.md`               PostgreSQL entities, fields,
                                        relations and indexes

  `06_API_SPECIFICATION.md`             REST API contracts and WebSocket
                                        events

  `07_AI_ML_AND_OPTIMISATION.md`        Priority model, prediction, CP-SAT
                                        scheduling and evaluation

  `08_DATA_SOURCES_AND_SIMULATION.md`   Public data, licensing, ingestion
                                        and simulation rules

  `09_IMPLEMENTATION_PLAN.md`           Milestones, tasks, testing and
                                        delivery sequence

  `10_ANTIGRAVITY_AGENT_GUIDE.md`       Instructions for the coding agent
                                        and prompt workflow
  -------------------------------------------------------------------------

## Recommended build order

1.  Read this README and `01_PRD.md`.
2.  Give Antigravity `10_ANTIGRAVITY_AGENT_GUIDE.md` and `02_TRD.md`.
3.  Ask it to scaffold the repository only; review the structure before
    implementation.
4.  Implement database + seeded simulated data.
5.  Implement map geometry and train simulation before polishing the
    dashboard.
6.  Implement maintenance priority and scheduling as testable backend
    services.
7.  Connect frontend pages to real backend endpoints.
8.  Finish with scenario tests, documentation and demo data reset.

## Core technology

-   Frontend: React + Vite + JavaScript + Tailwind CSS
-   Map: React Leaflet + Leaflet; OpenStreetMap / OpenRailwayMap layers
    where permitted
-   Charts: Recharts
-   Timeline: a Gantt/timeline component or custom SVG/HTML timeline
-   Backend: Python + FastAPI + Pydantic
-   Database: PostgreSQL + SQLAlchemy + Alembic
-   AI/ML: pandas, NumPy, scikit-learn, joblib
-   Scheduling: Google OR-Tools CP-SAT
-   Tests: pytest, Vitest, React Testing Library, Playwright
-   Developer tooling: Git, GitHub, Docker Compose

## Data truth labels

Every imported or generated record must have provenance: -
`PUBLIC_REFERENCE`: sourced from a public dataset or open map. -
`SIMULATED`: generated for this academic prototype. - `MANUAL_DEMO`:
entered by a user for demonstration. - `DERIVED`: calculated from other
records.

The UI must visibly label simulated train positions and simulated
operational status. Do not label simulated train locations as live
Indian Railways tracking.

## Safety and scope boundary

RailSync is not a railway safety system. The optimiser uses simplified,
explicitly documented academic constraints. It must never claim that a
generated block is safe or authorised. Use wording such as **"Proposed
demo schedule --- requires authorised operational review."**
