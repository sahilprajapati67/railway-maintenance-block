# 05 --- Database Schema

## 1. Database conventions

-   PostgreSQL.
-   UUID primary keys.
-   `created_at` and `updated_at` timestamps in UTC.
-   Use `TIMESTAMPTZ`.
-   Store coordinates in WGS84.
-   Use PostGIS only if spatial queries become necessary; initial demo
    can use GeoJSON stored as JSONB or files with metadata.
-   Use enums or constrained strings for status values.
-   Every externally sourced or generated entity should include
    provenance metadata.

Common provenance fields: - `data_source_type`: `PUBLIC_REFERENCE`,
`SIMULATED`, `MANUAL_DEMO`, `DERIVED`. - `source_name`: dataset/provider
name. - `source_url`: source reference if applicable. -
`source_retrieved_at`: timestamp. - `dataset_version`: optional
identifier.

## 2. Entity relationship overview

``` mermaid
erDiagram
    CORRIDORS ||--o{ RAILWAY_SECTIONS : contains
    STATIONS ||--o{ RAILWAY_SECTIONS : endpoint
    RAILWAY_SECTIONS ||--o{ ASSETS : has
    DEPARTMENTS ||--o{ MAINTENANCE_TASKS : owns
    ASSETS ||--o{ MAINTENANCE_TASKS : concerns
    RAILWAY_SECTIONS ||--o{ MAINTENANCE_TASKS : located_on
    TRAINS ||--o{ TRAIN_RUNS : operates
    ROUTES ||--o{ TRAIN_RUNS : follows
    ROUTES ||--o{ ROUTE_EDGES : contains
    STATIONS ||--o{ ROUTE_STOPS : stop
    ROUTES ||--o{ ROUTE_STOPS : includes
    MAINTENANCE_TASKS ||--o{ PRIORITY_RESULTS : scored
    SCHEDULE_RUNS ||--o{ SCHEDULE_ASSIGNMENTS : contains
    MAINTENANCE_TASKS ||--o{ SCHEDULE_ASSIGNMENTS : assigned
    MAINTENANCE_BLOCKS ||--o{ SCHEDULE_ASSIGNMENTS : uses
    SCHEDULE_RUNS ||--o{ SCHEDULING_CONFLICTS : produces
    USERS ||--o{ APPROVALS : reviews
```

## 3. Core tables

### 3.1 users

-   `id UUID PK`
-   `email VARCHAR(255) UNIQUE NOT NULL`
-   `password_hash TEXT NOT NULL`
-   `full_name VARCHAR(160)`
-   `role VARCHAR(30) NOT NULL` --- `ADMIN`, `PLANNER`,
    `DEPARTMENT_COORDINATOR`, `REVIEWER`
-   `department_id UUID FK NULL`
-   `is_active BOOLEAN DEFAULT TRUE`
-   timestamps

### 3.2 departments

-   `id UUID PK`
-   `code VARCHAR(10) UNIQUE` --- `ENG`, `TRD`, `SNT`
-   `name VARCHAR(120)`
-   `description TEXT`
-   timestamps

### 3.3 stations

-   `id UUID PK`
-   `code VARCHAR(20) UNIQUE`
-   `name VARCHAR(160) NOT NULL`
-   `latitude DOUBLE PRECISION`
-   `longitude DOUBLE PRECISION`
-   `zone_name VARCHAR(100) NULL`
-   `division_name VARCHAR(100) NULL`
-   provenance fields
-   timestamps

### 3.4 corridors

-   `id UUID PK`
-   `code VARCHAR(40) UNIQUE`
-   `name VARCHAR(160)`
-   `description TEXT`
-   `region_label VARCHAR(160)`
-   `is_demo BOOLEAN DEFAULT TRUE`
-   provenance fields
-   timestamps

### 3.5 railway_sections

-   `id UUID PK`
-   `corridor_id UUID FK`
-   `from_station_id UUID FK`
-   `to_station_id UUID FK`
-   `section_code VARCHAR(50)`
-   `distance_km NUMERIC(8,3)`
-   `track_count SMALLINT`
-   `geometry JSONB` --- GeoJSON LineString/MultiLineString, or external
    geometry reference
