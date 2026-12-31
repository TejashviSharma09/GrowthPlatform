"""Local public and authenticated CRM API; no live messages or payments."""

from datetime import UTC, datetime, timedelta
from typing import Annotated, Literal
from uuid import UUID, uuid4

from fastapi import APIRouter, Header, HTTPException, Query, Request
from pydantic import Field
from sqlalchemy import and_, delete, func, insert, select, text, update

from app.modules.crm.hours import contact_label
from app.modules.crm.models import customer_request, lead, lead_activity
from app.modules.crm.service import (
    Estimate,
    Receipt,
    RequestBody,
    Selection,
    StrictModel,
    catalogue_projection,
    create_request,
    estimate,
)
from app.modules.crm.site import resolve_site
from app.modules.identity.auth import Db, _increment, current_actor, require_csrf, require_origin
from app.modules.identity.auth_models import rate_buckets
from app.modules.identity.rls import bind_scope
from app.modules.identity.scope import Action, authorize, resolve_scope

router = APIRouter(prefix="/v1", tags=["crm"])
State = Literal["new", "assigned", "contacted", "qualified", "won", "lost"]
TRANSITIONS = {
    "new": {"assigned", "lost"},
    "assigned": {"contacted", "lost"},
    "contacted": {"qualified", "lost"},
    "qualified": {"won", "lost"},
    "won": set(),
    "lost": set(),
}


@router.get("/public/offers")
def public_offers(site: str, db: Db):
    with db.begin():
        scope, config = resolve_site(db, site)
        return {
            "title": config.title,
            "branch": site,
            "pack": config.pack,
            "next_contact": contact_label(datetime.now(UTC)),
            "offers": catalogue_projection(db, scope, datetime.now(UTC)),
        }


@router.post("/public/estimates", response_model=Estimate)
def public_estimate(site: str, payload: Selection, request: Request, db: Db):
    require_origin(request)
    with db.begin():
        scope, _ = resolve_site(db, site)
        _, result = estimate(db, scope, payload, datetime.now(UTC))
        return result


