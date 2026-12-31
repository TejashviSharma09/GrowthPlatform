"""Scoped operational actions. No external messages or automatic marketing."""

from datetime import UTC, datetime
from uuid import UUID

from fastapi import APIRouter, Request
from pydantic import Field
from sqlalchemy import select, update

from app.modules.crm.imports import ImportCommand, import_batch
from app.modules.crm.models import crm_outbox, lead
from app.modules.crm.routes import own_scope, record_activity, staff_scope, verify_assignee
from app.modules.crm.service import StrictModel
from app.modules.identity.auth import Db
from app.modules.identity.scope import Action, authorize

router = APIRouter(prefix="/v1", tags=["followup"])


class Handover(StrictModel):
    backup_membership_id: UUID
    limit: int = Field(default=25, ge=1, le=50)


@router.post("/leads/handover")
def handover(tenant: UUID, branch: UUID, payload: Handover, request: Request, db: Db):
    with db.begin():
        scope = staff_scope(db, request, tenant, branch, write=True)
        authorize(scope, Action.ROUTE_LEAD, tenant, branch)
        verify_assignee(db, scope, payload.backup_membership_id)
        now = datetime.now(UTC)
        rows = (
            db.execute(
                select(lead)
                .where(
                    own_scope(lead, scope),
                    lead.c.due_at < now,
                    lead.c.status.not_in(["won", "lost"]),
                    lead.c.assigned_membership_id.is_distinct_from(payload.backup_membership_id),
                )
                .order_by(lead.c.due_at, lead.c.id)
                .limit(payload.limit)
                .with_for_update(skip_locked=True)
            )
            .mappings()
            .all()
        )
        for row in rows:
            db.execute(
                update(lead)
                .where(own_scope(lead, scope), lead.c.id == row["id"])
                .values(
                    assigned_membership_id=payload.backup_membership_id,
                    status="assigned" if row["status"] == "new" else row["status"],
                    version=row["version"] + 1,
                )
            )
            record_activity(db, scope, row["id"], "handover", "overdue")
        return {"handed_over": len(rows)}


class Acknowledge(StrictModel):
    limit: int = Field(default=25, ge=1, le=50)


@router.post("/outbox/ack")
def acknowledge(tenant: UUID, branch: UUID, payload: Acknowledge, request: Request, db: Db):
    """Manual demo queue acknowledgment, not message delivery or worker success."""
    with db.begin():
        scope = staff_scope(db, request, tenant, branch, write=True)
        authorize(scope, Action.ROUTE_LEAD, tenant, branch)
        rows = db.execute(
            select(crm_outbox.c.id, crm_outbox.c.lead_id)
            .where(
                own_scope(crm_outbox, scope),
                crm_outbox.c.processed_at.is_(None),
                crm_outbox.c.event_type == "lead.created",
            )
            .order_by(crm_outbox.c.created_at, crm_outbox.c.id)
            .limit(payload.limit)
            .with_for_update(skip_locked=True)
        ).all()
        for row in rows:
            db.execute(
                update(crm_outbox)
                .where(
                    own_scope(crm_outbox, scope),
                    crm_outbox.c.id == row.id,
                )
                .values(processed_at=datetime.now(UTC))
            )
            record_activity(db, scope, row.lead_id, "outbox_ack", "manual_demo")
        return {"acknowledged": len(rows)}


@router.post("/imports")
def import_csv(tenant: UUID, branch: UUID, payload: ImportCommand, request: Request, db: Db):
    with db.begin():
        scope = staff_scope(db, request, tenant, branch, write=True)
        authorize(scope, Action.ROUTE_LEAD, tenant, branch)
        return import_batch(db, scope, payload)
