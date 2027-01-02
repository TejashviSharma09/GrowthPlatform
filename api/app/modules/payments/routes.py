"""Disabled-by-default synthetic checkout and signed local callback interface."""

from datetime import UTC, datetime
from typing import Annotated, Literal
from uuid import UUID, uuid4

from fastapi import APIRouter, Depends, Header, HTTPException, Query, Request
from pydantic import Field, ValidationError
from sqlalchemy import func, insert, select, update

from app.core.settings import get_settings
from app.modules.bookings.models import payment_attempt, refund
from app.modules.bookings.service import lock_reservation, scoped_values, series_lock
from app.modules.bookings.states import REFUND, transition_allowed
from app.modules.capacity.service import quote_for_booking
from app.modules.crm.routes import own_scope
from app.modules.crm.service import StrictModel
from app.modules.identity.auth import Db
from app.modules.payments.gateway import FakeGateway
from app.modules.payments.models import receipt, review_case
from app.modules.payments.service import lock_payment, process
from app.modules.quotes.routes import manager_scope

router = APIRouter(prefix="/v1/payments", tags=["demo-payments"])
Ref = Annotated[str, Field(pattern=r"^[A-Za-z0-9_-]{1,100}$")]


def gateway():
    settings = get_settings()
    if settings.checkout_mode != "fake" or settings.fake_checkout_secret is None:
        raise HTTPException(503, "Demo checkout disabled")
    return FakeGateway(settings.fake_checkout_secret.get_secret_value())


class Checkout(StrictModel):
    operation_key: UUID
    reservation_id: UUID


class Event(StrictModel):
    event_id: Ref
    merchant_ref: Ref
    order_ref: Ref
    payment_ref: Ref | None = None
    refund_ref: Ref | None = None
    kind: Literal[
        "pending", "captured", "failed", "unknown", "disputed", "refund_settled", "refund_unknown"
    ]
    amount_minor: int = Field(strict=True, ge=1, le=20_000_000_000)
    currency: str = Field(pattern=r"^[A-Z]{3}$")


class RefundRequest(StrictModel):
    operation_key: UUID
    payment_id: UUID
    amount_minor: int = Field(strict=True, ge=1, le=20_000_000_000)


class RefundChange(StrictModel):
    expected_version: int = Field(strict=True, ge=1)
    status: Literal["approved", "submitted", "failed"]


class Resolution(StrictModel):
    resolution_ref: Ref


@router.post("/checkout", status_code=201)
def checkout(tenant: UUID, branch: UUID, payload: Checkout, request: Request, db: Db):
    adapter = gateway()
    with db.begin():
        scope = manager_scope(db, request, tenant, branch, write=True)
        series_lock(db, scope, f"payment-op:{payload.operation_key}")
        booking = lock_reservation(db, scope, payload.reservation_id)
        old = (
            db.execute(
                select(payment_attempt).where(
                    own_scope(payment_attempt, scope),
                    payment_attempt.c.operation_key == payload.operation_key,
                )
            )
            .mappings()
            .one_or_none()
        )
        if old is not None:
            if old["reservation_id"] != payload.reservation_id:
                raise HTTPException(409, "Operation key reused")
            attempt_id = old["id"]
        else:
            quote = quote_for_booking(db, scope, booking)
            now = datetime.now(UTC)
            if (
                quote["status"] != "accepted"
                or quote["expires_at"] <= now
                or booking["starts_at"] <= now
                or quote["deposit_minor"] <= 0
                or (
                    booking["mode"] != "manual"
                    and (booking["status"] != "held" or booking["hold_until"] <= now)
                )
                or (
                    booking["mode"] == "manual"
                    and booking["status"] not in {"requested", "confirmed"}
                )
            ):
                raise HTTPException(409, "Valid booking and positive deposit required")
            if db.execute(
                select(payment_attempt.c.id).where(
                    own_scope(payment_attempt, scope),
                    payment_attempt.c.reservation_id == booking["id"],
                )
            ).first():
                raise HTTPException(409, "Reservation already has a deposit attempt")
            attempt_id = uuid4()
            db.execute(
                insert(payment_attempt).values(
                    id=attempt_id,
                    **scoped_values(scope),
                    reservation_id=booking["id"],
                    operation_key=payload.operation_key,
                    merchant_ref=adapter.merchant(branch),
                    provider="fake",
                    order_ref=adapter.order(attempt_id),
                    status="created",
                    amount_minor=quote["deposit_minor"],
                    currency="INR",
                )
            )
    # First transaction has committed. Fake order recovery is deterministic; no remote call.
    order_ref = adapter.order(attempt_id)
    with db.begin():
        scope = manager_scope(db, request, tenant, branch, write=True)
        attempt = lock_payment(db, scope, attempt_id)
        if attempt["status"] == "created":
            attempt = (
                db.execute(
                    update(payment_attempt)
                    .where(
                        own_scope(payment_attempt, scope),
                        payment_attempt.c.id == attempt_id,
                    )
                    .values(status="pending")
                    .returning(payment_attempt)
                )
                .mappings()
                .one()
            )
        return {
            "attempt_id": attempt_id,
            "order_ref": order_ref,
            "merchant_ref": attempt["merchant_ref"],
            "amount_minor": attempt["amount_minor"],
            "currency": attempt["currency"],
            "status": attempt["status"],
            "checkout_mode": "fake",
            "checkout_url": None,
        }


