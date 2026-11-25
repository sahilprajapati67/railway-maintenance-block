# 12 — UI Redesign Specification (binding)

## 0. Purpose and precedence
- This file is binding for the redesign. If a part prompt, a mockup image or docs/04 conflicts with it, **THIS FILE WINS**. Functional requirements in docs 01–10 still apply.
- Images in `docs/design/` are optional visual aids for layout and mood only. Their text and numbers are illustrative; never copy them. Always render real API data.
- The redesign is **VISUAL ONLY**: no behaviour, API, props-contract or meaning changes.

---

## 1. Tone and copy

### Required copy (exact strings, where the feature appears)
- **Banner on every app page:** `"DEMO SIMULATION — NOT LIVE RAILWAY DATA"`
- **Schedules:** `"Proposed demo schedule — requires authorised operational review"`
- **AI:** `"Planning aid only — not a safety assessment."`
- **Conflicts:** `"Heuristic suggestion — not authoritative"`
- **Approvals:** `"Demo approval only — not a railway operational authorisation."`
- **Landing/login footer:** `"Academic prototype — simulated data — not connected to railway systems"`
- **Naive baseline label everywhere:** `"First-fit heuristic"`
- **Every generated or imported record shows its provenance badge:** `PUBLIC_REFERENCE`, `SIMULATED`, `MANUAL_DEMO`, `DERIVED`.

### Forbidden
`"Real-Time"`, `"live tracking"`, `"Live Operations"`, `"Live Indian Railways"`, `"safe"`, `"approved by AI"`, `"automatically authorised"`, percentage-improvement claims, chatbot/assistant widgets, real railway or company logos, reliability slogans.  
Landing tagline `"Smarter Railways. On Time Always."` is allowed **ONLY** next to the academic-prototype line.

---

## 2. Routes and navigation

### Routes
- **Public:**
  - `"/"`: landing
  - `"/login"`: login page
  - `"/demo"`: scripted walkthrough / demo credentials
- **Authenticated (inside the Shell):**
  - `/dashboard`: Overview dashboard
  - `/operations`: Live Operations map (nav label: `"Live Map"`)
  - `/maintenance`: Maintenance task register
  - `/prioritisation`: AI task prioritisation (nav label: `"AI Insights"`)
  - `/scheduling`: Block scheduling
  - `/conflicts`: Spatial-temporal conflict triage
  - `/approvals`: Human-in-the-loop review & approval queue
  - `/reports`: Reports & Analytics
  - `/data-simulation`: Data sources & simulation scenario control
  - `/settings`: Settings and admin user management

### Navigation Architecture
- Nav config lives in **ONE** file: `frontend/src/components/layout/navItems.js`.
- **Primary group:** Dashboard, Live Map, Maintenance, Scheduling, AI Insights, Reports, Settings.
- **Second group ("Planning & governance"):** Conflicts, Approvals, Data & Simulation.
- Unauthenticated app URLs redirect to `/login`; after login go to `/dashboard`; logout goes to `"/"`.

---

## 3. Design tokens (exact names; define in `src/styles/tokens.css` AND as Tailwind aliases)

### Surfaces and text
```css
--color-bg:            #F4F7FC;     /* page background */
--color-surface:       #FFFFFF;     /* cards, sidebar, top bar */
--color-surface-alt:   #EEF2F9;     /* table header, zebra, inputs on cards */
--color-border:        #D9E1EE;
--color-text:          #0F172A;
--color-text-muted:    #475569;
--color-on-primary:    #FFFFFF;
--color-focus:         #1E4FD8;     /* 2px focus ring with 2px white offset */
```

### Primary
```css
--color-primary:       #1E4FD8;
--color-primary-hover: #1A44B8;
--color-primary-soft:  #E6EDFC;
```

### Status (text colour / soft background)
```css
--color-success:       #15803D;
--color-success-soft:  #DCFCE7;
--color-warning:       #B45309;
--color-warning-soft:  #FEF3C7;
--color-danger:        #B91C1C;
--color-danger-soft:   #FEE2E2;
--color-info:          #0369A1;
--color-info-soft:     #E0F2FE;
--color-ai:            #6D28D9;     /* violet ONLY for the AI marker */
--color-ai-soft:       #EDE9FE;
```