-   `geometry_source VARCHAR(100)`
-   `status VARCHAR(30)` --- `NORMAL`, `OCCUPIED`, `MAINTENANCE`,
    `RESTRICTED`
-   provenance fields
-   timestamps
-   unique corridor + section_code

### 3.6 assets

-   `id UUID PK`
-   `asset_code VARCHAR(50) UNIQUE`
-   `asset_type VARCHAR(40)` --- `TRACK`, `BRIDGE`, `OHE`, `SIGNAL`,
    `TRACK_CIRCUIT`, `COMMUNICATION`
-   `name VARCHAR(160)`
-   `section_id UUID FK`
-   `station_id UUID FK NULL`
-   `criticality VARCHAR(20)` --- `LOW`, `MEDIUM`, `HIGH`, `CRITICAL`
-   `condition_score NUMERIC(5,2)` nullable (0--100, where higher means
    healthier; define consistently)
-   `last_inspected_at TIMESTAMPTZ NULL`
-   provenance fields
-   timestamps

### 3.7 trains

-   `id UUID PK`
-   `train_number VARCHAR(20) UNIQUE`
-   `train_name VARCHAR(160)`
-   `train_type VARCHAR(40)` --- `EXPRESS`, `PASSENGER`, `SUBURBAN`,
    `GOODS`, `DEMO`
-   `is_simulated BOOLEAN DEFAULT TRUE`
-   provenance fields
-   timestamps

### 3.8 routes

-   `id UUID PK`
-   `code VARCHAR(50) UNIQUE`
-   `name VARCHAR(160)`
-   `corridor_id UUID FK`
-   `geometry JSONB` --- GeoJSON LineString/MultiLineString
-   `total_distance_km NUMERIC(10,3)`
-   provenance fields
-   timestamps

### 3.9 route_edges

-   `id UUID PK`
-   `route_id UUID FK`
-   `sequence_no INTEGER`
-   `section_id UUID FK NULL`
-   `from_station_id UUID FK NULL`
-   `to_station_id UUID FK NULL`
-   `geometry JSONB` --- ordered coordinates for the edge
-   `length_m NUMERIC(12,2)`
-   `direction VARCHAR(10)` --- `UP`, `DOWN`, `BOTH`, `NA`
-   unique route + sequence_no

### 3.10 route_stops

-   `id UUID PK`
-   `route_id UUID FK`
-   `station_id UUID FK`
-   `sequence_no INTEGER`
-   `arrival_offset_minutes INTEGER NULL`
-   `departure_offset_minutes INTEGER NULL`
-   `distance_from_origin_km NUMERIC(10,3) NULL`
-   unique route + sequence_no

### 3.11 train_runs

-   `id UUID PK`
-   `train_id UUID FK`
-   `route_id UUID FK`
-   `service_date DATE`
-   `scheduled_start_at TIMESTAMPTZ`
-   `scheduled_end_at TIMESTAMPTZ`
-   `simulated_delay_minutes INTEGER DEFAULT 0`
-   `status VARCHAR(20)` --- `SCHEDULED`, `RUNNING`, `COMPLETED`,
    `CANCELLED`
-   `data_source_type VARCHAR(30)`
-   timestamps

### 3.12 train_position_snapshots

-   `id UUID PK`
-   `train_run_id UUID FK`
-   `simulation_time TIMESTAMPTZ`
-   `progress_m NUMERIC(12,2)`
-   `current_edge_id UUID FK NULL`
-   `latitude DOUBLE PRECISION`
-   `longitude DOUBLE PRECISION`
-   `bearing_deg NUMERIC(6,2)`
-   `speed_kmph NUMERIC(6,2)`
-   `next_station_id UUID FK NULL`
-   `simulated_delay_minutes INTEGER`
-   `data_source_type VARCHAR(30) DEFAULT 'SIMULATED'`
-   index on train_run_id + simulation_time

### 3.13 maintenance_tasks

