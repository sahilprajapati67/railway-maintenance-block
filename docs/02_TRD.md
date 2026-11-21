# 02 --- Technical Requirements Document (TRD)

## 1. Technology decisions

  ---------------------------------------------------------------------------
  Layer                   Technology              Reason
  ----------------------- ----------------------- ---------------------------
  Frontend                React + Vite +          Component-driven SPA and
                          JavaScript              fast development

  Styling                 Tailwind CSS            Consistent responsive
                                                  design system

  Animation               Framer Motion           Panel transitions and
                                                  micro-interactions

  Mapping                 React Leaflet + Leaflet Interactive map, GeoJSON
                                                  layers and markers

  Charts                  Recharts                KPI and analytics
                                                  visualisations

  Timeline                Custom React            Train and maintenance time
                          timeline/Gantt or a     lanes
                          maintained timeline     
                          library                 

  Backend                 Python + FastAPI        Typed REST APIs and OpenAPI
                                                  docs

  Validation              Pydantic                Request/response validation

  ORM                     SQLAlchemy 2.x          Database persistence

  Migrations              Alembic                 Versioned schema changes

  Database                PostgreSQL              Relational data and JSON
                                                  fields where useful

  ML                      scikit-learn, pandas,   Baseline
                          NumPy                   classification/regression
                                                  and preprocessing

  Optimisation            Google OR-Tools CP-SAT  Constraint-based scheduling

  Model persistence       joblib                  Persist trained sklearn
                                                  pipelines

  Tests                   pytest, Vitest, React   Unit, integration and UI
                          Testing Library,        tests
                          Playwright              

  Local environment       Docker Compose          Repeatable
                                                  Postgres/backend/frontend
                                                  setup
  ---------------------------------------------------------------------------

Use compatible stable versions and pin them in lockfiles/requirements.
Do not blindly upgrade major versions during implementation.

## 2. Repository structure

``` text
railsync/
├── README.md
├── .env.example
├── .gitignore
├── docker-compose.yml
├── docs/
│   ├── 01_PRD.md
│   ├── 02_TRD.md
│   ├── 03_SYSTEM_ARCHITECTURE.md
│   ├── 04_UI_UX_DESIGN_SPEC.md
│   ├── 05_DATABASE_SCHEMA.md
│   ├── 06_API_SPECIFICATION.md
│   ├── 07_AI_ML_AND_OPTIMISATION.md
│   ├── 08_DATA_SOURCES_AND_SIMULATION.md
│   ├── 09_IMPLEMENTATION_PLAN.md
│   └── 10_ANTIGRAVITY_AGENT_GUIDE.md
├── backend/
│   ├── app/
│   │   ├── main.py
│   │   ├── core/              # config, security, logging
│   │   ├── api/v1/            # route handlers
│   │   ├── models/            # SQLAlchemy models
│   │   ├── schemas/           # Pydantic schemas
│   │   ├── repositories/      # database access
│   │   ├── services/          # business logic
│   │   ├── simulation/        # deterministic train simulation
│   │   ├── ml/                # feature pipelines and models
│   │   ├── scheduling/        # CP-SAT, validation, conflicts
│   │   └── websocket/         # live simulation events
│   ├── migrations/
│   ├── scripts/
│   ├── tests/
│   ├── requirements.txt
│   └── pyproject.toml
├── frontend/
│   ├── public/
│   │   └── data/              # local demo GeoJSON, attribution
│   ├── src/
│   │   ├── app/
│   │   ├── components/
│   │   ├── features/
│   │   │   ├── dashboard/
│   │   │   ├── map/
│   │   │   ├── trains/
│   │   │   ├── maintenance/
│   │   │   ├── prioritisation/
│   │   │   ├── scheduling/
│   │   │   ├── conflicts/
│   │   │   ├── approvals/
│   │   │   └── reports/
│   │   ├── hooks/
│   │   ├── lib/
│   │   ├── services/
│   │   ├── styles/
│   │   └── test/
│   ├── package.json
│   └── vite.config.js
├── data/
│   ├── raw/                   # do not commit restricted/private data
│   ├── processed/
│   ├── seed/
│   └── models/
└── scripts/
```

## 3. Backend engineering requirements

-   Use `/api/v1` prefix.
-   Keep HTTP routers thin; call service functions.
-   Keep database queries in repositories or a clearly separated
    persistence layer.
-   Use Pydantic request and response schemas; never expose ORM objects
    directly.
-   Use SQLAlchemy sessions with dependency injection.
-   Use UTC for persisted timestamps; render in Asia/Kolkata in the UI.
-   Use UUID primary keys.
-   Use structured logging and request IDs.
-   Return consistent error bodies.
-   Add pagination to list endpoints.
-   Use transactions for schedule creation and approval actions.
-   Keep optimisation in a separate module and run it outside the
    request thread if it becomes slow. For this prototype, a synchronous
    bounded solve is acceptable initially; design an interface that can
    later use a background job.
-   Add health and readiness endpoints.

## 4. Frontend engineering requirements

-   Use React Router for page navigation.
-   Use a central API client with base URL from environment.
-   Use TanStack Query or a similarly maintained data-fetching/cache
    library.