### Departments (always paired with the text ENG / TRD / SNT)
```css
--color-dept-eng:      #1D4ED8;
--color-dept-eng-soft: #DBEAFE;
--color-dept-trd:      #047857;
--color-dept-trd-soft: #D1FAE5;
--color-dept-snt:      #7E22CE;
--color-dept-snt-soft: #F3E8FF;
```

### Banner and hero
```css
--color-banner-bg:     #FEF3C7;
--color-banner-text:   #92400E;
--color-banner-border: #FCD34D;
--color-hero-from:     #0B1F66;     /* dark blue is for the landing hero and */
--color-hero-to:       #1E4FD8;     /* the sign-in brand panel ONLY */
--color-hero-accent:   #67E8F9;
```

### Map and Gantt graphics (non-text; line styles in section 4)
```css
--map-normal:          #16A34A;
--map-occupied:        #2563EB;
--map-planned:         #D97706;
--map-active:          #EA580C;
--map-blocked:         #DC2626;
--map-now:             #0F172A;
--map-station-fill:    #FFFFFF;
--map-station-stroke:  #0F172A;
```

### Chart categorical palette (series also need labels or patterns)
```css
--chart-1:             #1E4FD8;
--chart-2:             #0F766E;
--chart-3:             #7E22CE;
--chart-4:             #B45309;
--chart-5:             #475569;
--chart-6:             #0369A1;
```

### Shape, typography, layout
- **Radii:** `--radius-card`: `12px`, `--radius-control`: `8px`, `--radius-pill`: `999px`.
- **Shadows:**
  - `--shadow-card`: `0 1px 2px rgba(15,23,42,.06), 0 4px 12px rgba(15,23,42,.05)`
  - `--shadow-pop`: `0 12px 32px rgba(15,23,42,.16)`
- **Typography:**
  - `--font-sans`: `"Inter", system-ui, -apple-system, "Segoe UI", sans-serif`
  - Page title: `24px` / line-height `32px`, semibold (`font-semibold`).
  - Card title: `15px` / line-height `22px`, semibold (`font-semibold`).
  - Body: `14px` / line-height `22px`, normal (`font-normal`).
  - Table: `13px` / line-height `20px`.
  - Caption / metadata: `12px` / line-height `16px`.
  - Tabular numerals (`font-variant-numeric: tabular-nums`) for IDs, timestamps, and KPIs.
- **Spacing:** `4px` grid scale (`4px`, `8px`, `12px`, `16px`, `20px`, `24px`, etc.). Page padding: `24px` (`16px` at `width <= 640px`).
- **Layout dimensions:** Sidebar `248px` (collapsed icon rail `72px`), Top bar `56px`, Simulation banner `32px`.
- **Breakpoints:** `640px`, `1024px`, `1440px`. Minimum touch target `44px` at `<= 640px`.
- **Motion:** `150ms ease`; honour `prefers-reduced-motion: reduce`.

### Core Rules
1. Never hard-code hex colors outside `tokens.css`.
2. Never convey status by colour alone; always pair colour with an icon or clear text label.
3. Orange is reserved for maintenance/warning.
4. Red signifies danger / conflict / blocked only.

---

## 4. Map and Gantt visual language

### Track line styles (colour AND pattern, all in the legend with a line sample)
- **Normal:** `--map-normal` (`#16A34A`), solid line, `3px`.
- **Occupied by a simulated train:** `--map-occupied` (`#2563EB`), solid line, `4px`.
- **Planned maintenance:** `--map-planned` (`#D97706`), dashed line (`stroke-dasharray="8 6"`), `4px`.
- **Active maintenance:** `--map-active` (`#EA580C`), dashed line (`stroke-dasharray="10 5"`), `5px`.
- **Blocked/restricted:** `--map-blocked` (`#DC2626`), dotted line (`stroke-dasharray="2 7"`, round caps), `5px`.

### Map Symbols & Overlays
- **Train marker:** Rounded `--color-primary` body, white train glyph, white 2px border, small direction arrow; selected state = 25%-alpha halo (`rgba(30, 79, 216, 0.25)`). Callout (train number + simulated speed) appears only for selected/hovered trains and above a zoom threshold; cap the label count to prevent clutter.
- **Stations:** White circle (`--map-station-fill`), 2px dark stroke (`--map-station-stroke`); names appear by zoom level.
- **Maintenance pin:** Orange wrench pin with a callout showing task code.
- **"Now" cursor:** `--map-now` (`#0F172A`), `2px` width, with text label `"Now"` (never red).
- **Gantt:** Section lanes; train occupancy = hatched amber band; candidate window = light green tint; task card = department-soft background, 4px left bar in the department colour, displaying task code + dept code; keyboard-focusable with a visible focus ring.
- **Performance rule:** Static layers are memoised; **only the train layer updates per animation frame**.