-   `id UUID PK`
-   `task_code VARCHAR(40) UNIQUE`
-   `title VARCHAR(200)`
-   `description TEXT`
-   `department_id UUID FK`
-   `asset_id UUID FK`
-   `section_id UUID FK`
-   `defect_category VARCHAR(60)`
-   `severity VARCHAR(20)` --- `LOW`, `MEDIUM`, `HIGH`, `CRITICAL`
-   `urgency VARCHAR(20)` --- `ROUTINE`, `SOON`, `URGENT`, `IMMEDIATE`
-   `status VARCHAR(30)` --- `OPEN`, `ASSESSED`, `SCHEDULED`,
    `IN_PROGRESS`, `COMPLETED`, `CANCELLED`
-   `estimated_duration_minutes INTEGER`
-   `due_at TIMESTAMPTZ NULL`
-   `reported_at TIMESTAMPTZ`
-   `required_skills JSONB`
-   `required_equipment JSONB`
-   `compatible_group_key VARCHAR(80) NULL`
-   `earliest_start_at TIMESTAMPTZ NULL`
-   `latest_finish_at TIMESTAMPTZ NULL`
-   `data_source_type VARCHAR(30)`
-   timestamps

### 3.14 resources

-   `id UUID PK`
-   `resource_code VARCHAR(50) UNIQUE`
-   `name VARCHAR(160)`
-   `resource_type VARCHAR(30)` --- `CREW`, `EQUIPMENT`, `VEHICLE`
-   `department_id UUID FK`
-   `capacity INTEGER DEFAULT 1`
-   `skills JSONB`
-   `is_available BOOLEAN DEFAULT TRUE`
-   provenance fields
-   timestamps

### 3.15 resource_availability

-   `id UUID PK`
-   `resource_id UUID FK`
-   `available_from TIMESTAMPTZ`
-   `available_to TIMESTAMPTZ`
-   `availability_status VARCHAR(20)` --- `AVAILABLE`, `UNAVAILABLE`,
    `ASSIGNED`
-   `notes TEXT NULL`

### 3.16 maintenance_blocks

-   `id UUID PK`
-   `block_code VARCHAR(50)`
-   `section_id UUID FK`
-   `starts_at TIMESTAMPTZ`
-   `ends_at TIMESTAMPTZ`
-   `block_type VARCHAR(30)` --- `CANDIDATE`, `PROPOSED`,
    `APPROVED_DEMO`
-   `status VARCHAR(30)` --- `AVAILABLE`, `PROPOSED`, `APPROVED`,
    `CANCELLED`
-   `source_schedule_run_id UUID FK NULL`
-   `data_source_type VARCHAR(30)`
-   timestamps

### 3.17 priority_results

-   `id UUID PK`
-   `task_id UUID FK`
-   `score NUMERIC(5,2)` --- 0--100
-   `priority_band VARCHAR(20)` --- `LOW`, `MEDIUM`, `HIGH`, `CRITICAL`
-   `model_type VARCHAR(30)` --- `RULE_BASED`, `ML`
-   `model_version VARCHAR(80)`
-   `feature_values JSONB`
-   `explanation JSONB`
-   `created_at TIMESTAMPTZ`

### 3.18 schedule_runs

-   `id UUID PK`
-   `name VARCHAR(160)`
-   `corridor_id UUID FK`
-   `planning_start_at TIMESTAMPTZ`
-   `planning_end_at TIMESTAMPTZ`
-   `status VARCHAR(30)` --- `QUEUED`, `RUNNING`, `OPTIMAL`, `FEASIBLE`,
    `INFEASIBLE`, `UNKNOWN`, `FAILED`
-   `validation_status VARCHAR(20)` --- `NOT_RUN`, `VALID`, `INVALID`
-   `review_status VARCHAR(30)` --- `NONE`, `DRAFT`, `SUBMITTED`,
    `APPROVED`, `REJECTED`, `CHANGES_REQUESTED`