@router.post("/public/requests", status_code=201, response_model=Receipt)
def public_request(
    site: str,
    payload: RequestBody,
    request: Request,
    db: Db,
    key: Annotated[
        str,
        Header(alias="Idempotency-Key", min_length=16, max_length=100, pattern=r"^[A-Za-z0-9_-]+$"),
    ],
):
    require_origin(request)
    # Commit the demo-wide limit independently; unsuccessful attempts also count.
    with db.begin():
        resolve_site(db, site)
        window = int(datetime.now(UTC).timestamp() // 60)
        db.execute(
            delete(rate_buckets).where(
                rate_buckets.c.bucket == "crm-public-global", rate_buckets.c.window < window - 2
            )
        )
        allowed = _increment(db, "crm-public-global", window, 60)
    if not allowed:
        raise HTTPException(429, "Try again later", headers={"Retry-After": "60"})
    with db.begin():
        scope, _ = resolve_site(db, site)
        return create_request(db, scope, payload, key)


def staff_scope(db, request, tenant, branch, *, write=False):
    if write:
        require_csrf(request, current_actor(db, request))
    scope = resolve_scope(db, request, tenant, branch)
    authorize(scope, Action.READ_BRANCH, tenant, branch)
    bind_scope(db, scope)
    return scope


def own_scope(table, scope):
    return and_(table.c.tenant_id == scope.tenant_id, table.c.branch_id == scope.branch_id)


def lead_view():
    return select(
        lead,
        customer_request.c.reference,
        customer_request.c.email,
        customer_request.c.source,
        customer_request.c.price_minor,
    ).join(
        customer_request,
        and_(
            customer_request.c.tenant_id == lead.c.tenant_id,
            customer_request.c.branch_id == lead.c.branch_id,
            customer_request.c.id == lead.c.request_id,
        ),
    )


@router.get("/leads")
def list_leads(
    tenant: UUID,
    branch: UUID,
    request: Request,
    db: Db,
    status: State | None = None,
    offset: Annotated[int, Query(ge=0, le=10000)] = 0,
    limit: Annotated[int, Query(ge=1, le=100)] = 50,
):
    with db.begin():
        scope = staff_scope(db, request, tenant, branch)
        stmt = lead_view().where(own_scope(lead, scope))
        if status:
            stmt = stmt.where(lead.c.status == status)
        rows = db.execute(stmt.order_by(lead.c.due_at, lead.c.id).offset(offset).limit(limit))
        return [dict(row) for row in rows.mappings()]


class LeadChange(StrictModel):
    expected_version: int = Field(ge=1)
    status: State
    assignee: UUID | None = None
    reason: Literal["timing", "price", "unavailable", "no_reply", "other"] | None = None
    outcome_ref: str | None = Field(
        default=None, min_length=1, max_length=100, pattern=r"^[A-Za-z0-9_-]+$"
    )


class Activity(StrictModel):
    expected_version: int = Field(ge=1)
    kind: Literal["call", "email", "visit", "snooze"]
    detail: Literal["attempted", "contacted", "awaiting_reply", "customer_requested", "staff_busy"]
    snooze_until: datetime | None = None


def locked_lead(db, scope, lead_id, version):
    row = (
        db.execute(
            select(lead).where(own_scope(lead, scope), lead.c.id == lead_id).with_for_update()
        )
        .mappings()
        .one_or_none()
    )
    if row is None:
        raise HTTPException(404, "Lead not found")
    if row["version"] != version:
        raise HTTPException(409, "Lead changed; refresh before updating")
    return row


def verify_assignee(db, scope, member):
    if not db.execute(
        text("SELECT public.crm_assignable(:t,:b,:m)"),
        {"t": scope.tenant_id, "b": scope.branch_id, "m": member},
    ).scalar_one():
        raise HTTPException(422, "Assignee unavailable")


def record_activity(db, scope, lead_id, kind, detail):
    db.execute(
        insert(lead_activity).values(
            id=uuid4(),
            tenant_id=scope.tenant_id,
            branch_id=scope.branch_id,
            lead_id=lead_id,
            actor_membership_id=scope.membership_id,
            kind=kind,
            detail=detail,
        )
    )


@router.patch("/leads/{lead_id}")
def change_lead(
    tenant: UUID, branch: UUID, lead_id: UUID, payload: LeadChange, request: Request, db: Db
):
    with db.begin():
        scope = staff_scope(db, request, tenant, branch, write=True)
        row = locked_lead(db, scope, lead_id, payload.expected_version)
        manager = scope.role in {"manager", "owner"}
        if not manager and row["assigned_membership_id"] != scope.membership_id:
            raise HTTPException(403, "Forbidden")
        if payload.status not in TRANSITIONS[row["status"]]:
            raise HTTPException(409, "Invalid lead transition")
        assignee = row["assigned_membership_id"]
        if payload.status == "assigned":
            if not manager or payload.assignee is None:
                raise HTTPException(403, "Assignment requires manager and assignee")
            verify_assignee(db, scope, payload.assignee)
            assignee = payload.assignee
        elif payload.assignee is not None:
            raise HTTPException(422, "Assignee allowed only on assignment")
        if payload.status == "lost" and not payload.reason:
            raise HTTPException(422, "Loss reason required")
        if payload.status == "won" and (not manager or not payload.outcome_ref):
            raise HTTPException(422, "Manager-recorded outcome reference required")
        if payload.status != "won" and payload.outcome_ref is not None:
            raise HTTPException(422, "Outcome only on won")
        db.execute(
            update(lead)
            .where(own_scope(lead, scope), lead.c.id == lead_id)
            .values(
                status=payload.status,
                assigned_membership_id=assignee,
                reason=payload.reason,
                outcome_ref=payload.outcome_ref,
                version=row["version"] + 1,
            )
        )
        record_activity(db, scope, lead_id, "state", payload.status)
        return {"id": lead_id, "status": payload.status, "version": row["version"] + 1}


@router.post("/leads/{lead_id}/activities", status_code=201)
def append_activity(
    tenant: UUID, branch: UUID, lead_id: UUID, payload: Activity, request: Request, db: Db
):
    with db.begin():
        scope = staff_scope(db, request, tenant, branch, write=True)
        row = locked_lead(db, scope, lead_id, payload.expected_version)
        if (
            scope.role not in {"owner", "manager"}
            and row["assigned_membership_id"] != scope.membership_id
        ):
            raise HTTPException(403, "Forbidden")
        if row["status"] in {"won", "lost"}:
            raise HTTPException(409, "Lead already closed")
        due = row["due_at"]
        if payload.kind == "snooze":
            now = datetime.now(UTC)
            if (
                not payload.snooze_until
                or payload.snooze_until.tzinfo is None
                or not now < payload.snooze_until <= now + timedelta(days=30)
                or payload.detail not in {"customer_requested", "staff_busy"}
            ):
                raise HTTPException(422, "Valid snooze time and reason required")
            due = payload.snooze_until
        elif payload.snooze_until is not None:
            raise HTTPException(422, "Due time only for snooze")
        record_activity(db, scope, lead_id, payload.kind, payload.detail)
        db.execute(
            update(lead)
            .where(own_scope(lead, scope), lead.c.id == lead_id)
            .values(
                version=row["version"] + 1,
                due_at=due,
            )
        )
        return {"id": lead_id, "version": row["version"] + 1, "due_at": due}


@router.get("/reports/lead-funnel")
def report(
    tenant: UUID,
    branch: UUID,
    request: Request,
    db: Db,
    days: Annotated[int, Query(ge=1, le=365)] = 30,
    source: Literal["web", "csv"] | None = None,
):
    with db.begin():
        scope = staff_scope(db, request, tenant, branch)
        authorize(scope, Action.ROUTE_LEAD, tenant, branch)
        now = datetime.now(UTC)
        stmt = lead_view().where(
            own_scope(lead, scope), lead.c.created_at >= now - timedelta(days=days)
        )
        if source:
            stmt = stmt.where(customer_request.c.source == source)
        sub = stmt.subquery()
        counts = dict(db.execute(select(sub.c.status, func.count()).group_by(sub.c.status)).all())
        overdue = db.execute(
            select(func.count())
            .select_from(sub)
            .where(sub.c.status.not_in(["won", "lost"]), sub.c.due_at < now)
        ).scalar_one()
        return {
            "counts": {state: counts.get(state, 0) for state in TRANSITIONS},
            "overdue": overdue,
            "days": days,
            "verified_outcome": "manual reference, not payment verification",
        }
