"""A bounded operator-triggered worker; no network calls, even in fake mode."""

from datetime import UTC, datetime, timedelta
from typing import Annotated, Literal
from uuid import UUID, uuid4

from fastapi import APIRouter, HTTPException, Query, Request
from sqlalchemy import insert, select, text, update
from sqlalchemy.dialects.postgresql import insert as pg_insert

from app.core.settings import get_settings
from app.modules.bookings.service import scoped_values, series_lock
from app.modules.channels.adapter import Eligibility, Ref, check_eligibility
from app.modules.channels.delivery_models import control, delivery, delivery_event, permission
from app.modules.channels.models import conversation, inbox, outbox
from app.modules.crm.hours import next_open
from app.modules.crm.routes import own_scope
from app.modules.crm.service import StrictModel
from app.modules.identity.auth import Db
from app.modules.quotes.routes import manager_scope

router = APIRouter(prefix="/v1/channels/preview", tags=["preview-dispatch"])


class Pause(StrictModel):
    paused: bool


class Permission(StrictModel):
    """Operator-recorded synthetic evidence, not provider consent or approval."""

    service_consent: bool
    marketing_consent: bool
    service_template: bool
    marketing_template: bool
    evidence_ref: Ref


class Takeover(StrictModel):
    enabled: bool


class Approval(StrictModel):
    logical_key: UUID
    purpose: Literal["service", "marketing"]
    scenario: Literal["success", "transient", "ambiguous", "rejected", "invalid_credentials"] = (
        "success"
    )


def clock():
    return datetime.now(UTC)


def tenant_lock(db, scope):
    db.execute(
        text("SELECT pg_advisory_xact_lock(hashtextextended(:key, 0))"),
        {"key": f"channel-tenant:{scope.tenant_id}"},
    )


def scoped_row(db, scope, table, ident):
    row = (
        db.execute(select(table).where(own_scope(table, scope), table.c.id == ident))
        .mappings()
        .one_or_none()
    )
    if row is None:
        raise HTTPException(404, "Record not found")
    return row


def lock_conversation(db, scope, ident):
    row = scoped_row(db, scope, conversation, ident)
    series_lock(db, scope, f"channel:{row['connection_id']}")
    return scoped_row(db, scope, conversation, ident)


def control_row(db, scope, now):
    db.execute(
        pg_insert(control)
        .values(
            tenant_id=scope.tenant_id,
            paused=True,
            day=now.date(),
            attempts=0,
        )
        .on_conflict_do_nothing(index_elements=[control.c.tenant_id])
    )
    return (
        db.execute(select(control).where(control.c.tenant_id == scope.tenant_id)).mappings().one()
    )


@router.put("/tenant-pause")
def pause(tenant: UUID, branch: UUID, payload: Pause, request: Request, db: Db):
    with db.begin():
        scope = manager_scope(db, request, tenant, branch, write=True)
        if scope.role != "owner":
            raise HTTPException(403, "Owner approval required")
        tenant_lock(db, scope)
        control_row(db, scope, clock())
        db.execute(
            update(control)
            .where(control.c.tenant_id == scope.tenant_id)
            .values(paused=payload.paused)
        )
        return {"paused": payload.paused}


@router.put("/conversations/{ident}/permission")
def set_permission(
    tenant: UUID, branch: UUID, ident: UUID, payload: Permission, request: Request, db: Db
):
    with db.begin():
        scope = manager_scope(db, request, tenant, branch, write=True)
        if scope.role != "owner":
            raise HTTPException(403, "Owner approval required")
        tenant_lock(db, scope)
        row = lock_conversation(db, scope, ident)
        if row["opted_out"] and (payload.service_consent or payload.marketing_consent):
            raise HTTPException(409, "Opt-out remains in force")
        values = payload.model_dump()
        db.execute(
            pg_insert(permission)
            .values(id=uuid4(), **scoped_values(scope), conversation_id=ident, **values)
            .on_conflict_do_update(index_elements=[permission.c.conversation_id], set_=values)
        )
        return {"recorded": True}