-   Keep map rendering isolated from general dashboard state.
-   Avoid re-rendering the entire map on every simulation tick.
-   Use a single simulation clock/store and update only train layers.
-   Use Leaflet GeoJSON for railway geometries.
-   Use stable IDs for markers and list rows.
-   Build reusable status badges, data provenance badges, cards, tables,
    filters, drawers and modals.
-   Provide loading, empty, error and offline states.
-   Never hardcode API response data in production components; seed the
    backend instead.
-   Demo mode may use backend seed data, not frontend-only fake state.

## 5. Map and moving-train technical requirements

### Geometry

Store railway corridor geometry as GeoJSON `LineString` or
`MultiLineString` with WGS84 coordinates `[longitude, latitude]`. Store
station coordinates as `[longitude, latitude]`.

A track section should reference a geometry feature or an ordered route
edge. Do not assume that a station-to-station straight line is the
actual track.

### Train route representation

A train route is an ordered list of route-edge IDs or a precomputed
ordered coordinate array. Each edge has direction and cumulative length
metadata. For the demo, route progress can be represented as a fraction
from 0 to 1 or distance along route in metres.

### Position interpolation

-   Compute cumulative segment lengths using a geodesic distance
    approximation (e.g. haversine).
-   Given progress distance, find the containing segment.
-   Interpolate latitude/longitude between the segment endpoints.
-   Derive marker bearing from the current segment.
-   Do not linearly interpolate latitude/longitude between station
    centroids if this moves the train off-track.
-   Use `requestAnimationFrame` on the client for smooth rendering
    between server simulation snapshots.
-   Backend emits authoritative simulation snapshots at a modest
    interval (e.g. 1--2 seconds); UI interpolates locally between
    snapshots.
-   Provide a deterministic seed and a reset endpoint for reproducible
    demonstrations.

### Simulation state

A train snapshot should include: `train_id`, `train_number`, `route_id`,
`progress_m`, `current_edge_id`, `latitude`, `longitude`, `bearing_deg`,
`speed_kmph`, `next_station_id`, `simulated_delay_minutes`,
`simulation_time`, `data_status`.

### Tile and map source policy

-   OpenStreetMap standard tiles and OpenRailwayMap tiles have usage and
    attribution requirements. Do not bulk-download tiles or treat
    community servers as guaranteed production infrastructure.
-   Include visible attribution links.
-   For repeatable evaluation, bundle a small, legally reusable GeoJSON
    sample corridor with source and licence metadata.
-   Keep map tile provider configurable through environment settings.
-   If external tiles fail, display local GeoJSON on a neutral
    background.
-   Do not scrape private railway services or undocumented endpoints.

## 6. Scheduling technical requirements

Use OR-Tools CP-SAT for assigning tasks to candidate blocks.

A scheduling request contains: - corridor/section scope - planning
start/end - eligible task IDs - available time windows - train occupancy
windows (simulated/reference) - crew and equipment calendars - task
duration and compatibility - configured safety buffers and demo rules

Hard constraints (prototype rules; must be configurable): - Each
scheduled task is assigned at most once. - Task must fit fully within a
candidate block. - A track section cannot host incompatible simultaneous
tasks. - A task requires its department's eligible crew/equipment. -
Crew/equipment capacity cannot be exceeded. - Task must be on the
correct section/asset. - No overlap with configured train occupancy plus
buffer on the same protected section. - Compatible tasks may share a
block only when their section, time, access and resource constraints
permit. - Unassigned tasks must be returned with reasons where possible.

Objective function (weighted, configurable): 1. Maximise weighted
priority of scheduled tasks. 2. Minimise train disruption / proximity to
high-impact train movements. 3. Minimise total number of separate
blocks. 4. Minimise idle gaps and resource travel/setup overhead if
represented. 5. Prefer overdue/high-criticality work. Use integer
coefficients because CP-SAT uses integer constraints/objectives.
Document scaling and weights.

Important: do not claim these are official Indian Railways operating
rules. They are explicit simplified demo constraints.

## 7. Security and privacy

-   Never commit `.env`, API keys, passwords or private operational
    datasets.
-   Use `.env.example` with placeholders.
-   Hash passwords with a modern password hashing library.
-   Validate all input and enforce role checks server-side.
-   Restrict CORS to configured frontend origin.
-   Rate-limit login and expensive schedule runs if deployed publicly.
-   Keep audit logs for schedule changes and approval actions.
-   No real personal or sensitive railway operational data should be
    placed in the demo dataset.

## 8. Configuration

Example environment variables:

``` env
APP_ENV=development
API_V1_PREFIX=/api/v1
DATABASE_URL=postgresql+psycopg://railsync:railsync_dev@localhost:5432/railsync
SECRET_KEY=replace_me
FRONTEND_ORIGIN=http://localhost:5173
MAP_TILE_URL=
MAP_ATTRIBUTION=
SIMULATION_DEFAULT_SPEED=1
SIMULATION_TICK_SECONDS=2
SCHEDULER_TIME_LIMIT_SECONDS=8
```

Never put actual credentials in source control.

## 9. Quality gates

Before marking a feature complete: - Backend unit tests pass. - Frontend
unit tests pass. - API contract matches `06_API_SPECIFICATION.md`. -
Loading/error/empty states exist. - Responsive layout works at 1440px,
1024px and 390px widths. - No browser console errors. - No critical
accessibility issues. - Simulated data labels and source attribution are
visible.