---

## 5. Shared components (restyle without changing props or exports)
- `Badge`, `DataBadge` (provenance), `StatusPill` (text + dot/icon), `DeptTag`, `Card`, `Button` (`primary`, `secondary`, `ghost`, `danger`), `Table`, `Tabs`, `Modal`, `Drawer` (right-side drawer; bottom sheet at `<= 640px`), `EmptyState`, `Skeleton`, `Toast`, form fields with visible labels.
- `Sidebar`, `TopBar`, `SimulationBanner`, `NetworkStatusBanner`, `ErrorBoundary` fallback, alerts bell and panel.
- **Active nav item:** Filled `--color-primary` pill with white text and `aria-current="page"`.
- **Bottom sidebar card:** `"Simulation status"` (shows active scenario, simulated clock, Running/Paused status, connection state, link `"Open Live Map"`).
- **Top bar:** Pill `"Simulation · Running/Paused/Offline"` (dot + text, never `"Live"`), `"Simulated time"` clock in `Asia/Kolkata`, bell with open count, avatar menu (name, role, logout), `"+"` quick action only for roles allowed to create tasks (`PLANNER`, `ADMIN`).

---

## 6. Page specifications (layout is binding, numbers are not)

### Landing (`/`)
- Header: logo; navigation links (Home, Features, About, Contact); Sign In button (links to `/login`).
- Dark hero section: gradient `--color-hero-from` to `--color-hero-to` with accent `--color-hero-accent`. Tagline `"Smarter Railways. On Time Always."` accompanied by subtitle `"AI-assisted railway maintenance planning and block scheduling (decision support)"`. Action buttons: `"Get Started"` (navigates to `/login`) and `"Watch Demo"` (navigates to `/demo`).
- Hero image: local asset `frontend/public/images/hero-train.webp` with an inline SVG fallback (no hotlinking).
- Four feature tiles:
  1. Simulated Train Tracking
  2. AI-assisted Prioritisation
  3. Optimised Block Scheduling
  4. Human Review & Approval
- Key Features section.
- Footer: `"Academic prototype — simulated data — not connected to railway systems"` with data and license attribution.

### Demo (`/demo`)
- Scripted walkthrough steps demonstrating system capabilities.
- Notice detailing demo-only credentials for all roles (`railsync_demo_2026`).

### Login (`/login`)
- Split layout: dark brand panel on the left (or top on mobile) with system branding, white card form on the right.
- Form fields: Email, Password.
- Interactions: per-field errors, loading state, server error alerts (including 429 rate limit messages), `"Back to home"` link.

### Dashboard (`/dashboard`)
- 4 KPI cards:
  1. Trains in corridor (simulated)
  2. Open maintenance tasks
  3. On-time performance with threshold tooltip
  4. Open alerts
- Each metric value appears **ONCE**. No duplicate values. No sparklines, trend arrows, or ungrounded percentage deltas.
- Compact map card with button/link `"Open full map"`.
- Right column: `"Upcoming maintenance"` and `"Simulated train status"`.
- Bottom: `"Recent activity"` audit card.

### Live Map (`/operations`)
- Large rounded map card.
- Corridor dropdown clearly labelled with `SIMULATED`.
- Floating controls: zoom, fit corridor, fullscreen toggle, layer toggles.
- Map legend showing all track line styles and markers.
- Train inspector card: route, status pill, speed, next station, delay, progress bar, estimated arrival labelled `SIMULATED`.
- Floating bottom playback bar: play/pause, reset, speed buttons (`0.5x`, `1x`, `2x`, `5x`), simulation time scrubber, simulation time clock (`Asia/Kolkata`).
- Timeline strip featuring the synchronized `"Now"` cursor.

### Maintenance (`/maintenance`)
- Status values are exactly: `OPEN`, `ASSESSED`, `SCHEDULED`, `IN_PROGRESS`, `COMPLETED`, `CANCELLED` (tabs/filters built strictly from these).
- Existing columns retained: Task Code, Department (`DeptTag`), Asset, Section, Severity, Urgency, Status (`StatusPill`), Provenance (`DataBadge`), Due Date, Actions.
- Modal task creation form with per-field errors.
- Task detail drawer with audit history.

