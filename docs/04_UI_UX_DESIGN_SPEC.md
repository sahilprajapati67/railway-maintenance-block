# 04 --- UI/UX Design Specification

> **Note:** Visual direction superseded by `docs/12_UI_REDESIGN_SPEC.md`; functional requirements still apply.

## 1. Product visual direction

Design RailSync as a modern railway operations control centre: dark,
precise, data-dense but readable. The map is the visual centrepiece.
Avoid a generic admin template look.

Reference mood: - Dark navy/charcoal workspace. - Subtle borders and
restrained shadows. - Bright cyan/blue for active route and selected
train. - Green for available/normal. - Amber for warning. - Red for
critical/conflict. - Violet for AI-generated insights. - Clear
typography and tabular numerals.

Do not use colour alone to communicate state; pair colours with
text/icons.

## 2. Layout

Desktop-first for control-room usage, but responsive.

### Global shell

-   Left sidebar: 240--260px expanded; icon rail when collapsed.
-   Top bar: RailSync logo, corridor selector, date/time, simulation
    status, notification icon, user menu.
-   Main content: page title, breadcrumbs, page actions and content.
-   Optional right-side inspector panel: 340--400px, opens when
    train/task/section selected.

### Navigation

1.  Overview
2.  Live Operations
3.  Maintenance
4.  AI Prioritisation
5.  Block Scheduling
6.  Conflicts
7.  Approvals
8.  Reports
9.  Data & Simulation
10. Settings

## 3. Dashboard --- Overview

KPI cards use the dashboard summary endpoint: trains in corridor, open
tasks, critical tasks, latest valid schedule status, scheduled/unassigned
counts, utilisation, open conflicts, open alerts, and on-time performance.
Every card identifies its SIMULATED or DERIVED data status. Do not invent
trends, sparklines, or percentage deltas without API-provided history.

Main content: a compact corridor map reusing Live Operations map layers and
linking to the full map; the five most recent open alerts; next assigned
maintenance windows from the latest valid run (or highest-scored open tasks
when no valid run exists); and a readable recent activity feed. Each card
provides loading, empty, and retryable error states and labels its data
status. On-time performance shows its simulated delay threshold in a tooltip.

Always show a persistent label:
`DEMO SIMULATION — NOT LIVE RAILWAY DATA`.

## 4. Live Operations map

This is the signature feature.

### Map layers

-   Base map.
-   Railway tracks.
-   Station nodes.
-   Train markers.
-   Selected train route.
-   Maintenance worksite markers.
-   Track section status.
-   Planned block overlays.

### Map controls

-   Zoom in/out.
-   Fit corridor.
-   Layer visibility toggles.
-   Search station/train.
-   Simulation play/pause.
-   Reset.
-   Speed selector: 0.5x, 1x, 2x, 5x.
-   Time scrubber.
-   Legend.
-   Fullscreen map.

### Train marker

-   Use a small directional train glyph or custom SVG marker.
-   Rotate marker using bearing calculated from route segment.
-   Selected train gets a highlighted halo.
-   Marker position must follow actual route polyline geometry.
-   Avoid excessive labels; show labels on hover/selection or at
    appropriate zoom.

### Train inspector

Display: - Train number/name. - Train category. - Origin and
destination. - Current station/section. - Next station. - Simulated
speed. - Scheduled vs simulated time. - Simulated delay. - Route
progress. - Provenance badge. - "View route" action.

### Track section styling

-   Normal: muted slate.
-   Occupied by simulated train: blue/cyan overlay.
-   Planned maintenance: amber.
-   Active demo maintenance: orange.
-   Restricted/conflict: red.
-   Selected: bright outline.

The map must include a legend and accessible labels.

## 5. Block Scheduling page

-   Corridor and planning date selectors.
-   "Generate schedule" primary action.
-   Optimisation settings drawer with time limit and objective weights
    (advanced).
