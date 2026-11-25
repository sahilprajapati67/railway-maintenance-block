"""Stable, non-authoritative alerts derived from simulated schedule runs."""

from __future__ import annotations

import hashlib
import json
import uuid
from datetime import datetime
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.orm import Session, joinedload

from app.core.config import settings
from app.models.entities import (
    Alert,
    AuditLog,
    ScheduleAssignment,
    ScheduleRun,
    SchedulingConflict,
)


class AlertServiceError(Exception):
    def __init__(self, status_code: int, code: str, message: str) -> None:
        super().__init__(message)
        self.status_code = status_code
        self.code = code
        self.message = message


class AlertService:
    def __init__(self, db: Session) -> None:
        self.db = db

    def evaluate_run(self, run_id: uuid.UUID) -> list[dict[str, Any]]:
        run = self.db.get(ScheduleRun, run_id)
        if run is None:
            raise AlertServiceError(404, "NOT_FOUND", "Schedule run not found")

        snapshot = run.input_snapshot or {}
        task_context = snapshot.get("task_alert_context", {})
        assignments = (
            self.db.execute(
                select(ScheduleAssignment)
                .options(joinedload(ScheduleAssignment.block))
                .where(ScheduleAssignment.schedule_run_id == run.id)
            )
            .scalars()
            .unique()
            .all()
        )
        assigned_by_task = {str(item.task_id): item for item in assignments}
        conflicts = (
            self.db.execute(
                select(SchedulingConflict).where(
                    SchedulingConflict.schedule_run_id == run.id
                )
            )
            .scalars()
            .all()
        )
        candidates: list[dict[str, Any]] = []

        if run.status in {"INFEASIBLE", "UNKNOWN"}:
            candidates.append(
                self._candidate(
                    "SOLVER_INFEASIBLE",
                    "CRITICAL",
                    f"SIMULATED solver result for run {run.id} is {run.status}; no valid schedule is established.",
                    "DERIVED",
                    {"run_id": str(run.id)},
                )
            )

        for conflict in conflicts:
            if (
                conflict.severity == "CRITICAL"
                and conflict.conflict_type != "UNASSIGNED_TASK"
            ):
                identifiers = {
                    "conflict_type": conflict.conflict_type,
                    "task_ids": sorted(conflict.task_ids or []),
                    "section_id": str(conflict.section_id)
                    if conflict.section_id
                    else None,
                    "starts_at": _iso(conflict.starts_at),
                }
                candidates.append(
                    self._candidate(
                        "BLOCK_CONFLICT",
                        "CRITICAL",
                        "The independent validator found a hard-constraint conflict in this proposed demo schedule.",
                        "DERIVED",
                        identifiers,
                        run_id=str(run.id),
                    )
                )

        for conflict in conflicts:
            if (
                conflict.conflict_type != "UNASSIGNED_TASK"
                or conflict.reason_code != "RESOURCE_UNAVAILABLE"
            ):
                continue
            for task_id in conflict.task_ids or []:
                context = task_context.get(str(task_id), {})
                if context.get("severity") not in {"HIGH", "CRITICAL"}:
                    continue
                candidates.append(
                    self._candidate(
                        "RESOURCE_SHORTAGE",
                        "CRITICAL"
                        if context.get("severity") == "CRITICAL"
                        else "WARNING",
                        f"SIMULATED resource constraints left high-priority task {context.get('task_code', task_id)} unassigned.",
                        "DERIVED",
                        {"task_id": str(task_id), "severity": context["severity"]},
                    )
                )

        simulation_start = (
            _datetime(snapshot.get("scenario", {}).get("simulation_start_at"))
            or run.planning_start_at
        )
        for task_id, context in task_context.items():
            due_at = _datetime(context.get("due_at"))
            if (
                due_at is None
                or due_at > simulation_start
                or not (
                    context.get("urgency") == "IMMEDIATE"
                    or context.get("severity") == "CRITICAL"
                )
            ):
                continue
            assignment = assigned_by_task.get(str(task_id))
            if assignment is not None and assignment.starts_at <= due_at:
                continue
            candidates.append(
                self._candidate(
                    "OVERDUE_CRITICAL_TASK",
                    "CRITICAL",
                    f"SIMULATED task {context.get('task_code', task_id)} was overdue by the scenario date and was not scheduled before its due time.",
                    "SIMULATED",
                    {"task_id": str(task_id), "due_at": due_at.isoformat()},
                )
            )

        candidates.extend(self._train_delay_candidates(run, snapshot))

        from app.services.scheduling_service import SchedulingService

        metrics = SchedulingService(self.db).get_metrics(run.id)["metrics"]
        for section_id, values in metrics["block_utilisation_by_section"].items():
            utilisation = float(values["utilisation_pct"])
            if utilisation < settings.alert_low_utilisation_threshold_pct:
                candidates.append(
                    self._candidate(
                        "LOW_UTILISATION",
                        "WARNING",
                        f"DERIVED proposed block utilisation for section {section_id} is {utilisation:.2f}%, below the configured {settings.alert_low_utilisation_threshold_pct:.2f}% threshold.",
                        "DERIVED",
                        {"section_id": section_id, "utilisation_pct": utilisation},
                    )
                )

        created: list[dict[str, Any]] = []
        for candidate in candidates:
            deduplication_key = _stable_key(
                run.corridor_id,
                run.planning_start_at.date().isoformat(),
                candidate["category"],
                candidate["identity"],
            )
            existing_id = self.db.scalar(
                select(Alert.id).where(Alert.deduplication_key == deduplication_key)
            )
            if existing_id is not None:
                continue
            alert = Alert(
                corridor_id=run.corridor_id,
                schedule_run_id=run.id,
                category=candidate["category"],
                severity=candidate["severity"],
                message=candidate["message"],
                deduplication_key=deduplication_key,
                payload=candidate["payload"],
                data_source_type=candidate["data_source_type"],
            )
            self.db.add(alert)
            self.db.flush()
            created.append(alert_payload(alert))
        return created

    def list_alerts(
        self,
        *,
        corridor_id: uuid.UUID | None,
        status_filter: str | None,
        severity: str | None,
        category: str | None,
        page: int,
        page_size: int,
    ) -> tuple[list[dict[str, Any]], int]:
        statement = select(Alert)
        for column, value in (
            (Alert.corridor_id, corridor_id),
            (Alert.status, status_filter),
            (Alert.severity, severity),
            (Alert.category, category),
        ):
            if value is not None:
                statement = statement.where(column == value)
        total = int(
            self.db.scalar(select(func.count()).select_from(statement.subquery())) or 0
        )
        rows = (
            self.db.execute(
                statement.order_by(Alert.created_at.desc(), Alert.id)
                .offset((page - 1) * page_size)
                .limit(page_size)
            )
            .scalars()
            .all()
        )
        return [alert_payload(item) for item in rows], total

    def update_status(
        self,
        alert_id: uuid.UUID,
        new_status: str,
        comment: str | None,
        actor_id: uuid.UUID,
    ) -> dict[str, Any]:
        if self.db.in_transaction():
            self.db.rollback()
        with self.db.begin():
            alert = self.db.execute(
                select(Alert).where(Alert.id == alert_id).with_for_update()
            ).scalar_one_or_none()
            if alert is None:
                raise AlertServiceError(404, "NOT_FOUND", "Alert not found")
            old_status = alert.status
            alert.status = new_status
            self.db.add(
                AuditLog(
                    actor_user_id=actor_id,
                    action="ALERT_STATUS_CHANGED",
                    entity_type="Alert",
                    entity_id=alert.id,
                    before_data={"status": old_status},
                    after_data={"status": alert.status, "comment": comment},
                )
            )
            self.db.flush()
            return alert_payload(alert)

    def evaluate_latest(
        self,
        corridor_id: uuid.UUID | None,
        run_id: uuid.UUID | None,
    ) -> tuple[uuid.UUID, list[dict[str, Any]]]:
        if self.db.in_transaction():
            self.db.rollback()
        with self.db.begin():
            if run_id is not None:
                selected_id = run_id
            else:
                statement = select(ScheduleRun.id).where(
                    ScheduleRun.status.in_(("OPTIMAL", "FEASIBLE"))
                )
                if corridor_id is not None:
                    statement = statement.where(ScheduleRun.corridor_id == corridor_id)
                selected_id = self.db.scalar(
                    statement.order_by(ScheduleRun.created_at.desc()).limit(1)
                )
                if selected_id is None:
                    raise AlertServiceError(
                        404,
                        "NO_RUN_FOUND",
                        "No valid schedule run is available to evaluate",
                    )
            created = self.evaluate_run(selected_id)
        return selected_id, created

    def _train_delay_candidates(
        self, run: ScheduleRun, snapshot: dict[str, Any]
    ) -> list[dict[str, Any]]:
        changes = (run.configuration or {}).get(
            "scenario_changes", snapshot.get("scenario_changes", [])
        )
        train_ids = sorted(
            {
                str(change.get("train_run_id"))
                for change in changes
                if change.get("kind") == "TRAIN_DELAY_ADJUSTMENT"
                and change.get("train_run_id")
            }
        )
        if not train_ids or run.parent_run_id is None:
            return []
        baseline = self.db.get(ScheduleRun, run.parent_run_id)
        if baseline is None:
            return []
        old_windows = _windows_by_section(baseline.input_snapshot or {})
        new_windows = _windows_by_section(snapshot)
        candidates = []
        for section_id in sorted(set(old_windows) | set(new_windows)):
            if old_windows.get(section_id) == new_windows.get(section_id):
                continue
            for train_id in train_ids:
                candidates.append(
                    self._candidate(
                        "TRAIN_DELAY_BLOCK_IMPACT",
                        "WARNING",
                        f"SIMULATED delay for train run {train_id} changed candidate maintenance windows on section {section_id}.",
                        "SIMULATED",
                        {"train_run_id": train_id, "section_id": section_id},
                        train_run_id=train_id,
                        section_id=section_id,
                    )
                )
        return candidates

    @staticmethod
    def _candidate(
        category: str,
        severity: str,
        message: str,
        data_source_type: str,
        identity: dict[str, Any],
        **payload: Any,
    ) -> dict[str, Any]:
        return {
            "category": category,
            "severity": severity,
            "message": message,
            "data_source_type": data_source_type,
            "identity": identity,
            "payload": {"message": message, **identity, **payload},
        }