async def verified_event(
    request: Request,
    signature: Annotated[str, Header(alias="X-Demo-Signature", max_length=64)],
):
    adapter = gateway()
    # A bounded stream; do not buffer arbitrary provider bodies.
    raw = bytearray()
    async for part in request.stream():
        if len(raw) + len(part) > 4096:
            raise HTTPException(413, "Event too large")
        raw.extend(part)
    body = bytes(raw)
    if not adapter.verify(body, signature):
        raise HTTPException(403, "Invalid signature")
    try:
        event = Event.model_validate_json(body)
    except ValidationError:
        raise HTTPException(422, "Invalid event") from None
    return event, body


@router.post("/events")
def callback(
    tenant: UUID,
    branch: UUID,
    request: Request,
    db: Db,
    verified: Annotated[tuple[Event, bytes], Depends(verified_event)],
):
    # This synthetic callback also requires a staff session/CSRF; not a public provider webhook.
    event, body = verified
    with db.begin():
        scope = manager_scope(db, request, tenant, branch, write=True)
        return process(db, scope, event, body, gateway())


@router.post("/refunds", status_code=201)
def request_refund(tenant: UUID, branch: UUID, payload: RefundRequest, request: Request, db: Db):
    gateway()
    with db.begin():
        scope = manager_scope(db, request, tenant, branch, write=True)
        series_lock(db, scope, f"refund-op:{payload.operation_key}")
        payment = lock_payment(db, scope, payload.payment_id)
        old = (
            db.execute(
                select(refund).where(
                    own_scope(refund, scope),
                    refund.c.operation_key == payload.operation_key,
                )
            )
            .mappings()
            .one_or_none()
        )
        if old is not None:
            if (
                old["payment_id"] != payload.payment_id
                or old["amount_minor"] != payload.amount_minor
            ):
                raise HTTPException(409, "Refund operation reused")
            return dict(old)
        if payment["status"] != "captured":
            raise HTTPException(409, "Captured undisputed payment required")
        committed = db.execute(
            select(func.coalesce(func.sum(refund.c.amount_minor), 0)).where(
                own_scope(refund, scope),
                refund.c.payment_id == payload.payment_id,
                refund.c.status != "failed",
            )
        ).scalar_one()
        if committed + payload.amount_minor > payment["amount_minor"]:
            raise HTTPException(409, "Refund exceeds captured amount")
        return dict(
            db.execute(
                insert(refund)
                .values(
                    id=uuid4(),
                    **scoped_values(scope),
                    **payload.model_dump(),
                    version=1,
                    status="requested",
                )
                .returning(refund)
            )
            .mappings()
            .one()
        )


@router.patch("/refunds/{refund_id}")
def change_refund(
    tenant: UUID, branch: UUID, refund_id: UUID, payload: RefundChange, request: Request, db: Db
):
    adapter = gateway()
    with db.begin():
        scope = manager_scope(db, request, tenant, branch, write=True)
        source = db.execute(
            select(refund.c.payment_id).where(
                own_scope(refund, scope),
                refund.c.id == refund_id,
            )
        ).scalar_one_or_none()
        if source is None:
            raise HTTPException(404, "Refund not found")
        payment = lock_payment(db, scope, source)
        row = (
            db.execute(
                select(refund)
                .where(own_scope(refund, scope), refund.c.id == refund_id)
                .with_for_update()
            )
            .mappings()
            .one()
        )
        if row["version"] != payload.expected_version:
            raise HTTPException(409, "Refund changed")
        if (
            not transition_allowed(REFUND, row["status"], payload.status)
            or (payload.status in {"approved", "submitted"} and payment["status"] != "captured")
            or (payload.status == "failed" and row["status"] not in {"requested", "approved"})
        ):
            raise HTTPException(409, "Invalid refund transition")
        values = {}
        if payload.status == "approved":
            values["approved_by"] = scope.membership_id
        if payload.status == "submitted":
            # Fake provider operation reference only; settlement requires signed callback.
            values["external_ref"] = adapter.refund(refund_id)
        return dict(
            db.execute(
                update(refund)
                .where(own_scope(refund, scope), refund.c.id == refund_id)
                .values(status=payload.status, version=row["version"] + 1, **values)
                .returning(refund)
            )
            .mappings()
            .one()
        )


@router.get("/reconcile")
def reconcile(
    tenant: UUID,
    branch: UUID,
    request: Request,
    db: Db,
    limit: Annotated[int, Query(ge=1, le=100)] = 50,
    offset: Annotated[int, Query(ge=0, le=10000)] = 0,
):
    with db.begin():
        scope = manager_scope(db, request, tenant, branch)
        return {
            table.name: [
                dict(row)
                for row in db.execute(
                    select(table)
                    .where(own_scope(table, scope))
                    .order_by(table.c.created_at.desc(), table.c.id)
                    .offset(offset)
                    .limit(limit)
                ).mappings()
            ]
            for table in (payment_attempt, refund, receipt, review_case)
        }


@router.post("/review/{case_id}/resolve")
def resolve(
    tenant: UUID, branch: UUID, case_id: UUID, payload: Resolution, request: Request, db: Db
):
    with db.begin():
        scope = manager_scope(db, request, tenant, branch, write=True)
        row = (
            db.execute(
                select(review_case)
                .where(
                    own_scope(review_case, scope),
                    review_case.c.id == case_id,
                )
                .with_for_update()
            )
            .mappings()
            .one_or_none()
        )
        if row is None:
            raise HTTPException(404, "Review not found")
        if row["resolved_at"] is not None:
            if row["resolution_ref"] != payload.resolution_ref:
                raise HTTPException(409, "Review already resolved")
            return dict(row)
        return dict(
            db.execute(
                update(review_case)
                .where(
                    own_scope(review_case, scope),
                    review_case.c.id == case_id,
                )
                .values(resolved_at=datetime.now(UTC), resolution_ref=payload.resolution_ref)
                .returning(review_case)
            )
            .mappings()
            .one()
        )