-   `solver_name VARCHAR(40)`
-   `solver_version VARCHAR(80)`
-   `objective_value NUMERIC(14,3) NULL`
-   `solve_time_ms INTEGER NULL`
-   `total_time_ms INTEGER NULL`
-   `data_source_type VARCHAR(30)` --- `SIMULATED`, `MANUAL_DEMO`,
    `DERIVED`, `MIXED`
-   `input_snapshot JSONB`
-   `configuration JSONB`
-   `created_by UUID FK`
-   timestamps

### 3.19 schedule_assignments

-   `id UUID PK`
-   `schedule_run_id UUID FK`
-   `task_id UUID FK`
-   `block_id UUID FK`
-   `starts_at TIMESTAMPTZ`
-   `ends_at TIMESTAMPTZ`
-   `assigned_resource_ids JSONB`
-   `assignment_score NUMERIC(10,3) NULL`
-   `validation_status VARCHAR(20)`
-   unique schedule_run_id + task_id

### 3.20 scheduling_conflicts

-   `id UUID PK`
-   `schedule_run_id UUID FK`
-   `conflict_type VARCHAR(50)`
-   `reason_code VARCHAR(50) NULL`
-   `category VARCHAR(80) NULL`
-   `severity VARCHAR(20)`
-   `task_ids JSONB`
-   `train_run_ids JSONB`
-   `section_id UUID FK NULL`
-   `starts_at TIMESTAMPTZ NULL`
-   `ends_at TIMESTAMPTZ NULL`
-   `description TEXT`
-   `suggested_resolution TEXT`
-   `status VARCHAR(20)` --- `OPEN`, `RESOLVED`, `DISMISSED`
-   timestamps

### 3.21 approvals

-   `id UUID PK`
-   `schedule_run_id UUID FK`
-   `reviewer_id UUID FK`
-   `decision VARCHAR(20)` --- `APPROVED`, `REJECTED`,
    `CHANGES_REQUESTED`
-   `comment TEXT`
-   `decided_at TIMESTAMPTZ`

### 3.22 audit_logs

-   `id UUID PK`
-   `actor_user_id UUID FK NULL`
-   `action VARCHAR(100)`
-   `entity_type VARCHAR(80)`
-   `entity_id UUID NULL`
-   `before_data JSONB NULL`
-   `after_data JSONB NULL`
-   `created_at TIMESTAMPTZ`

### 3.23 simulation_scenarios

-   `id UUID PK`
-   `name VARCHAR(160)`
-   `description TEXT`
-   `seed INTEGER`
-   `simulation_start_at TIMESTAMPTZ`
-   `speed_multiplier NUMERIC(5,2)`
-   `scenario_config JSONB`
-   `is_active BOOLEAN DEFAULT FALSE`
-   timestamps

## 4. Important indexes

-   `stations(code)`
-   `railway_sections(corridor_id, section_code)`
-   `maintenance_tasks(status, department_id, severity)`
-   `maintenance_tasks(section_id, due_at)`
-   `train_runs(service_date, status)`
-   `train_position_snapshots(train_run_id, simulation_time DESC)`
-   `maintenance_blocks(section_id, starts_at, ends_at)`
-   `schedule_runs(corridor_id, created_at DESC)`
-   `schedule_assignments(schedule_run_id)`
-   `scheduling_conflicts(schedule_run_id, status)`

## 5. Data integrity rules

-   A task's asset and section must be consistent.
-   A route edge's sequence number must be unique within a route.
-   A train run must reference a valid train and route.
-   A schedule assignment must reference a task and block in the same
    section unless an explicitly modelled multi-section task is
    supported.
-   `ends_at` must be after `starts_at`.
-   `estimated_duration_minutes` must be positive and bounded.
-   Priority score must be 0--100.
-   Never overwrite a baseline schedule when creating a what-if
    scenario.
-   Store solver input snapshot and configuration for reproducibility.

## 6. Migration strategy

Use Alembic migrations. Do not create tables automatically at
application startup in production. Provide: - `alembic upgrade head` -
`python -m app.scripts.seed_demo` - `python -m app.scripts.reset_demo`
(development only; require explicit confirmation)