def alert_payload(alert: Alert) -> dict[str, Any]:
    return {
        "id": alert.id,
        "corridor_id": alert.corridor_id,
        "schedule_run_id": alert.schedule_run_id,
        "category": alert.category,
        "severity": alert.severity,
        "message": alert.message,
        "status": alert.status,
        "payload": alert.payload or {},
        "data_source_type": alert.data_source_type,
        "created_at": alert.created_at,
        "data_status": "SIMULATED"
        if alert.data_source_type == "SIMULATED"
        else "DERIVED",
    }


def _stable_key(*parts: Any) -> str:
    serialized = json.dumps(parts, sort_keys=True, separators=(",", ":"), default=str)
    return hashlib.sha256(serialized.encode("utf-8")).hexdigest()


def _datetime(value: Any) -> datetime | None:
    if value is None:
        return None
    if isinstance(value, datetime):
        return value
    return datetime.fromisoformat(str(value).replace("Z", "+00:00"))


def _iso(value: datetime | None) -> str | None:
    return value.isoformat() if value is not None else None


def _windows_by_section(
    snapshot: dict[str, Any],
) -> dict[str, tuple[tuple[str, str], ...]]:
    result: dict[str, list[tuple[str, str]]] = {}
    for window in snapshot.get("problem", {}).get("candidate_windows", []):
        result.setdefault(str(window["section_id"]), []).append(
            (str(window["starts_at"]), str(window["ends_at"]))
        )
    return {
        section_id: tuple(sorted(windows)) for section_id, windows in result.items()
    }
