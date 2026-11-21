# 01 --- Product Requirements Document (PRD)

## 1. Product overview

RailSync is an AI-assisted railway maintenance planning and
block-scheduling decision-support platform. It brings maintenance
requests, railway section/asset information, train timetable and
simulated movement data, departmental resources and planning constraints
into one interface.

The platform helps a simulated railway planner answer: 1. Which
maintenance tasks should be handled first? 2. Which time windows are
candidates for maintenance? 3. Which tasks can share a common block? 4.
Which candidate schedules conflict with train movements, resources or
other work? 5. What changes when a task duration, train delay or
resource availability changes?

## 2. Problem statement

Railway maintenance is performed by multiple departments, including
Engineering, Traction and Signalling & Telecommunications (S&T).
Planning maintenance requires coordinating task urgency, asset
criticality, work duration, location, resource availability and train
operations. Information may be distributed across separate operational
and maintenance systems. A planner must identify suitable windows, avoid
incompatible overlaps and coordinate departments while minimising
disruption.

RailSync demonstrates a unified workflow using public reference data
where available and simulated operational data where internal government
systems are inaccessible.

## 3. Product vision

Provide a clear operational picture of a selected railway corridor and
generate explainable, constraint-aware maintenance schedule proposals
that a human planner can inspect, compare and approve within the
demonstration environment.

## 4. Goals

-   Display a geographical railway corridor with station nodes and
    railway track geometry.
-   Animate simulated trains along mapped track geometry.
-   Show train identity, route, next station, simulated speed, progress
    and delay.
-   Maintain assets and maintenance requests across Engineering,
    Traction and S&T.
-   Produce explainable maintenance priority scores.
-   Generate feasible candidate maintenance windows.
-   Optimise task-to-block assignments using explicit constraints.
-   Coordinate compatible tasks from multiple departments where the demo
    rules permit.
-   Detect and explain schedule conflicts.
-   Support what-if replanning and comparison of baseline vs optimised
    plans.
-   Provide human review, approval/rejection and audit history.
-   Show KPIs and exportable reports.
-   Clearly distinguish public, simulated, manual and derived data.

## 5. Non-goals

The academic prototype will NOT: - Connect to private TMS, SMMS, TDMS,
COA, FOIS, NTES, PRS or other restricted railway systems without formal
authorisation. - Claim to show actual live train positions. - Issue real
block permissions or operational instructions. - Interface with
signalling, interlocking, train control or safety-critical equipment. -
Guarantee railway safety or operational feasibility in the real
network. - Automatically approve or execute maintenance work. - Infer
official railway rules from incomplete public data. - Use an LLM as the
scheduling solver or safety authority.

## 6. Target users and roles

### 6.1 Planner / Control-room demo user

-   Views corridor traffic and maintenance demand.
-   Runs schedule optimisation.
-   Inspects conflicts and alternatives.
-   Submits a proposed plan for review.

### 6.2 Department coordinator

-   Creates and updates tasks for their department.
-   Adds work duration, asset, location, crew and equipment
    requirements.
-   Reviews assignments relevant to their department.

### 6.3 Reviewer / Approver

-   Reviews generated schedule and explanations.
-   Approves or rejects a proposal in the demo workflow.
-   Adds comments and records a decision.

### 6.4 Administrator

-   Manages users, reference data, simulation scenarios and system
    configuration.

Use role-based access control. For a single-user academic demo, seeded
demo accounts are acceptable, but backend permission checks must still
exist.

## 7. Primary user journeys

### Journey A --- Create a maintenance task

1.  User opens Maintenance.
2.  Selects railway section and asset.
3.  Enters department, defect category, severity, urgency, work duration
    and required resources.
4.  Saves the request.
5.  System validates fields and records provenance as `MANUAL_DEMO`.

### Journey B --- Prioritise tasks

1.  Planner opens AI Prioritisation.
2.  System scores eligible open tasks.
3.  User sees priority band, score, contributing factors and model/rule
    version.
4.  User can inspect why the task received its score.

### Journey C --- Generate a block plan

1.  Planner selects corridor, planning date/range and constraints.
2.  Backend loads open tasks, train movements, track sections and
    resource calendars.
3.  Priority engine provides task weights.
4.  CP-SAT optimiser proposes assignments.
5.  Independent validator checks the returned schedule against
    configured demo constraints.
6.  UI displays assigned tasks, unassigned tasks and conflict
    explanations.
7.  Planner saves the proposal as a draft.

### Journey D --- What-if simulation

1.  Planner selects a schedule.
2.  Changes a simulated train delay, task duration, resource
    availability or maintenance window.
3.  System creates a scenario copy.
4.  Optimiser runs again.
5.  UI compares baseline and scenario results.

### Journey E --- Review and approval

1.  Planner submits a schedule proposal.
2.  Reviewer inspects summary, assignments, conflicts and warnings.
3.  Reviewer approves or rejects with a comment.
4.  Audit event is recorded.
5.  Approval applies only to the prototype workflow; it is not a real
    railway permission.

## 8. Functional requirements

