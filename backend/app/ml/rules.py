"""Deterministic priority-rules-v1 scoring."""

from typing import Mapping


RULE_WEIGHTS = {
    "severity": 30,
    "asset_criticality": 25,
    "urgency": 20,
    "overdue": 15,
    "impact": 10,
}


def priority_band(score: float) -> str:
    if score >= 75:
        return "CRITICAL"
    if score >= 50:
        return "HIGH"
    if score >= 25:
        return "MEDIUM"
    return "LOW"


def score_task(features: Mapping[str, object], weights: Mapping[str, int] | None = None) -> dict:
    weights = dict(weights or RULE_WEIGHTS)
    factor_values = [
        ("severity", str(features["severity"]), float(features["severity_normalized"]),
         f"Severity {features['severity']}"),
        ("asset_criticality", str(features["asset_criticality"]),
         float(features["asset_criticality_normalized"]),
         f"Asset criticality {features['asset_criticality']}"),
        ("urgency", str(features["urgency"]), float(features["urgency_normalized"]),
         f"Urgency {features['urgency']}"),
        ("overdue", f"{features['days_overdue_capped']} days",
         float(features["overdue_normalized"]),
         f"{features['days_overdue_capped']} overdue days (capped at 30)"),
        ("impact", str(features["operational_impact"]),
         float(features["operational_impact_normalized"]),
         f"{features['operational_impact_train_run_count']} train run(s): DERIVED operational impact {features['operational_impact']}"),
    ]

    factors = []
    for factor, value, normalized, reason in factor_values:
        contribution = round(normalized * float(weights[factor]), 2)
        factors.append({
            "factor": factor,
            "value": value,
            "normalized_value": round(normalized, 4),
            "contribution": contribution,
            "reason": reason,
        })

    score = round(sum(float(item["contribution"]) for item in factors), 2)
    difference = round(score - sum(float(item["contribution"]) for item in factors), 2)
    if difference:
        factors[-1]["contribution"] = round(float(factors[-1]["contribution"]) + difference, 2)
    score = round(sum(float(item["contribution"]) for item in factors), 2)
    score = max(0.0, min(100.0, score))

    explanation = list(factors)
    if bool(features.get("null_substituted")):
        explanation.append({
            "factor": "condition_score",
            "value": "NULL substituted with 50",
            "normalized_value": 50.0,
            "contribution": 0.0,
            "reason": "condition_score is NULL; 50 was substituted and flagged (DERIVED ML-only health deficit)",
        })
    return {"score": score, "priority_band": priority_band(score), "factors": explanation}
