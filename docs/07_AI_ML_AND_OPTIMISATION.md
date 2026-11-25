# 07 --- AI, Machine Learning and Optimisation Design

## 1. Guiding principle

Use the right technique for each problem: - Rules for transparent
business constraints. - Machine learning for prediction/ranking when
labelled data exists. - Constraint optimisation for assigning tasks to
time windows. - LLM only for natural-language explanation or querying
structured results, as an optional extension.

Do not use an LLM to decide railway safety, invent train positions or
replace the constraint solver.

## 2. Maintenance priority engine

### 2.1 Inputs

Candidate features: - `severity`: LOW, MEDIUM, HIGH, CRITICAL -
`urgency`: ROUTINE, SOON, URGENT, IMMEDIATE - `asset_criticality`: LOW,
MEDIUM, HIGH, CRITICAL - `days_overdue`: non-negative numeric -
`operational_impact`: LOW, MEDIUM, HIGH - `condition_score`: optional
0--100 with documented direction - `estimated_duration_minutes` -
`department` - `defect_category`

Avoid using department identity as a proxy for importance. If department
is included in a model, evaluate bias and justify it.

### 2.2 First version: explainable weighted score

Implement a deterministic score first, with documented configurable
weights. Example starting weights: - severity: 30% - asset criticality:
25% - urgency: 20% - overdue factor: 15% - operational impact: 10%

Map categories to numeric values consistently. Cap overdue contribution
so one very old routine task does not automatically outrank an immediate
critical defect. The score is a planning aid, not a safety assessment.

Example:
`score = 0.30*severity_norm + 0.25*criticality_norm + 0.20*urgency_norm + 0.15*overdue_norm + 0.10*impact_norm`

All normalised features are in \[0,100\]. Return: - score 0--100 - band:
LOW 0--24, MEDIUM 25--49, HIGH 50--74, CRITICAL 75--100 (configurable) -
factor values and contribution - model type and version

### 2.3 ML version

Only train an ML classifier if you have a defensible target label. For
academic demonstration, generate a synthetic labelled dataset from a
documented rule policy, then clearly disclose that labels are synthetic.
This demonstrates the pipeline but does not prove real railway
predictive validity.

Suggested baseline: - scikit-learn Pipeline - ColumnTransformer -
OneHotEncoder for categorical features - StandardScaler for numeric
features if needed - RandomForestClassifier or
HistGradientBoostingClassifier - train/validation/test split with fixed
random seed - class weighting if imbalance exists - joblib model
artifact

Evaluate: - macro F1 - per-class precision/recall - confusion matrix -
calibration if displaying probabilities - feature importance or
permutation importance

Do not report accuracy alone. Do not call synthetic-label performance
real-world accuracy.

### 2.4 Explanation

For `RULE_BASED` results, explain the weighted rule score with its unscaled
factor contributions; each contribution remains within that rule's configured
cap, and the contributions sum to the rule score. For `ML` results, return the
model's predicted band and its expected class-midpoint score on a 0–100 scale:
sum(class probability × representative value), using LOW 12.5, MEDIUM 37,
HIGH 62, and CRITICAL 87.5. Do not present rule contributions as ML
contributions. Return the independent, unscaled rule result in a clearly
labelled `rule_reference` block, and keep synthetic-training disclosure in a
separate `notices` field, never among factors.

Never fabricate explanations that do not match the model output. Example
rule-based explanation: "Critical priority because the defect severity is
critical, the asset is highly critical, and the task is overdue by 9 days."

## 3. Optional train delay prediction

This is a stretch feature, not a prerequisite for the core scheduler.

Potential target: - predicted arrival delay in minutes at a selected
station. Features: - historical delay at preceding station - train
category - time-of-day bucket - day-of-week - route segment - scheduled
dwell time - simulated congestion indicator

Baseline: - median historical delay by category/segment/time bucket.
ML: - RandomForestRegressor or HistGradientBoostingRegressor.

Metrics: - MAE - RMSE - error distribution by train category - baseline
comparison

If no trustworthy historical dataset is available, use a simulation rule
and label the output as simulated forecast, not trained ML prediction.

## 4. Block scheduling with OR-Tools CP-SAT

### 4.1 Inputs

-   Maintenance tasks with priority weight and duration.
-   Track sections and compatible work zones.
-   Candidate planning horizon.
-   Train occupancy windows.
-   Safety buffers configured for the demo.
-   Crew/equipment availability.
-   Task dependencies and compatibility.
-   Candidate maintenance windows.

### 4.2 Variables