### AI Insights (`/prioritisation`)
- Table of scored maintenance tasks showing only columns returned by the API (Task Code, Department, Severity, Urgency, Asset, Score, Priority Band, Model Type).
- Priority score and band pill with violet `"AI-generated"` marker with spark icon (`--color-ai`).
- Detail drawer: ML model explanation block and **SEPARATE** `"Rule-based reference breakdown"` chart in **POINTS** (with capped factors: Severity 30, Criticality 25, Urgency 20, Overdue 15, Impact 10) displaying exact numbers as text.
- Synthetic-label notices and mandatory AI disclaimer: `"Planning aid only — not a safety assessment."`.
- Models section detailing active classifier parameters and weights.

### Scheduling (`/scheduling`)
- Header filters, settings drawer (time limit capped at 30s, default 15s, weights, buffers).
- Result header: solver status pill, validation status pill, `SIMULATED` badge, solver run time and total end-to-end time reported separately.
- Gantt chart (as specified in Section 4).
- Unassigned tasks panel with human-readable reason text.
- Run history sidebar/list.
- What-if comparison panel.
- Baseline and metrics panels displaying real measured numbers only; baseline labelled `"First-fit heuristic"`.

### Conflicts (`/conflicts`)
- Table: Category, Severity pill, Affected Task, Time Range, Explanation, Status.
- Prominent heuristic label: `"Heuristic suggestion — not authoritative"`.
- Drawer with conflict triage controls (accessible to `PLANNER` and `ADMIN` roles only).

### Approvals (`/approvals`)
- Review queue with status tabs (`SUBMITTED` as default, `APPROVED`, `REJECTED`, `CHANGES_REQUESTED`).
- Detail drawer: run summary, solver status, validation report, assigned vs unassigned task counts, approval history, audit trail, decision form.
- Action buttons (`Approve`, `Reject`, `Request Changes`) enabled **ONLY** for `REVIEWER` and `ADMIN` roles.
- Server refusals (e.g. 403 self-approval, 409 revalidation failure) displayed in standard alert boxes.
- Prominent demo disclaimer: `"Demo approval only — not a railway operational authorisation."`.
- Applied exclusively to schedule runs.

### Reports (`/reports`)
- Analytical chart cards:
  1. Tasks by department and priority
  2. Completed vs overdue tasks
  3. Block utilisation
  4. Scheduled vs unassigned tasks
  5. Conflict categories
  6. Asset availability
- Every chart provides a table alternative for accessibility.
- Run comparison view with the **REAL measured set only**: scheduled tasks, unassigned tasks, priority-weighted coverage, blocks count, hard violations, conflicts, disruption proxy, availability %, and solver time.
- `"Download CSV"` action.

### Data & Simulation (`/data-simulation`)
- Dataset cards: the synthetic corridor is tagged `"Synthetic — authored for this project"`.
- Provenance legend with record counts.
- Connectors list with `"SIMULATED adapter"` badges.
- Scenario packs with `"Activate"` and `"Reset"` controls protected by confirmation modals.
- Map data attribution.

### Settings (`/settings`)
- Profile card: name, email, department, role.
- Read-only system status card: app version, environment, migration heads, connector backend, scheduler defaults.
- `ADMIN`-only users table with account creation form and activate/deactivate actions.
- No preference toggles.

### Mobile adaptations (`width <= 640px`)
- Sidebar becomes a slide-over drawer triggered from the top bar.
- Slide-over inspection drawers become bottom sheets.
- Tables scroll horizontally inside their container or collapse into structured cards.
- Timeline scrolls horizontally inside its own viewport.
- Page container never causes horizontal body scroll.

---

## 7. Data rules
1. **No invented metrics or numbers anywhere:** every display value must originate directly from an API endpoint or explicit user calculation.
2. **AI breakdown in points, not percentages:** all factor weights and contributions are strictly in points (total 100).
3. **Maintenance statuses:** restricted strictly to `OPEN`, `ASSESSED`, `SCHEDULED`, `IN_PROGRESS`, `COMPLETED`, `CANCELLED`.
4. **Approvals scope:** human review approvals are for schedule runs only.
5. **Single metric appearance:** dashboard KPI values must appear exactly once.
6. **Corridor naming:** corridor, station, and route names must be rendered directly from the API.
7. **Decorative text:** decorative or fake corporate text from visual mockups must not be used.

