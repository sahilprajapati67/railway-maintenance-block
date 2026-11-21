"""Pure feature extraction for RailSync priority scoring."""

from datetime import datetime
from typing import Any


SEVERITY_NORMALIZATION = {"LOW": 0.0, "MEDIUM": 1 / 3, "HIGH": 2 / 3, "CRITICAL": 1.0}
CRITICALITY_NORMALIZATION = {"LOW": 0.0, "MEDIUM": 1 / 3, "HIGH": 2 / 3, "CRITICAL": 1.0}
URGENCY_NORMALIZATION = {"ROUTINE": 0.0, "SOON": 1 / 3, "URGENT": 2 / 3, "IMMEDIATE": 1.0}


def derive_impact(train_run_count: int) -> tuple[str, float]:
    if train_run_count <= 0:
        return "LOW", 0.0
    if train_run_count <= 2:
        return "MEDIUM", 0.5
    return "HIGH", 1.0


def effective_condition_score(condition_score: float | None) -> tuple[float, bool]:
    if condition_score is None:
        return 50.0, True
    return float(condition_score), False


def extract_features(
    task: dict[str, Any],
    asset: dict[str, Any],
    as_of: datetime,
    train_run_count: int,
    overdue_cap_days: int = 30,
) -> dict[str, Any]:
    severity = str(task.get("severity", "LOW")).upper()
    criticality = str(asset.get("criticality", "LOW")).upper()
    urgency = str(task.get("urgency", "ROUTINE")).upper()
    due_at = task.get("due_at")
    days_overdue = 0
    if due_at is not None:
        due_value = due_at if isinstance(due_at, datetime) else datetime.fromisoformat(str(due_at))
        days_overdue = max(0, (as_of.date() - due_value.date()).days)
    capped_overdue = min(days_overdue, overdue_cap_days)

    impact_band, impact_normalized = derive_impact(train_run_count)
    condition_score, null_substituted = effective_condition_score(asset.get("condition_score"))

    return {
        "severity": severity,
        "severity_normalized": SEVERITY_NORMALIZATION.get(severity, 0.0),
        "asset_criticality": criticality,
        "asset_criticality_normalized": CRITICALITY_NORMALIZATION.get(criticality, 0.0),
        "urgency": urgency,
        "urgency_normalized": URGENCY_NORMALIZATION.get(urgency, 0.0),
        "days_overdue": days_overdue,
        "days_overdue_capped": capped_overdue,
        "overdue_normalized": capped_overdue / overdue_cap_days,
        "operational_impact": impact_band,
        "operational_impact_normalized": impact_normalized,
        "operational_impact_train_run_count": train_run_count,
        "condition_score": condition_score,
        "null_substituted": null_substituted,
        "asset_health_deficit": 100.0 - condition_score,
        "estimated_duration_minutes": float(task.get("estimated_duration_minutes") or 0),
    }
