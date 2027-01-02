from datetime import UTC, datetime
from typing import Annotated, Literal
from uuid import UUID

from fastapi import APIRouter, HTTPException, Query, Request
from pydantic import AwareDatetime, Field
from sqlalchemy import select

from app.modules.crm.routes import own_scope, staff_scope
from app.modules.crm.service import StrictModel
from app.modules.identity.auth import Db
from app.modules.identity.scope import Action, authorize
from app.modules.operations.ledger import append_manual, reconcile, reverse_manual
from app.modules.operations.models import outcome

router = APIRouter(prefix="/v1/operations", tags=["operations"])


def manager_scope(db, request, tenant, branch, *, write=False):
    scope = staff_scope(db, request, tenant, branch, write=write)
    authorize(scope, Action.ROUTE_LEAD, tenant, branch)
    return scope


class Reconcile(StrictModel):
    limit: int = Field(default=500, ge=1, le=1000)


@router.post("/ledger/reconcile")
def sync(tenant: UUID, branch: UUID, payload: Reconcile, request: Request, db: Db):
    with db.begin():
        scope = manager_scope(db, request, tenant, branch, write=True)
        count = reconcile(db, scope, payload.limit)
        return {"inserted": count, "batch_limit": payload.limit}


@router.get("/ledger")
def events(
    tenant: UUID,
    branch: UUID,
    request: Request,
    db: Db,
    kind: str | None = None,
    offset: Annotated[int, Query(ge=0, le=10000)] = 0,
    limit: Annotated[int, Query(ge=1, le=100)] = 50,
):
    with db.begin():
        scope = manager_scope(db, request, tenant, branch)
        stmt = select(outcome).where(own_scope(outcome, scope))
        if kind:
            stmt = stmt.where(outcome.c.event_type == kind)
        # Cash details are restricted to owners.
        if scope.role != "owner":
            stmt = stmt.where(outcome.c.currency.is_(None))
        return [
            dict(r)
            for r in db.execute(
                stmt.order_by(outcome.c.occurred_at.desc(), outcome.c.id)
                .offset(offset)
                .limit(limit)
            ).mappings()
        ]


class PackEvent(StrictModel):
    lead_id: UUID
    source_ref: UUID
    occurred_at: AwareDatetime
    event_type: Literal[
        "salon.interval_due",
        "gym.trial_attended",
        "gym.membership_purchased",
        "cafe.interval_due",
        "cafe.returned",
        "trips.supplier_withdrawn",
        "trips.supplier_paid",
        "hotel.arrival_due",
        "trips.supplier_expiring",
        "contact.refused",
    ]


@router.post("/ledger/pack-event")
def pack_event(tenant: UUID, branch: UUID, payload: PackEvent, request: Request, db: Db):
    if payload.occurred_at > datetime.now(UTC):
        raise HTTPException(422, "Future outcome not allowed")
    with db.begin():
        scope = manager_scope(db, request, tenant, branch, write=True)
        return {"id": append_manual(db, scope, **payload.model_dump())}


@router.post("/ledger/{event_id}/reverse")
def reverse(tenant: UUID, branch: UUID, event_id: UUID, request: Request, db: Db):
    with db.begin():
        scope = manager_scope(db, request, tenant, branch, write=True)
        return reverse_manual(db, scope, event_id)