---

## 8. Accessibility (WCAG 2.1 AA)
- **Contrast:** Every text/surface pair must satisfy WCAG AA contrast (≥ 4.5:1 for normal text, ≥ 3.0:1 for large text/headings). Non-text graphical components and interactive controls must achieve ≥ 3.0:1 against adjacent backgrounds.
- **Keyboard navigation:**
  - Distinct, visible focus rings on all interactive elements: 2px solid `--color-focus` with a 2px white offset.
  - Logical tab order across all views and panels.
- **Overlays & Dialogs:**
  - `Escape` key closes drawers, modals, and dropdowns, immediately returning focus to the triggering element.
  - Modals trap keyboard focus while open.
- **Labels:** Explicit text labels for all form inputs and icon-only buttons (`aria-label`).
- **Data visualization:** Tabular/text equivalents provided for all charts and Gantt visualizations.
- **Screen readers:** Live regions (`aria-live="polite"`) for dynamic toasts, alert notifications, and simulation status transitions.
- **Information hierarchy:** Never rely on colour alone to communicate state; always pair colour with an icon or descriptive label.
- **Motion:** Wrap animation transitions in `@media (prefers-reduced-motion: reduce)` to disable non-essential motion.

---

## 9. Ownership, branches, merge order
Part 1 (design system + shell) merges **FIRST**. Parts 2 and 3 then run in parallel on branches branched from the merged Part 1. Merge Part 2, then Part 3.

### Part 1 owns
- `tailwind.config.js`
- `src/styles/tokens.css`
- `src/styles/index.css` (except map rules)
- `src/components/ui/**`
- `src/components/layout/**` (including `navItems.js`)
- Alerts bell and panel (`src/features/alerts/**`)
- **ONE small router.jsx change:** Dashboard at `/dashboard` with `"/"` redirecting to `/dashboard` until Part 2 replaces `"/"` with the landing page.

### Part 2 owns
- `src/app/router.jsx`
- `src/app/lazyPages.js`
- `src/features/landing/**`
- `src/features/auth/**` (login page)
- `src/features/dashboard/**`
- `src/features/map/**` and map CSS
- Removes the file-level `eslint-disable react-refresh/only-export-components` directives from `router.jsx` and `LiveOperationsPage.jsx` by extracting lazy declarations and shared constants into standalone helper files; ESLint must remain at 0 warnings.

### Part 3 owns
- `src/features/maintenance/**`
- `src/features/prioritisation/**`
- `src/features/scheduling/**`
- `src/features/conflicts/**`
- `src/features/approvals/**`
- `src/features/reports/**`
- `src/features/data-simulation/**`
- `src/features/settings/**` and their respective CSS files.

### Cross-editing Rule
**Nobody edits a file owned by another part.** If a dependency or cross-file edit is needed, **STOP** and list the requested change for that part's owner instead.

---

## 10. Tests and report (every part)
- **Frontend only:** Run `npm test`, `npm run lint`, and `npm run build` ONCE at the end. Do not run backend tests.
- **Preserve test suites:** Existing tests must keep passing. If selectors or text labels change due to redesign copy, list every updated selector/text explicitly.
- **Report format:** Completed / Files changed / Changed test selectors / Contrast results / Commands run / Raw test totals / Known limitations.
- **Development server:** `http://127.0.0.1:5300`.

---

## 11. Repo facts to confirm

The following differences between the redesign specification and the current repository implementation were audited and confirmed:

