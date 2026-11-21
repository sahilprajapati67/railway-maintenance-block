"""add_check_constraints_for_status_enums

Revision ID: e76fd6f4e5b9
Revises: c648b7e56820
Create Date: 2026-11-20 22:10:35.544657

"""
from typing import Sequence, Union

from alembic import op

# revision identifiers, used by Alembic.
revision: str = 'e76fd6f4e5b9'
down_revision: Union[str, Sequence[str], None] = 'c648b7e56820'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema with strict CHECK constraints on status/type/severity columns."""
    op.create_check_constraint(
        "chk_department_code_valid",
        "departments",
        "code IN ('ENG', 'TRD', 'SNT')",
    )
    op.create_check_constraint(
        "chk_user_role_valid",
        "users",
        "role IN ('ADMIN', 'PLANNER', 'DEPARTMENT_COORDINATOR', 'REVIEWER')",
    )
    op.create_check_constraint(
        "chk_stations_data_source_type",
        "stations",
        "data_source_type IN ('PUBLIC_REFERENCE', 'SIMULATED', 'MANUAL_DEMO', 'DERIVED')",
    )
    op.create_check_constraint(
        "chk_corridors_data_source_type",
        "corridors",
        "data_source_type IN ('PUBLIC_REFERENCE', 'SIMULATED', 'MANUAL_DEMO', 'DERIVED')",
    )
    op.create_check_constraint(
        "chk_section_status_valid",
        "railway_sections",
        "status IN ('NORMAL', 'OCCUPIED', 'MAINTENANCE', 'RESTRICTED')",
    )
    op.create_check_constraint(
        "chk_sections_data_source_type",
        "railway_sections",
        "data_source_type IN ('PUBLIC_REFERENCE', 'SIMULATED', 'MANUAL_DEMO', 'DERIVED')",
    )
    op.create_check_constraint(
        "chk_asset_type_valid",
        "assets",
        "asset_type IN ('TRACK', 'BRIDGE', 'OHE', 'SIGNAL', 'TRACK_CIRCUIT', 'COMMUNICATION')",
    )
    op.create_check_constraint(
        "chk_asset_criticality_valid",
        "assets",
        "criticality IN ('LOW', 'MEDIUM', 'HIGH', 'CRITICAL')",
    )
    op.create_check_constraint(
        "chk_assets_data_source_type",
        "assets",
        "data_source_type IN ('PUBLIC_REFERENCE', 'SIMULATED', 'MANUAL_DEMO', 'DERIVED')",
    )
    op.create_check_constraint(
        "chk_train_type_valid",
        "trains",
        "train_type IN ('EXPRESS', 'PASSENGER', 'SUBURBAN', 'GOODS', 'DEMO')",
    )
    op.create_check_constraint(
        "chk_trains_data_source_type",
        "trains",
        "data_source_type IN ('PUBLIC_REFERENCE', 'SIMULATED', 'MANUAL_DEMO', 'DERIVED')",
    )
    op.create_check_constraint(
        "chk_routes_data_source_type",
        "routes",
        "data_source_type IN ('PUBLIC_REFERENCE', 'SIMULATED', 'MANUAL_DEMO', 'DERIVED')",
    )
    op.create_check_constraint(
        "chk_route_edge_direction_valid",
        "route_edges",
        "direction IN ('UP', 'DOWN', 'BOTH', 'NA')",
    )
    op.create_check_constraint(
        "chk_train_run_status_valid",
        "train_runs",
        "status IN ('SCHEDULED', 'RUNNING', 'COMPLETED', 'CANCELLED')",
    )
    op.create_check_constraint(
        "chk_train_runs_data_source_type",
        "train_runs",
        "data_source_type IN ('PUBLIC_REFERENCE', 'SIMULATED', 'MANUAL_DEMO', 'DERIVED')",
    )
    op.create_check_constraint(
        "chk_train_snapshots_data_source_type",
        "train_position_snapshots",
        "data_source_type IN ('PUBLIC_REFERENCE', 'SIMULATED', 'MANUAL_DEMO', 'DERIVED')",
    )
    op.create_check_constraint(
        "chk_task_severity_valid",
        "maintenance_tasks",
        "severity IN ('LOW', 'MEDIUM', 'HIGH', 'CRITICAL')",
    )
    op.create_check_constraint(
        "chk_task_urgency_valid",
        "maintenance_tasks",
        "urgency IN ('ROUTINE', 'SOON', 'URGENT', 'IMMEDIATE')",
    )
    op.create_check_constraint(
        "chk_task_status_valid",
        "maintenance_tasks",
        "status IN ('OPEN', 'ASSESSED', 'SCHEDULED', 'IN_PROGRESS', 'COMPLETED', 'CANCELLED')",
    )
    op.create_check_constraint(
        "chk_tasks_data_source_type",
        "maintenance_tasks",
        "data_source_type IN ('PUBLIC_REFERENCE', 'SIMULATED', 'MANUAL_DEMO', 'DERIVED')",
    )
    op.create_check_constraint(
        "chk_resource_type_valid",
        "resources",
        "resource_type IN ('CREW', 'EQUIPMENT', 'VEHICLE')",
    )
    op.create_check_constraint(
        "chk_resource_capacity_positive",
        "resources",
        "capacity > 0",
    )
    op.create_check_constraint(
        "chk_resources_data_source_type",
        "resources",
        "data_source_type IN ('PUBLIC_REFERENCE', 'SIMULATED', 'MANUAL_DEMO', 'DERIVED')",
    )
    op.create_check_constraint(
        "chk_resource_availability_status_valid",
        "resource_availability",
        "availability_status IN ('AVAILABLE', 'UNAVAILABLE', 'ASSIGNED')",
    )
    op.create_check_constraint(
        "chk_block_type_valid",
        "maintenance_blocks",
        "block_type IN ('CANDIDATE', 'PROPOSED', 'APPROVED_DEMO')",
    )
    op.create_check_constraint(
        "chk_block_status_valid",
        "maintenance_blocks",
        "status IN ('AVAILABLE', 'PROPOSED', 'APPROVED', 'CANCELLED')",
    )
    op.create_check_constraint(
        "chk_blocks_data_source_type",
        "maintenance_blocks",
        "data_source_type IN ('PUBLIC_REFERENCE', 'SIMULATED', 'MANUAL_DEMO', 'DERIVED')",
    )
    op.create_check_constraint(
        "chk_priority_band_valid",
        "priority_results",
        "priority_band IN ('LOW', 'MEDIUM', 'HIGH', 'CRITICAL')",
    )
    op.create_check_constraint(
        "chk_priority_model_type_valid",
        "priority_results",
        "model_type IN ('RULE_BASED', 'ML')",
    )
    op.create_check_constraint(
        "chk_schedule_run_status_valid",
        "schedule_runs",
        "status IN ('QUEUED', 'RUNNING', 'OPTIMAL', 'FEASIBLE', 'INFEASIBLE', 'UNKNOWN', 'FAILED')",
    )
    op.create_check_constraint(
        "chk_assignment_validation_status_valid",
        "schedule_assignments",
        "validation_status IN ('VALID', 'INVALID', 'WARNING')",
    )
    op.create_check_constraint(
        "chk_conflict_severity_valid",
        "scheduling_conflicts",
        "severity IN ('WARNING', 'CRITICAL')",
    )
    op.create_check_constraint(
        "chk_conflict_status_valid",
        "scheduling_conflicts",
        "status IN ('OPEN', 'RESOLVED', 'DISMISSED')",
    )
    op.create_check_constraint(
        "chk_approval_decision_valid",
        "approvals",
        "decision IN ('APPROVED', 'REJECTED', 'CHANGES_REQUESTED')",
    )
    op.create_check_constraint(
        "chk_alert_category_valid",
        "alerts",
        "category IN ('TRAIN_DELAY_BLOCK_IMPACT', 'RESOURCE_SHORTAGE', 'OVERDUE_CRITICAL_TASK', 'BLOCK_CONFLICT', 'LOW_UTILISATION', 'SOLVER_INFEASIBLE')",
    )
    op.create_check_constraint(
        "chk_alert_severity_valid",
        "alerts",
        "severity IN ('WARNING', 'CRITICAL')",
    )
    op.create_check_constraint(
        "chk_alert_status_valid",
        "alerts",
        "status IN ('OPEN', 'ACKNOWLEDGED', 'RESOLVED')",
    )
    op.create_check_constraint(
        "chk_alerts_data_source_type",
        "alerts",
        "data_source_type IN ('PUBLIC_REFERENCE', 'SIMULATED', 'MANUAL_DEMO', 'DERIVED')",
    )


def downgrade() -> None:
    """Drop all CHECK constraints."""
    constraints = [
        ("departments", "chk_department_code_valid"),
        ("users", "chk_user_role_valid"),
        ("stations", "chk_stations_data_source_type"),
        ("corridors", "chk_corridors_data_source_type"),
        ("railway_sections", "chk_section_status_valid"),
        ("railway_sections", "chk_sections_data_source_type"),
        ("assets", "chk_asset_type_valid"),
        ("assets", "chk_asset_criticality_valid"),
        ("assets", "chk_assets_data_source_type"),
        ("trains", "chk_train_type_valid"),
        ("trains", "chk_trains_data_source_type"),
        ("routes", "chk_routes_data_source_type"),
        ("route_edges", "chk_route_edge_direction_valid"),
        ("train_runs", "chk_train_run_status_valid"),
        ("train_runs", "chk_train_runs_data_source_type"),
        ("train_position_snapshots", "chk_train_snapshots_data_source_type"),
        ("maintenance_tasks", "chk_task_severity_valid"),
        ("maintenance_tasks", "chk_task_urgency_valid"),
        ("maintenance_tasks", "chk_task_status_valid"),
        ("maintenance_tasks", "chk_tasks_data_source_type"),
        ("resources", "chk_resource_type_valid"),
        ("resources", "chk_resource_capacity_positive"),
        ("resources", "chk_resources_data_source_type"),
        ("resource_availability", "chk_resource_availability_status_valid"),
        ("maintenance_blocks", "chk_block_type_valid"),
        ("maintenance_blocks", "chk_block_status_valid"),
        ("maintenance_blocks", "chk_blocks_data_source_type"),
        ("priority_results", "chk_priority_band_valid"),
        ("priority_results", "chk_priority_model_type_valid"),
        ("schedule_runs", "chk_schedule_run_status_valid"),
        ("schedule_assignments", "chk_assignment_validation_status_valid"),
        ("scheduling_conflicts", "chk_conflict_severity_valid"),
        ("scheduling_conflicts", "chk_conflict_status_valid"),
        ("approvals", "chk_approval_decision_valid"),
        ("alerts", "chk_alert_category_valid"),
        ("alerts", "chk_alert_severity_valid"),
        ("alerts", "chk_alert_status_valid"),
        ("alerts", "chk_alerts_data_source_type"),
    ]
    for table_name, constraint_name in reversed(constraints):
        op.drop_constraint(constraint_name, table_name, type_="check")
