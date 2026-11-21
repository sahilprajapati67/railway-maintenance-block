"""Maintenance priority scoring, persistence, and ML fallback."""

import hashlib
import json
import os
import uuid
from datetime import datetime, timezone

import joblib
import pandas as pd
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.config import settings
from app.ml.features import extract_features
from app.ml.rules import priority_band, score_task
from app.ml.synthetic_data import FEATURE_COLUMNS
from app.models.entities import (
    AuditLog,
    MaintenanceTask,
    PriorityResult,
    RouteEdge,
    SimulationScenario,
    TrainRun,
)


def sha256(path: str) -> str:
    digest = hashlib.sha256()
    with open(path, "rb") as handle:
        for chunk in iter(lambda: handle.read(65536), b""):
            digest.update(chunk)
    return digest.hexdigest()


class PriorityService:
    def __init__(self, db: Session) -> None:
        self.db = db

    def resolve_as_of(self, requested: datetime | None) -> datetime:
        if requested is not None:
            return requested
        scenario = self.db.execute(
            select(SimulationScenario)
            .where(SimulationScenario.is_active.is_(True))
            .order_by(SimulationScenario.created_at.desc())
        ).scalar_one_or_none()
        if scenario is None:
            raise LookupError("No active simulation scenario")
        return scenario.simulation_start_at

    def impact_count(self, section_id: uuid.UUID, as_of: datetime) -> int:
        stmt = (
            select(func.count(func.distinct(TrainRun.id)))
            .join(RouteEdge, RouteEdge.route_id == TrainRun.route_id)
            .where(RouteEdge.section_id == section_id)
            .where(TrainRun.service_date == as_of.date())
            .where(TrainRun.status != "CANCELLED")
        )
        return int(self.db.scalar(stmt) or 0)

    def _valid_artifact(self) -> tuple[object | None, dict | None]:
        model_dir = settings.priority_model_dir
        if not os.path.isabs(model_dir):
            model_dir = os.path.abspath(os.path.join(os.getcwd(), model_dir))
        artifact_path = os.path.join(model_dir, "priority_model.joblib")
        metadata_path = os.path.join(model_dir, "priority_model_metadata.json")
        if not os.path.isfile(artifact_path) or not os.path.isfile(metadata_path):
            return None, None
        try:
            with open(metadata_path, "r", encoding="utf-8") as handle:
                metadata = json.load(handle)
            expected = metadata.get("artifact_checksum")
            if not expected or sha256(artifact_path) != expected:
                return None, None
            return joblib.load(artifact_path), metadata
        except (OSError, json.JSONDecodeError, EOFError):
            return None, None

    def score(self, task: MaintenanceTask, as_of: datetime) -> dict:
        asset = task.asset
        train_count = self.impact_count(task.section_id, as_of)
        features = extract_features(
            {
                "severity": task.severity,
                "urgency": task.urgency,
                "due_at": task.due_at,
                "estimated_duration_minutes": task.estimated_duration_minutes,
            },
            {
                "criticality": asset.criticality,
                "condition_score": float(asset.condition_score) if asset.condition_score is not None else None,
            },
            as_of,
            train_count,
            settings.priority_overdue_cap_days,
        )
        rule_result = score_task(features, settings.priority_rule_weights)

        model, metadata = self._valid_artifact()
        if model is None:
            explanation = rule_result["factors"]
            return {
                "score": rule_result["score"],
                "priority_band": rule_result["priority_band"],
                "model_type": "RULE_BASED",
                "model_version": "priority-rules-v1",
                "feature_values": features,
                "explanation": explanation,
                "synthetic_disclosure": None,
            }

        frame = pd.DataFrame([{column: features.get(column, 0.0) for column in FEATURE_COLUMNS}])
        predicted = str(model.predict(frame)[0])
        probabilities = model.predict_proba(frame)[0]
        class_names = list(model.classes_)
        midpoints = {"LOW": 12.5, "MEDIUM": 37.0, "HIGH": 62.0, "CRITICAL": 87.5}
        ml_score = round(sum(midpoints.get(name, 50.0) * float(prob) for name, prob in zip(class_names, probabilities)), 2)
        ml_score = max(0.0, min(100.0, ml_score))
        ml_band = priority_band(ml_score)
        if predicted in {"LOW", "MEDIUM", "HIGH", "CRITICAL"}:
            ml_band = predicted

        rule_score = float(rule_result["score"])
        scaled_factors = []
        for factor in rule_result["factors"]:
            scaled = factor.copy()
            scaled["contribution"] = round(
                float(factor["contribution"]) * ml_score / rule_score
                if rule_score
                else 0.0,
                2,
            )
            scaled_factors.append(scaled)
        difference = round(ml_score - sum(float(item["contribution"]) for item in scaled_factors), 2)
        if scaled_factors:
            scaled_factors[-1]["contribution"] = round(float(scaled_factors[-1]["contribution"]) + difference, 2)

        disclosure = "Synthetic-label experimental model; results are not more accurate than rules."
        scaled_factors.append({
            "factor": "synthetic_disclosure",
            "value": "SIMULATED",
            "normalized_value": 0.0,
            "contribution": 0.0,
            "reason": disclosure,
        })
        features["synthetic_labels"] = True
        features["model_disclosure"] = "synthetic labels"
        return {
            "score": ml_score,
            "priority_band": ml_band,
            "model_type": "ML",
            "model_version": str(metadata.get("model_version", "priority-synthetic-v1")),
            "feature_values": features,
            "explanation": scaled_factors,
            "synthetic_disclosure": "synthetic labels",
        }

    def run(
        self,
        task_ids: list[uuid.UUID] | None,
        as_of_requested: datetime | None,
        actor,
    ) -> list[dict]:
        as_of = self.resolve_as_of(as_of_requested)
        stmt = select(MaintenanceTask).where(
            MaintenanceTask.status.in_(["OPEN", "ASSESSED"])
        )
        if task_ids:
            stmt = stmt.where(MaintenanceTask.id.in_(task_ids))
        tasks = list(self.db.execute(stmt).scalars().all())
        results = []
        for task in tasks:
            scored = self.score(task, as_of)
            result = PriorityResult(
                task_id=task.id,
                score=scored["score"],
                priority_band=scored["priority_band"],
                model_type=scored["model_type"],
                model_version=scored["model_version"],
                feature_values=scored["feature_values"],
                explanation={
                    "factors": scored["explanation"],
                    "as_of": as_of.isoformat(),
                    "synthetic_disclosure": scored["synthetic_disclosure"],
                },
            )
            self.db.add(result)
            self.db.flush()
            results.append({
                "id": result.id,
                "task_id": task.id,
                "task_code": task.task_code,
                "title": task.title,
                "department_id": task.department_id,
                "department_code": task.department.code,
                "department_name": task.department.name,
                "score": scored["score"],
                "priority_band": scored["priority_band"],
                "model_type": scored["model_type"],
                "model_version": scored["model_version"],
                "feature_values": scored["feature_values"],
                "explanation": scored["explanation"],
                "as_of": as_of.isoformat(),
                "synthetic_disclosure": scored["synthetic_disclosure"],
                "data_status": "SIMULATED",
                "created_at": result.created_at,
            })
        self.db.add(AuditLog(
            actor_user_id=actor.id,
            action="AI_PRIORITISATION_RUN",
            entity_type="PriorityResult",
            entity_id=None,
            before_data=None,
            after_data={
                "as_of": as_of.isoformat(),
                "task_ids": [str(task.id) for task in tasks],
                "result_count": len(results),
                "data_status": "SIMULATED",
            },
        ))
        self.db.commit()
        return results

    def latest_for_task(self, task_id: uuid.UUID) -> PriorityResult | None:
        return self.db.execute(
            select(PriorityResult)
            .where(PriorityResult.task_id == task_id)
            .order_by(PriorityResult.created_at.desc())
        ).scalars().first()

    def list_results(
        self,
        department_id: uuid.UUID | None,
        priority_band: str | None,
        page: int,
        page_size: int,
    ) -> tuple[list[PriorityResult], int]:
        stmt = select(PriorityResult).join(
            MaintenanceTask, MaintenanceTask.id == PriorityResult.task_id
        )
        if department_id:
            stmt = stmt.where(MaintenanceTask.department_id == department_id)
        if priority_band:
            stmt = stmt.where(PriorityResult.priority_band == priority_band)
        total = self.db.scalar(select(func.count()).select_from(stmt.subquery())) or 0
        items = list(
            self.db.execute(
                stmt.order_by(PriorityResult.created_at.desc())
                .offset((page - 1) * page_size)
                .limit(page_size)
            ).scalars().all()
        )
        return items, total