@router.put("/conversations/{ident}/takeover")
def takeover(tenant: UUID, branch: UUID, ident: UUID, payload: Takeover, request: Request, db: Db):
    with db.begin():
        scope = manager_scope(db, request, tenant, branch, write=True)
        tenant_lock(db, scope)
        row = lock_conversation(db, scope, ident)
        if not payload.enabled and row["opted_out"]:
            raise HTTPException(409, "Opt-out remains in force")
        if (
            not payload.enabled
            and row["assigned_to"] != scope.membership_id
            and scope.role != "owner"
        ):
            raise HTTPException(403, "Assignee approval required")
        db.execute(
            update(conversation)
            .where(own_scope(conversation, scope), conversation.c.id == ident)
            .values(human_takeover=payload.enabled, assigned_to=scope.membership_id)
        )
        if payload.enabled:
            suppress_pending(db, scope, ident, "human_takeover")
        return {"human_takeover": payload.enabled, "assigned_to": scope.membership_id}


def journal(db, scope, ident, state, reason, attempt):
    db.execute(
        insert(delivery_event).values(
            id=uuid4(),
            **scoped_values(scope),
            delivery_id=ident,
            state=state,
            reason=reason,
            attempt=attempt,
        )
    )


@router.post("/outbox/{ident}/approve", status_code=201)
def approve(tenant: UUID, branch: UUID, ident: UUID, payload: Approval, request: Request, db: Db):
    with db.begin():
        scope = manager_scope(db, request, tenant, branch, write=True)
        tenant_lock(db, scope)
        item = scoped_row(db, scope, outbox, ident)
        convo = lock_conversation(db, scope, item["conversation_id"])
        old = (
            db.execute(
                select(delivery).where(
                    own_scope(delivery, scope),
                    (delivery.c.outbox_id == ident)
                    | (delivery.c.logical_key == payload.logical_key),
                )
            )
            .mappings()
            .all()
        )
        if old:
            if len(old) == 1 and all(
                old[0][key] == value
                for key, value in {
                    "outbox_id": ident,
                    **payload.model_dump(),
                }.items()
            ):
                return dict(old[0])
            raise HTTPException(409, "Approval key reused")
        if item["draft_code"] != "staff_review" or convo["opted_out"] or convo["human_takeover"]:
            raise HTTPException(409, "Manual review only")
        if convo["assigned_to"] != scope.membership_id and scope.role != "owner":
            raise HTTPException(403, "Assignee approval required")
        job = uuid4()
        row = (
            db.execute(
                insert(delivery)
                .values(
                    id=job,
                    **scoped_values(scope),
                    outbox_id=ident,
                    **payload.model_dump(),
                    state="queued",
                    attempts=0,
                    next_at=clock(),
                    reason="approved",
                )
                .returning(delivery)
            )
            .mappings()
            .one()
        )
        journal(db, scope, job, "queued", "approved", 0)
        return dict(row)


def outcome(scenario, attempt, logical_key, now):
    """No external effect. A bounded deterministic failure simulator."""
    if scenario == "success":
        return "simulated", "preview_receipt", now, f"demo-message-{logical_key.hex}"
    if scenario == "transient" and attempt < 3:
        jitter = logical_key.int % 7
        return (
            "retry",
            "temporary_failure",
            now + timedelta(seconds=15 * 2 ** (attempt - 1) + jitter),
            None,
        )
    if scenario == "ambiguous":
        return "review", "ambiguous_delivery", now, None
    return "failed", "retry_exhausted" if scenario == "transient" else scenario, now, None


def finish(db, scope, job, state, reason, attempt, when, ref=None):
    db.execute(
        update(delivery)
        .where(own_scope(delivery, scope), delivery.c.id == job["id"])
        .values(state=state, reason=reason, attempts=attempt, next_at=when, provider_ref=ref)
    )
    journal(db, scope, job["id"], state, reason, attempt)


def suppress_pending(db, scope, conversation_id, reason):
    """Caller holds account lock; terminally suppress queued deliveries."""
    jobs = (
        db.execute(
            select(delivery)
            .join(outbox, delivery.c.outbox_id == outbox.c.id)
            .where(
                own_scope(delivery, scope),
                own_scope(outbox, scope),
                outbox.c.conversation_id == conversation_id,
                delivery.c.state.in_(("queued", "retry")),
            )
        )
        .mappings()
        .all()
    )
    for job in jobs:
        finish(db, scope, job, "suppressed", reason, job["attempts"], clock())