| Feature / Area | Specification | Current Repository Implementation | Confirmation & Reconciliation Note |
|---|---|---|---|
| **Root Route `"/"`** | Public landing page (`LandingPage`) with Sign In & Demo links | In `frontend/src/app/router.jsx`, `"/"` is the protected root wrapping `<Shell />`, with `{ index: true, element: <DashboardPage /> }`. | Per Section 9, Part 1 sets `"/"` to redirect to `/dashboard`, and Part 2 introduces the dedicated landing page at `"/"` while moving the authenticated dashboard to `/dashboard`. |
| **Demo Route `"/demo"`** | Dedicated route for scripted walkthrough | Does not exist currently in `router.jsx`. | Will be added by Part 2 as part of the public routes. |
| **Nav Label for `/operations`** | `"Live Map"` | Currently `"Live Operations"` in `Sidebar.jsx`. | Part 1 will update the label in `src/components/layout/navItems.js` to `"Live Map"`. |
| **Nav Label for `/prioritisation`** | `"AI Insights"` | Currently `"AI Prioritisation"` in `Sidebar.jsx`. | Part 1 will update the label in `src/components/layout/navItems.js` to `"AI Insights"`. |
| **Nav Groups Structure** | 2 groups: Primary (7 items) & Planning & Governance (3 items) | Single flat array of 10 items in `Sidebar.jsx`. | Part 1 will structure the items in `navItems.js` into two semantic groups with group headings. |
| **Approvals Queue Defaults** | Filter default `SUBMITTED` | In `ApprovalsPage.jsx`, review status tabs include `ALL`, `SUBMITTED`, `APPROVED`, `REJECTED`, `CHANGES_REQUESTED` with `SUBMITTED` as active filter. | Matches specification (`SUBMITTED` is the active default queue). |
| **Approval Disclaimer Text** | `"Demo approval only — not a railway operational authorisation."` | Backend schemas and service return `"Demo approval only — not a railway operational authorisation. Requires authorised operational review."`. Frontend displays `"Demo approval only — not a railway operational authorisation."`. | Consistent with the mandatory core disclaimer clause; frontend displays the primary clause prominently. |
| **First-fit Heuristic Baseline Label** | `"First-fit heuristic"` | In `SchedulingPage.jsx` and `ReportsPage.jsx`, displayed as `"Naive baseline — first-fit heuristic, not a real planner's schedule"` or `"First-fit heuristic baseline"`. | Redesign simplifies the primary button/badge label everywhere to `"First-fit heuristic"` while keeping the educational subtitle. |
| **Corridor Name in Seed** | Illustrated mockups sometimes show `Central Demo Division` | Seed dataset (`data/seed/corridor.geojson`) sets `corridor_code: "DEMO-CORRIDOR-01"` and `name: "Central Demo Division — SIMULATED"`. | Always render real API data `corridor.name` (`Central Demo Division — SIMULATED`). |
| **Maintenance Statuses** | `OPEN`, `ASSESSED`, `SCHEDULED`, `IN_PROGRESS`, `COMPLETED`, `CANCELLED` | Database constraint `chk_task_status_valid` enforces exactly these 6 enum values in `entities.py`. | Exact 1:1 match. |

---

## 12. Contrast results and adjustments

All color token pairs defined in Section 3 were evaluated using the standard WCAG 2.1 relative luminance and contrast ratio algorithms (`scripts/contrast_check.py`).

### Verification Table