-   Gantt/timeline with lanes for each track section.
-   Train occupancy shown as background intervals.
-   Maintenance blocks shown as task cards.
-   Department colour tags.
-   Unassigned task panel.
-   Conflict summary.
-   Baseline vs optimised comparison.
-   Save draft / submit for review actions.

Timeline interactions: - Hover to see details. - Click assignment to
open inspector. - Drag-and-drop may be a stretch feature; if
implemented, require backend validation and rerun validation after
movement. - Do not make drag/drop appear to save unless server confirms.

## 6. Maintenance page

-   Search and filters: department, priority, status, corridor, asset
    type, due date.
-   Table columns: task ID, asset, section, department, defect,
    priority, duration, due date, status.
-   Create/edit maintenance request modal.
-   Task detail drawer with history, asset and resource requirements.
-   Clear simulated/manual data badges.

## 7. AI Prioritisation page

-   Priority score and band.
-   Factor contribution chart.
-   Explanation text generated from actual feature values.
-   Model/rule version.
-   "Recalculate" action.
-   Filters by department and priority.
-   Avoid presenting model confidence as certainty.

## 8. Conflicts page

Conflict categories: - Train occupancy overlap. - Track section
overlap. - Crew/resource over-allocation. - Duration/window mismatch. -
Missing route/traffic data. - Incompatible departmental task pairing. -
Objective trade-off.

Each conflict should show: - Severity. - Affected train/task/section. -
Time range. - Explanation. - Suggested resolution (heuristic, not
authoritative). - Status: open, resolved, ignored-with-comment.

## 9. Approvals page

-   Draft schedule queue.
-   Schedule summary.
-   Assigned/unassigned task count.
-   Validation result.
-   Warnings and conflicts.
-   Reviewer comment.
-   Approve/reject actions.
-   Audit history.

Display a warning that approval is only within the academic demo
workflow.

## 10. Reports page

Charts: - Tasks by department and priority. - Tasks completed vs
overdue. - Block utilisation by section. - Train disruption proxy
before/after optimisation. - Scheduled vs unassigned tasks. - Conflict
categories over time.

Export CSV first. PDF can be added later.

## 11. Design tokens

Suggested starting tokens: - App background: `#0B1220` - Sidebar:
`#0F172A` - Surface: `#111C2E` - Elevated surface: `#172338` - Border:
`#26354B` - Primary text: `#E8EEF7` - Secondary text: `#91A0B7` - Accent
cyan: `#22D3EE` - Accent blue: `#3B82F6` - Success: `#22C55E` - Warning:
`#F59E0B` - Danger: `#EF4444` - AI accent: `#A78BFA`

Use these as a starting palette, not as a reason to add gradients
everywhere. Maintain contrast.

Typography: - Inter or a similar readable sans-serif. - Tabular numerals
for IDs, times and KPIs. - Page heading 22--28px. - Card heading
13--15px. - Dense table text 12--14px.

## 12. Responsive behaviour

-   Desktop: full sidebar, large map and right inspector.
-   Tablet: collapsible sidebar, inspector becomes drawer.
-   Mobile: map-first view, bottom sheet for selected train, simplified
    navigation. Do not force desktop-sized tables onto mobile.

## 13. UX states

Every page must include: - Loading skeleton. - Empty state with next
action. - Error state with retry. - Offline/stale data state. - Success
feedback after server confirmation. - Disabled state when required data
is missing.

## 14. UX copy rules

Use precise wording: - "Simulated train position" - "Proposed
maintenance block" - "Optimiser result" - "Requires authorised
operational review" Avoid: - "Live Indian Railways tracking" - "Safe
block approved by AI" - "Automatically authorised"

## 15. Settings page

- Show the authenticated user's name, email, role, and department from
  `/auth/me`.
- Show environment, health/readiness and migration state, connector backend,
  and scheduler defaults as read-only values from `/settings/system`.
- Show user creation and activation controls only to ADMIN users. Never render
  credentials or password hashes; explain that an administrator cannot
  deactivate their own account.
- Do not show preference or theme toggles unless those preferences are
  implemented and persisted.
