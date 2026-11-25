# RailSync

AI-Assisted Railway Maintenance Planning and Block-Scheduling Decision-Support Platform.

> **DEMO SIMULATION — NOT LIVE RAILWAY DATA**  
> This project is an academic decision-support prototype. It does not connect to internal railway operational networks, does not display live Indian Railways tracking, and does not certify safety or grant real track block authorizations.

---

## 1. Prerequisites

- **Python**: `>= 3.11.x`
- **Node.js**: `>= 20.x LTS` (with `npm` or `pnpm`)
- **Docker & Docker Compose**: Compose v2 (`docker compose`)
- **PostgreSQL**: `15` (included in `docker-compose.yml`)

---

## 2. Quickstart

### Step 1: Environment Setup
```bash
# Copy root environment variables
cp .env.example .env
```

### Step 2: Start PostgreSQL Database
```bash
docker compose up -d db
```

### Step 3: Database Migrations and Seed Data
```bash
cd backend
# Apply Alembic migrations
alembic upgrade head

# Generate synthetic corridor geojson (deterministic)
python scripts/generate_corridor.py

# Seed demo dataset (stations, sections, trains, tasks, demo users)
python scripts/seed_demo.py
```

### Step 4: Backend Setup
```bash
cd backend
python -m venv .venv
# Windows (PowerShell):
.venv\Scripts\Activate.ps1
# Linux/macOS:
# source .venv/bin/activate

pip install -r requirements.txt
uvicorn app.main:app --reload --host 127.0.0.1 --port 8000
```
- API Docs: [http://127.0.0.1:8000/api/v1/docs](http://127.0.0.1:8000/api/v1/docs)
- Liveness Probe: [http://127.0.0.1:8000/api/v1/health](http://127.0.0.1:8000/api/v1/health)
- Readiness Probe (checks DB): [http://127.0.0.1:8000/api/v1/ready](http://127.0.0.1:8000/api/v1/ready)

### Demo User Accounts (Demo / Academic Simulation Only)
**Demo only:** these seeded credentials are for local academic simulation use, not production.
All demo accounts use password: `railsync_demo_2026`
- **Planner**: `planner@railsync.demo` (Role: `PLANNER`)
- **Reviewer**: `reviewer@railsync.demo` (Role: `REVIEWER`)
- **Department Coordinator**: `coordinator@railsync.demo` (Role: `DEPARTMENT_COORDINATOR`)
- **System Administrator**: `admin@railsync.demo` (Role: `ADMIN`)

### Step 5: Frontend Setup
```bash
cd frontend
npm install
npm run dev
```
- Frontend UI: [http://127.0.0.1:5300](http://127.0.0.1:5300)

> **Troubleshooting Note:** If the dev server fails with EACCES, Windows has reserved the port; run `netsh interface ipv4 show excludedportrange protocol=tcp` and pick a port outside the listed ranges (5151-5250 is commonly reserved).

---

## 3. Running Tests and Linters

### Backend Tests & Linting
```bash
cd backend
# Run test suite
pytest
# Run ruff linter
ruff check .
```

### Frontend Tests & Linting
```bash
cd frontend
# Run vitest unit test suite
npm run test
# Run ESLint
npm run lint
```

---

## 4. Documentation Index
The project specification is located under [`/docs`](./docs/):
- `01_PRD.md` - Product Requirements Document
- `02_TRD.md` - Technical Requirements Document
- `03_SYSTEM_ARCHITECTURE.md` - System Architecture & Data Flow
- `04_UI_UX_DESIGN_SPEC.md` - UI/UX Design System & Theme
- `05_DATABASE_SCHEMA.md` - PostgreSQL Entity Schemas
- `06_API_SPECIFICATION.md` - REST & WebSocket API Specs
- `07_AI_ML_AND_OPTIMISATION.md` - ML & CP-SAT Engine Specifications
- `08_DATA_SOURCES_AND_SIMULATION.md` - Simulation & Synthetic Data Rules
- `09_IMPLEMENTATION_PLAN.md` - Milestones & Checklists
- `10_ANTIGRAVITY_AGENT_GUIDE.md` - Agent Rules and Standards
- `11_DECISIONS.md` - Locked Architecture & Milestone Decisions