| Context / Token Pair | Foreground | Background | Required Ratio | Evaluated Ratio | WCAG AA Status | Adjusted Foreground | Final Ratio |
|---|---|---|---|---|---|---|---|
| **Primary Text on Page BG** | `#0F172A` | `#F4F7FC` | 4.5:1 | 16.63:1 | **PASS** | `#0F172A` | 16.63:1 |
| **Primary Text on Card Surface** | `#0F172A` | `#FFFFFF` | 4.5:1 | 17.85:1 | **PASS** | `#0F172A` | 17.85:1 |
| **Primary Text on Alt Surface** | `#0F172A` | `#EEF2F9` | 4.5:1 | 15.90:1 | **PASS** | `#0F172A` | 15.90:1 |
| **Muted Text on Page BG** | `#475569` | `#F4F7FC` | 4.5:1 | 7.06:1 | **PASS** | `#475569` | 7.06:1 |
| **Muted Text on Card Surface** | `#475569` | `#FFFFFF` | 4.5:1 | 7.58:1 | **PASS** | `#475569` | 7.58:1 |
| **Muted Text on Alt Surface** | `#475569` | `#EEF2F9` | 4.5:1 | 6.75:1 | **PASS** | `#475569` | 6.75:1 |
| **White Text on Primary Button** | `#FFFFFF` | `#1E4FD8` | 4.5:1 | 6.63:1 | **PASS** | `#FFFFFF` | 6.63:1 |
| **White Text on Primary Hover** | `#FFFFFF` | `#1A44B8` | 4.5:1 | 8.19:1 | **PASS** | `#FFFFFF` | 8.19:1 |
| **Primary Link on Card Surface** | `#1E4FD8` | `#FFFFFF` | 4.5:1 | 6.63:1 | **PASS** | `#1E4FD8` | 6.63:1 |
| **Primary Text on Primary Soft** | `#1E4FD8` | `#E6EDFC` | 4.5:1 | 5.65:1 | **PASS** | `#1E4FD8` | 5.65:1 |
| **Success Text on Soft BG** | `#15803D` | `#DCFCE7` | 4.5:1 | 4.57:1 | **PASS** | `#15803D` | 4.57:1 |
| **Success Text on Card Surface** | `#15803D` | `#FFFFFF` | 4.5:1 | 5.02:1 | **PASS** | `#15803D` | 5.02:1 |
| **Warning Text on Soft BG** | `#B45309` | `#FEF3C7` | 4.5:1 | 4.51:1 | **PASS** | `#B45309` | 4.51:1 |
| **Warning Text on Card Surface** | `#B45309` | `#FFFFFF` | 4.5:1 | 5.02:1 | **PASS** | `#B45309` | 5.02:1 |
| **Danger Text on Soft BG** | `#B91C1C` | `#FEE2E2` | 4.5:1 | 5.30:1 | **PASS** | `#B91C1C` | 5.30:1 |
| **Danger Text on Card Surface** | `#B91C1C` | `#FFFFFF` | 4.5:1 | 6.47:1 | **PASS** | `#B91C1C` | 6.47:1 |
| **Info Text on Soft BG** | `#0369A1` | `#E0F2FE` | 4.5:1 | 5.17:1 | **PASS** | `#0369A1` | 5.17:1 |
| **Info Text on Card Surface** | `#0369A1` | `#FFFFFF` | 4.5:1 | 5.93:1 | **PASS** | `#0369A1` | 5.93:1 |
| **AI Text on Soft BG** | `#6D28D9` | `#EDE9FE` | 4.5:1 | 5.98:1 | **PASS** | `#6D28D9` | 5.98:1 |
| **AI Text on Card Surface** | `#6D28D9` | `#FFFFFF` | 4.5:1 | 7.10:1 | **PASS** | `#6D28D9` | 7.10:1 |
| **Dept ENG Text on Soft BG** | `#1D4ED8` | `#DBEAFE` | 4.5:1 | 5.49:1 | **PASS** | `#1D4ED8` | 5.49:1 |
| **Dept TRD Text on Soft BG** | `#047857` | `#D1FAE5` | 4.5:1 | 4.84:1 | **PASS** | `#047857` | 4.84:1 |
| **Dept SNT Text on Soft BG** | `#7E22CE` | `#F3E8FF` | 4.5:1 | 5.92:1 | **PASS** | `#7E22CE` | 5.92:1 |
| **Banner Text on Banner BG** | `#92400E` | `#FEF3C7` | 4.5:1 | 6.37:1 | **PASS** | `#92400E` | 6.37:1 |
| **Map Normal Line on Map Surface** | `#16A34A` | `#FFFFFF` | 3.0:1 | 3.30:1 | **PASS** | `#16A34A` | 3.30:1 |
| **Map Occupied Line on Map Surface** | `#2563EB` | `#FFFFFF` | 3.0:1 | 5.17:1 | **PASS** | `#2563EB` | 5.17:1 |
| **Map Planned Line on Map Surface** | `#D97706` | `#FFFFFF` | 3.0:1 | 3.19:1 | **PASS** | `#D97706` | 3.19:1 |
| **Map Active Line on Map Surface** | `#EA580C` | `#FFFFFF` | 3.0:1 | 3.56:1 | **PASS** | `#EA580C` | 3.56:1 |
| **Map Blocked Line on Map Surface** | `#DC2626` | `#FFFFFF` | 3.0:1 | 4.83:1 | **PASS** | `#DC2626` | 4.83:1 |
| **Map Now Line on Map Surface** | `#0F172A` | `#FFFFFF` | 3.0:1 | 17.85:1 | **PASS** | `#0F172A` | 17.85:1 |

### Contrast adjustments
**None required:** All specified Section 3 token pairs exceed the required thresholds:
- Every text/background pair achieves ≥ 4.51:1 (above the 4.5:1 WCAG AA threshold for body text).
- Every non-text graphical/map indicator achieves ≥ 3.19:1 (above the 3.0:1 WCAG requirement for graphical objects).