@router.post("/dispatch")
def dispatch(
    tenant: UUID,
    branch: UUID,
    request: Request,
    db: Db,
    limit: Annotated[int, Query(ge=1, le=20)] = 10,
):
    settings = get_settings()
    now = clock()
    with db.begin():
        scope = manager_scope(db, request, tenant, branch, write=True)
        tenant_lock(db, scope)
        policy = control_row(db, scope, now)
        if (
            not settings.preview_dispatch_enabled
            or settings.outbound_mode != "fake"
            or policy["paused"]
        ):
            return {"processed": 0, "reason": "paused"}
        count = policy["attempts"] if policy["day"] == now.date() else 0
        jobs = (
            db.execute(
                select(delivery)
                .where(
                    own_scope(delivery, scope),
                    delivery.c.state.in_(("queued", "retry")),
                    delivery.c.next_at <= now,
                )
                .order_by(delivery.c.next_at, delivery.c.id)
                .limit(limit)
            )
            .mappings()
            .all()
        )
        processed = 0
        for job in jobs:
            item = scoped_row(db, scope, outbox, job["outbox_id"])
            convo = lock_conversation(db, scope, item["conversation_id"])
            job = scoped_row(db, scope, delivery, job["id"])
            if job["state"] not in {"queued", "retry"}:
                continue
            source = scoped_row(db, scope, inbox, item["inbox_id"])
            active = db.execute(
                text("SELECT public.resolve_preview_channel(:account)"),
                {"account": source["account_id"]},
            ).scalar_one()
            consent = (
                db.execute(
                    select(permission).where(
                        own_scope(permission, scope),
                        permission.c.conversation_id == convo["id"],
                    )
                )
                .mappings()
                .one_or_none()
                or {}
            )
            fresh = clock()
            if fresh.date() != now.date():
                break  # Next invocation starts a new UTC budget day.
            purpose = job["purpose"]
            decision = check_eligibility(
                Eligibility(
                    now=fresh,
                    last_inbound=convo["last_inbound_at"],
                    purpose=purpose,
                    connection_active=active == convo["connection_id"],
                    global_paused=False,
                    tenant_paused=False,
                    human_takeover=convo["human_takeover"],
                    opted_out=convo["opted_out"],
                    consent=bool(consent.get(f"{purpose}_consent")),
                    template_approved=bool(consent.get(f"{purpose}_template")),
                    remaining_sends=settings.preview_daily_cap - count,
                    branch_open=next_open(fresh) == fresh,
                    booking_allows=True,
                )
            )
            attempt = job["attempts"]
            if not decision.allowed:
                state, reason, when, receipt = "suppressed", decision.reason, fresh, None
            else:
                attempt += 1
                count += 1
                state, reason, when, receipt = outcome(
                    job["scenario"], attempt, job["logical_key"], fresh
                )
            finish(db, scope, job, state, reason, attempt, when, receipt)
            processed += 1
            if reason in {"invalid_credentials", "rejected"}:
                db.execute(
                    update(control)
                    .where(control.c.tenant_id == scope.tenant_id)
                    .values(paused=True)
                )
                break
        db.execute(
            update(control)
            .where(control.c.tenant_id == scope.tenant_id)
            .values(day=now.date(), attempts=count)
        )
        return {"processed": processed, "attempts_today": count}


@router.get("/deliveries")
def listing(
    tenant: UUID,
    branch: UUID,
    request: Request,
    db: Db,
    limit: Annotated[int, Query(ge=1, le=100)] = 50,
):
    with db.begin():
        scope = manager_scope(db, request, tenant, branch)
        return [
            dict(row)
            for row in db.execute(
                select(delivery)
                .where(own_scope(delivery, scope))
                .order_by(delivery.c.created_at.desc(), delivery.c.id)
                .limit(limit)
            ).mappings()
        ]


@router.get("/deliveries/{ident}/history")
def history(tenant: UUID, branch: UUID, ident: UUID, request: Request, db: Db):
    with db.begin():
        scope = manager_scope(db, request, tenant, branch)
        scoped_row(db, scope, delivery, ident)
        return [
            dict(row)
            for row in db.execute(
                select(delivery_event)
                .where(
                    own_scope(delivery_event, scope),
                    delivery_event.c.delivery_id == ident,
                )
                .order_by(delivery_event.c.created_at, delivery_event.c.id)
                .limit(100)
            ).mappings()
        ]


@router.post("/deliveries/{ident}/close-review")
def close_review(tenant: UUID, branch: UUID, ident: UUID, request: Request, db: Db):
    with db.begin():
        scope = manager_scope(db, request, tenant, branch, write=True)
        tenant_lock(db, scope)
        job = scoped_row(db, scope, delivery, ident)
        if job["state"] != "review":
            raise HTTPException(409, "Review required")
        # No verified receipt exists in the ambiguous simulation: never replay it.
        finish(db, scope, job, "failed", "manual_closed_unknown", job["attempts"], clock())
        return {"state": "failed"}
