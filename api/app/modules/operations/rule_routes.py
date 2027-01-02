from typing import Literal
from uuid import UUID, uuid4

from fastapi import APIRouter, HTTPException, Request
from sqlalchemy import select, text, update
from sqlalchemy.dialects.postgresql import insert

from app.modules.crm.routes import own_scope
from app.modules.crm.service import StrictModel
from app.modules.identity.auth import Db
from app.modules.operations.routes import manager_scope
from app.modules.operations.rule_models import task
from app.modules.operations.rules import RULES, audience, clock

router = APIRouter(prefix="/v1/operations/rules", tags=["retention"])
Pack = Literal["salon", "gym", "restaurant", "cafe", "hotel", "trips"]


class Trigger(StrictModel):
    rule: Pack
    trigger_id: UUID


@router.get("/{rule}/audience")
def preview(rule: Pack, tenant: UUID, branch: UUID, request: Request, db: Db):
    with db.begin():
        scope = manager_scope(db, request, tenant, branch)
        rows = audience(db, scope, rule, clock())
        return {"rule": RULES[rule], "rows": rows, "limit": 100, "preview_only": True}


@router.post("/queue")
def queue(tenant: UUID, branch: UUID, payload: Trigger, request: Request, db: Db):
    with db.begin():
        scope = manager_scope(db, request, tenant, branch, write=True)
        # Serialize cap/dedupe checks across concurrent requests in branch.
        db.execute(
            text("SELECT pg_advisory_xact_lock(hashtextextended(:key, 0))"),
            {"key": str(scope.branch_id) + ":retention"},
        )
        rule = RULES[payload.rule]
        rows = audience(db, scope, payload.rule, clock(), event=payload.trigger_id)
        if not rows:
            raise HTTPException(404, "Trigger not found")
        row = rows[0]
        existing = db.execute(
            select(task.c.id).where(
                own_scope(task, scope),
                task.c.rule == payload.rule,
                task.c.rule_version == rule.version,
                task.c.customer_id == row["customer_id"],
                task.c.trigger_id == payload.trigger_id,
            )
        ).scalar_one_or_none()
        if existing:
            return {"id": existing}
        if row["reason"] != "eligible":
            raise HTTPException(409, row["reason"])
        ident = uuid4()
        db.execute(
            insert(task).values(
                id=ident,
                tenant_id=tenant,
                branch_id=branch,
                rule=payload.rule,
                rule_version=rule.version,
                customer_id=row["customer_id"],
                trigger_id=payload.trigger_id,
                owner_id=scope.membership_id,
                due_at=row["due_at"],
                status="pending",
                reason="approval_required",
            )
        )
        return {"id": ident}


@router.post("/tasks/{task_id}/review")
def review(task_id: UUID, tenant: UUID, branch: UUID, request: Request, db: Db):
    with db.begin():
        scope = manager_scope(db, request, tenant, branch, write=True)
        db.execute(
            text("SELECT pg_advisory_xact_lock(hashtextextended(:key, 0))"),
            {"key": str(scope.branch_id) + ":retention"},
        )
        row = (
            db.execute(
                select(task).where(own_scope(task, scope), task.c.id == task_id).with_for_update()
            )
            .mappings()
            .one_or_none()
        )
        if not row:
            raise HTTPException(404, "Task not found")
        if row["status"] != "pending":
            return {"status": row["status"], "reason": row["reason"]}
        rule = RULES.get(row["rule"])
        rows = (
            audience(db, scope, row["rule"], clock(), event=row["trigger_id"], ignore_task=task_id)
            if rule and rule.version == row["rule_version"]
            else []
        )
        reason = rows[0]["reason"] if rows else "trigger_unavailable"
        if rows and rows[0]["customer_id"] != row["customer_id"]:
            reason = "identity_changed"
        status = "reviewed" if reason == "eligible" else "suppressed"
        if reason in {"quiet_hours", "delay", "paused"}:
            return {"status": "pending", "reason": reason}
        db.execute(
            update(task)
            .where(own_scope(task, scope), task.c.id == task_id)
            .values(status=status, reason=reason)
        )
        return {"status": status, "reason": reason, "sent": False}
