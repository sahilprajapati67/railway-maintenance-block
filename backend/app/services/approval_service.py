"""Transactional demo schedule submission and review workflow."""

from __future__ import annotations

import uuid

from sqlalchemy import func, select
from sqlalchemy.orm import Session, joinedload

from app.models.base import utc_now
from app.models.entities import (
    Approval,
    AuditLog,
    MaintenanceBlock,
    ScheduleAssignment,
    ScheduleRun,
)
from app.scheduling.schedule_validator import ScheduleValidator
from app.scheduling.types import Assignment
from app.services.scheduling_service import problem_from_snapshot

DEMO_APPROVAL_DISCLAIMER = (
    "Demo approval only — not a railway operational authorisation. "
    "Requires authorised operational review."
)


class ApprovalServiceError(Exception):
    def __init__(self, status_code: int, code: str, message: str) -> None:
        super().__init__(message)
        self.status_code = status_code
        self.code = code
        self.message = message


class ApprovalService:
    def __init__(self, db: Session) -> None:
        self.db = db

    def submit(self, run_id: uuid.UUID, actor_id: uuid.UUID) -> dict:
        if self.db.in_transaction():
            self.db.rollback()
        with self.db.begin():
            run = self._locked_run(run_id)
            if run.status not in {"OPTIMAL", "FEASIBLE"}:
                raise ApprovalServiceError(
                    409,
                    "RUN_NOT_REVIEWABLE",
                    "Only OPTIMAL or FEASIBLE runs may be submitted",
                )
            if run.validation_status != "VALID":
                raise ApprovalServiceError(
                    409,
                    "RUN_NOT_VALID",
                    "The schedule must be validated before submission",
                )
            if run.review_status != "DRAFT":
                raise ApprovalServiceError(
                    409, "RUN_NOT_DRAFT", "Only a DRAFT schedule may be submitted"
                )
            now = utc_now()
            old_review_status = run.review_status
            run.review_status = "SUBMITTED"
            run.submitted_by = actor_id
            run.submitted_at = now
            self.db.add(
                AuditLog(
                    actor_user_id=actor_id,
                    action="SCHEDULE_RUN_SUBMITTED",
                    entity_type="ScheduleRun",
                    entity_id=run.id,
                    before_data={"review_status": old_review_status},
                    after_data={
                        "review_status": run.review_status,
                        "submitted_by": str(actor_id),
                    },
                )
            )
            self.db.flush()
            return {
                "schedule_run_id": run.id,
                "review_status": run.review_status,
                "submitted_by": actor_id,
                "submitted_at": run.submitted_at,
                "demo_disclaimer": DEMO_APPROVAL_DISCLAIMER,
            }

    def decide(
        self,
        run_id: uuid.UUID,
        reviewer_id: uuid.UUID,
        decision: str,
        comment: str | None,
    ) -> dict:
        validation_failed = False
        approval_id: uuid.UUID | None = None
        if self.db.in_transaction():
            self.db.rollback()
        with self.db.begin():
            run = self._locked_run(run_id)
            if run.review_status != "SUBMITTED":
                raise ApprovalServiceError(
                    409, "RUN_NOT_SUBMITTED", "Only submitted schedules can be reviewed"
                )
            if decision == "APPROVED" and run.submitted_by == reviewer_id:
                raise ApprovalServiceError(
                    403,
                    "SUBMITTER_CANNOT_APPROVE",
                    "A submitter cannot approve their own schedule",
                )
            if decision == "APPROVED":
                validation = self._validate_stored_assignments(run)
                if not validation.is_valid:
                    old_status = run.status
                    run.status = "FAILED"
                    run.validation_status = "INVALID"
                    for row in self._assignment_rows(run.id):
                        row.validation_status = "INVALID"
                    self.db.add(
                        AuditLog(
                            actor_user_id=reviewer_id,
                            action="SCHEDULE_APPROVAL_REVALIDATION_FAILED",
                            entity_type="ScheduleRun",
                            entity_id=run.id,
                            before_data={
                                "status": old_status,
                                "validation_status": "VALID",
                            },
                            after_data={
                                "status": run.status,
                                "validation_status": run.validation_status,
                                "violations": validation.as_dict()[
                                    "hard_constraint_violations"
                                ],
                            },
                        )
                    )
                    validation_failed = True
                else:
                    run.review_status = "APPROVED"
                    blocks = self.db.execute(
                        select(MaintenanceBlock)
                        .where(MaintenanceBlock.source_schedule_run_id == run.id)
                        .with_for_update()
                    ).scalars()
                    for block in blocks:
                        block.block_type = "APPROVED_DEMO"
                        block.status = "APPROVED"
            else:
                run.review_status = decision

            if not validation_failed:
                approval = Approval(
                    schedule_run_id=run.id,
                    reviewer_id=reviewer_id,
                    decision=decision,
                    comment=comment,
                )
                self.db.add(approval)
                self.db.flush()
                approval_id = approval.id
                self.db.add(
                    AuditLog(
                        actor_user_id=reviewer_id,
                        action=f"SCHEDULE_RUN_{decision}",
                        entity_type="ScheduleRun",
                        entity_id=run.id,
                        before_data={"review_status": "SUBMITTED"},
                        after_data={
                            "review_status": run.review_status,
                            "approval_id": str(approval.id),
                            "comment": comment,
                        },
                    )
                )
        if validation_failed:
            raise ApprovalServiceError(
                409,
                "RUN_NO_LONGER_VALID",
                "The stored schedule failed independent validation and cannot be approved",
            )
        assert approval_id is not None
        approval = self.db.get(Approval, approval_id)
        assert approval is not None
        return self._approval_payload(approval)

    def list_queue(
        self, status: str, page: int, page_size: int
    ) -> tuple[list[dict], int]:
        statement = select(ScheduleRun).where(ScheduleRun.review_status == status)
        total = int(
            self.db.scalar(select(func.count()).select_from(statement.subquery())) or 0
        )
        rows = (
            self.db.execute(
                statement.order_by(ScheduleRun.submitted_at.desc(), ScheduleRun.id)
                .offset((page - 1) * page_size)
                .limit(page_size)
            )
            .scalars()
            .all()
        )
        return [
            {
                "schedule_run_id": run.id,
                "name": run.name,
                "review_status": run.review_status,
                "solver_status": run.status,
                "validation_status": run.validation_status,
                "submitted_by": run.submitted_by,
                "submitted_at": run.submitted_at,
                "demo_disclaimer": DEMO_APPROVAL_DISCLAIMER,
            }
            for run in rows
        ], total

    def get(self, approval_id: uuid.UUID) -> dict:
        approval = self.db.get(Approval, approval_id)
        if approval is None:
            raise ApprovalServiceError(404, "NOT_FOUND", "Approval not found")
        return self._approval_payload(approval)

    def history(self, run_id: uuid.UUID) -> list[dict]:
        if self.db.get(ScheduleRun, run_id) is None:
            raise ApprovalServiceError(404, "NOT_FOUND", "Schedule run not found")
        rows = (
            self.db.execute(
                select(Approval)
                .where(Approval.schedule_run_id == run_id)
                .order_by(Approval.decided_at.desc(), Approval.id)
            )
            .scalars()
            .all()
        )
        return [self._approval_payload(row) for row in rows]

    def _locked_run(self, run_id: uuid.UUID) -> ScheduleRun:
        run = self.db.execute(
            select(ScheduleRun).where(ScheduleRun.id == run_id).with_for_update()
        ).scalar_one_or_none()
        if run is None:
            raise ApprovalServiceError(404, "NOT_FOUND", "Schedule run not found")
        return run

    def _assignment_rows(self, run_id: uuid.UUID) -> list[ScheduleAssignment]:
        return list(
            self.db.execute(
                select(ScheduleAssignment)
                .options(joinedload(ScheduleAssignment.block))
                .where(ScheduleAssignment.schedule_run_id == run_id)
            )
            .scalars()
            .unique()
        )

    def _validate_stored_assignments(self, run: ScheduleRun):
        try:
            problem = problem_from_snapshot(run.input_snapshot or {})
        except (KeyError, TypeError, ValueError) as error:
            raise ApprovalServiceError(
                409, "SNAPSHOT_INVALID", "Stored schedule snapshot cannot be validated"
            ) from error
        assignments: list[Assignment] = []
        for row in self._assignment_rows(run.id):
            section_id = str(row.block.section_id)
            window = next(
                (
                    item
                    for item in problem.candidate_windows
                    if item.section_id == section_id
                    and item.starts_at <= row.starts_at
                    and item.ends_at >= row.ends_at
                ),
                None,
            )
            assignments.append(
                Assignment(
                    task_id=str(row.task_id),
                    section_id=section_id,
                    window_id=window.window_id if window else "__missing_window__",
                    starts_at=row.starts_at,
                    ends_at=row.ends_at,
                    resource_ids=tuple(row.assigned_resource_ids or ()),
                )
            )
        return ScheduleValidator().validate(problem, assignments)

    @staticmethod
    def _approval_payload(approval: Approval) -> dict:
        return {
            "id": approval.id,
            "schedule_run_id": approval.schedule_run_id,
            "reviewer_id": approval.reviewer_id,
            "decision": approval.decision,
            "comment": approval.comment,
            "decided_at": approval.decided_at,
            "demo_disclaimer": DEMO_APPROVAL_DISCLAIMER,
        }
