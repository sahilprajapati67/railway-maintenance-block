"""Seeded synthetic labelled data for priority model experimentation."""

import numpy as np
import pandas as pd


FEATURE_COLUMNS = [
    "severity_normalized",
    "asset_criticality_normalized",
    "urgency_normalized",
    "overdue_normalized",
    "operational_impact_normalized",
    "asset_health_deficit",
    "estimated_duration_minutes",
]


def generate_synthetic_dataset(rows: int = 2400, seed: int = 4242) -> pd.DataFrame:
    rng = np.random.default_rng(seed)
    severity = rng.integers(0, 4, rows)
    criticality = rng.integers(0, 4, rows)
    urgency = rng.integers(0, 4, rows)
    overdue = rng.beta(1.2, 3.0, rows)
    impact = rng.integers(0, 3, rows) / 2.0
    health_deficit = rng.integers(0, 101, rows)
    duration = rng.integers(30, 1441, rows)

    raw = (
        severity / 3 * 30
        + criticality / 3 * 25
        + urgency / 3 * 20
        + overdue * 15
        + impact * 10
    )
    labels = raw
    labels += np.where((severity == 3) & (impact == 1.0), 8.0, 0.0)
    labels += np.where((urgency == 3) & (criticality >= 2), 5.0, 0.0)
    labels += rng.normal(0.0, 3.5, rows)
    labels = np.clip(labels, 0, 100)
    bands = np.where(labels >= 75, "CRITICAL",
                     np.where(labels >= 50, "HIGH",
                              np.where(labels >= 25, "MEDIUM", "LOW")))

    return pd.DataFrame({
        "severity_normalized": severity / 3,
        "asset_criticality_normalized": criticality / 3,
        "urgency_normalized": urgency / 3,
        "overdue_normalized": overdue,
        "operational_impact_normalized": impact,
        "asset_health_deficit": health_deficit,
        "estimated_duration_minutes": duration,
        "priority_band": bands,
        "synthetic_label": "synthetic labels",
    })