For each task `i` and candidate slot `j`: - Boolean `x[i,j]`: task i is
assigned to slot j. - Optional start/end variables if flexible start
times are modelled. - Optional interval variables for tasks and
resources.

### 4.3 Hard constraints

-   At most one assignment per task.
-   Task must fit in selected window.
-   Same protected section cannot have incompatible overlapping
    maintenance.
-   No overlap with train occupancy intervals plus configured buffer.
-   Resource capacity cannot be exceeded.
-   Task must use a valid section and eligible department resource.
-   Compatible multi-department tasks may share a block only if all
    compatibility conditions pass.
-   Respect earliest start and latest finish where supplied.

### 4.4 Soft objective

Maximise: - priority-weighted tasks scheduled - overdue/critical task
coverage

Minimise: - train disruption proxy - number of distinct blocks -
schedule fragmentation - unnecessary resource changes

All CP-SAT coefficients must be integers. Scale decimal weights to
integers and document the scale.

### 4.5 Solver statuses

Handle all statuses: - `OPTIMAL`: optimal solution proven. - `FEASIBLE`:
valid solution found, optimality not proven. - `INFEASIBLE`: no solution
satisfies model constraints. - `UNKNOWN`: no conclusive result within
limits. - `MODEL_INVALID`: model construction error.

Never display an infeasible or unknown run as a successful schedule.

### 4.6 Independent validator

After solver returns, validate assignments independently in ordinary
Python: - interval boundaries - train overlap - section compatibility -
resource capacity - duplicate task assignment - window fit -
task/section consistency

If hard violations exist, mark run invalid and do not present it as a
valid proposed schedule.

### 4.7 Unassigned task explanations

Return reason codes where determinable: - `NO_CANDIDATE_WINDOW` -
`TRAIN_OCCUPANCY` - `RESOURCE_UNAVAILABLE` - `DURATION_EXCEEDS_WINDOW` -
`SECTION_CONFLICT` - `INCOMPATIBLE_TASKS` - `SOLVER_LIMIT_REACHED` -
`OPTIMISER_TRADEOFF` - `UNKNOWN`

First preserve a determinable single-task blocker such as no feasible window,
an unavailable eligible resource, or a duration that exceeds every window.
For tasks that are individually feasible, test with the independent
validator whether they can be added while every existing assignment remains
fixed. If they cannot be added and CP-SAT proves `OPTIMAL`, report
`OPTIMISER_TRADEOFF`. If they can be added and the status is `FEASIBLE`,
report `SOLVER_LIMIT_REACHED`. Bound each independent addability check to
50 ms; if it expires, report `UNKNOWN` rather than delaying the schedule
run without limit. If they can be added despite an `OPTIMAL` status, raise
an explicit solver-consistency error. If addability or a joint blocker
cannot be determined, report `UNKNOWN`. Do not infer these outcomes from
an invalid schedule. Avoid claiming one exact cause if multiple
constraints jointly prevent assignment.

## 5. Multi-department coordination

Create compatibility rules explicitly: - Different tasks may share a
block if their section/location and worksite access are compatible. -
Department resources must be available. - Combined duration may be the
maximum duration only if tasks truly run in parallel and do not share
exclusive resources; otherwise model sequencing. - Do not assume all
Engineering, Traction and S&T tasks can share one block. - Keep a
compatibility matrix/configuration that can be edited for demo
scenarios.

## 6. What-if analysis

A what-if run must: 1. Copy the input scenario and baseline run
reference. 2. Apply one or more scenario changes. 3. Re-run the same
priority/optimisation pipeline. 4. Store a separate result. 5. Compare
assigned tasks, start/end times, conflicts and objective value. 6.
Preserve baseline unchanged.

Supported scenario changes: - train delay adjustment - task duration
change - resource unavailable - maintenance window closed - task
priority feature change

## 7. Model governance

Store: - model name - version - training date - feature schema version -
training dataset provenance - synthetic/real label - evaluation
metrics - artifact checksum

Provide a baseline rule-based fallback if the ML artifact is missing.

## 8. Evaluation plan

Use at least three test scenarios: 1. Normal traffic: multiple feasible
blocks. 2. Disrupted traffic: train delay closes a candidate window. 3.
Resource shortage: at least one high-priority task remains unassigned.

Compare: - manual baseline schedule created for demo - optimiser
schedule - number of scheduled tasks - priority-weighted coverage -
block count - simulated disruption proxy - conflict count - solver
runtime

Use only measured results from actual project runs in the final report.
Never invent performance improvements.