Priority: P0 = essential for successful demo; P1 = important; P2 =
stretch.

  -----------------------------------------------------------------------
  ID                      Requirement             Priority
  ----------------------- ----------------------- -----------------------
  FR-001                  User can view dashboard P0
                          KPIs and operational    
                          summary                 

  FR-002                  Map displays corridor   P0
                          railway geometry and    
                          station markers         

  FR-003                  Simulated trains move   P0
                          along route geometry,   
                          not straight-line       
                          random paths            

  FR-004                  Clicking a train opens  P0
                          a detail panel          

  FR-005                  Map displays track      P0
                          section status and      
                          maintenance overlays    

  FR-006                  User can create, edit   P0
                          and filter maintenance  
                          tasks                   

  FR-007                  Tasks support           P0
                          Engineering, Traction   
                          and S&T                 

  FR-008                  System computes an      P0
                          explainable priority    
                          score                   

  FR-009                  User can generate an    P0
                          optimised block         
                          schedule                

  FR-010                  Scheduler enforces      P0
                          configured              
                          track/time/resource     
                          constraints             

  FR-011                  System detects and      P0
                          explains conflicts      

  FR-012                  User can inspect        P0
                          unassigned tasks and    
                          reasons                 

  FR-013                  User can save and       P0
                          retrieve schedule       
                          versions                

  FR-014                  User can run a what-if  P1
                          scenario without        
                          overwriting baseline    

  FR-015                  Reviewer can            P1
                          approve/reject a draft  
                          schedule in demo        
                          workflow                

  FR-016                  Dashboard shows         P1
                          schedule utilisation    
                          and task completion     
                          KPIs                    

  FR-017                  User can export         P1
                          schedule as CSV         

  FR-018                  System records          P0
                          provenance and audit    
                          events                  

  FR-019                  UI displays             P0
                          data-mode/simulation    
                          disclaimer              

  FR-020                  User can start, pause,  P1
                          reset and change        
                          simulation speed        
  -----------------------------------------------------------------------

## 9. Non-functional requirements

-   **Usability:** primary dashboard should be understandable without
    training; high-density map information must have a legend.
-   **Performance:** dashboard API target under 1 second for seeded demo
    data; optimisation target under 10 seconds for the standard demo
    scenario. These are project targets, not guarantees.
-   **Reliability:** API errors must be handled; simulation must be
    deterministic when a seed is supplied.
-   **Maintainability:** separate routers, services, repositories,
    schemas and domain models.
-   **Security:** environment variables for secrets; hashed passwords;
    role checks; input validation; CORS allowlist.
-   **Auditability:** schedule run, model version, input scenario and
    approval actions recorded.
-   **Accessibility:** keyboard-accessible controls, adequate contrast,
    labels and non-colour status indicators.
-   **Data integrity:** foreign keys, unique constraints, timestamps and
    source provenance.

## 10. Dashboard requirements --- live railway map

The map is a first-class product feature.

### Map content

-   Railway line geometry from permitted
    OpenStreetMap/OpenRailwayMap-derived data or a prepared local
    GeoJSON corridor.
-   Station markers with name and station code where sourced.
-   Train markers oriented along the route direction where practical.
-   Track sections coloured by demo status: normal, occupied,
    maintenance, restricted.
-   Maintenance task markers and selected worksite highlight.
-   Selected corridor bounds and fit-to-route action.
-   Legend and layer toggles.

### Train movement

-   Each simulated train has a route consisting of ordered coordinates
    and/or ordered track edges.
-   Backend simulation stores route progress and simulation timestamp.
-   Frontend interpolates the train position between adjacent
    coordinates based on progress.
-   Position must remain on the route geometry.
-   Controls: play/pause, reset, speed multiplier and time scrubber.
-   On click: train number, service type, origin, destination,
    current/next station, simulated speed, scheduled time, simulated
    delay and data badge.
-   Show a visible `SIMULATED` badge.

### Map fallback

If external map tiles or network geometry are unavailable, load a
committed local GeoJSON corridor and use a neutral map background. The
app must still run offline for the demo.

## 11. Acceptance criteria

A release is accepted when: - A clean install can start frontend,
backend and database using documented commands. - Database migrations
and seed command work. - Dashboard displays non-empty seeded data. - Map
renders track geometry and station nodes. - At least three simulated
trains visibly move along their route geometry. - Train positions can be
paused, resumed and reset. - User can create maintenance requests for
all three departments. - Priority score is accompanied by factor-level
explanation. - Optimisation produces a schedule or a clear
infeasibility/unassigned explanation. - Independent validation reports
no hard-constraint violations in a returned feasible schedule. -
Conflicts are visible and explained. - A what-if run does not mutate the
baseline schedule. - All simulated content is labelled. - Tests cover
priority calculation, schedule validation, map route progress and core
API contracts.

## 12. Demo scenario

Use a fictionalised demonstration corridor inspired by a real region
only if its public route geometry and station data are properly sourced.
Otherwise use a clearly named synthetic corridor.

Seed: - 6--12 stations. - 5--10 track sections. - 8--15 trains. - 20--40
maintenance tasks across three departments. - 3--6 crews/resources. -
Several maintenance windows. - At least 3 deliberate conflict cases. -
At least 2 compatible cross-department task pairs.

The demo must include one scenario where the optimiser improves the plan
and one scenario where a task remains unassigned because no feasible
slot exists.
