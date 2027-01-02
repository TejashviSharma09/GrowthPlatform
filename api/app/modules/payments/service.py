"""Process verified synthetic events with one atomic business effect."""

import hashlib
from datetime import UTC, datetime
from uuid import uuid4

from fastapi import HTTPException
from sqlalchemy import insert, select, update

from app.modules.bookings.models import payment_attempt, refund
from app.modules.bookings.service import (
    change_state,
    lock_reservation,
    scoped_values,
    series_lock,
)
from app.modules.bookings.states import PAYMENT, REFUND, transition_allowed
from app.modules.capacity.service import quote_for_booking
from app.modules.crm.routes import own_scope
from app.modules.payments.models import payment_inbox, receipt, review_case


def lock_payment(db, scope, payment_id):
    payment = (
        db.execute(
            select(payment_attempt)
            .where(own_scope(payment_attempt, scope), payment_attempt.c.id == payment_id)
            .with_for_update()
        )
        .mappings()
        .one_or_none()
    )
    if payment is None:
        raise HTTPException(404, "Payment attempt not found")
    return payment


def review(db, scope, inbox_id, payment_id, reason):
    db.execute(
        insert(review_case).values(
            id=uuid4(),
            **scoped_values(scope),
            inbox_id=inbox_id,
            payment_id=payment_id,
            reason=reason,
            assigned_to=scope.membership_id,
        )
    )
    return "review"


def process(db, scope, event, raw, gateway):
    """Caller authenticated the raw bytes and owns transaction; no remote calls."""
    series_lock(db, scope, f"event:{event.merchant_ref}:{event.event_id}")
    digest = hashlib.sha256(raw).hexdigest()
    existing = (
        db.execute(
            select(payment_inbox).where(
                own_scope(payment_inbox, scope),
                payment_inbox.c.event_id == event.event_id,
                payment_inbox.c.merchant_ref == event.merchant_ref,
            )
        )
        .mappings()
        .one_or_none()
    )
    if existing is not None:
        if existing["payload_hash"] != digest:
            raise HTTPException(409, "Event ID reused with different body")
        return {"result": existing["result"], "replay": True}
    inbox_id = uuid4()
    db.execute(
        insert(payment_inbox).values(
            id=inbox_id,
            **scoped_values(scope),
            merchant_ref=event.merchant_ref,
            event_id=event.event_id,
            payload_hash=digest,
            kind=event.kind,
            result="received",
        )
    )
    source = (
        db.execute(
            select(payment_attempt).where(
                own_scope(payment_attempt, scope),
                payment_attempt.c.order_ref == event.order_ref,
            )
        )
        .mappings()
        .one_or_none()
    )
    if source is None or event.merchant_ref != gateway.merchant(scope.branch_id):
        result = review(db, scope, inbox_id, None, "merchant_or_order_mismatch")
    else:
        # Global lock order for capture/cancel: reservation, payment, then capture key.
        booking = lock_reservation(db, scope, source["reservation_id"])
        payment = lock_payment(db, scope, source["id"])
        if event.currency != payment["currency"] or event.merchant_ref != payment["merchant_ref"]:
            result = review(db, scope, inbox_id, payment["id"], "merchant_or_currency_mismatch")
        elif event.kind.startswith("refund_"):
            result = process_refund(db, scope, payment, event, inbox_id)
        elif event.amount_minor != payment["amount_minor"]:
            result = review(db, scope, inbox_id, payment["id"], "amount_mismatch")
        elif event.kind == "captured":
            result = capture(db, scope, booking, payment, event, inbox_id)
        elif event.kind == "disputed":
            if payment["payment_ref"] != event.payment_ref or payment["status"] != "captured":
                result = review(db, scope, inbox_id, payment["id"], "dispute_mismatch")
            else:
                db.execute(
                    update(payment_attempt)
                    .where(own_scope(payment_attempt, scope), payment_attempt.c.id == payment["id"])
                    .values(status="disputed")
                )
                result = review(db, scope, inbox_id, payment["id"], "dispute")
        else:
            # Monotonic capture: late pending/failed/unknown cannot reverse it.
            if transition_allowed(PAYMENT, payment["status"], event.kind):
                db.execute(
                    update(payment_attempt)
                    .where(own_scope(payment_attempt, scope), payment_attempt.c.id == payment["id"])
                    .values(status=event.kind)
                )
                result = "applied"
            else:
                result = "ignored"
    db.execute(
        update(payment_inbox)
        .where(own_scope(payment_inbox, scope), payment_inbox.c.id == inbox_id)
        .values(result=result)
    )
    return {"result": result, "replay": False}


def capture(db, scope, booking, payment, event, inbox_id):
    if not event.payment_ref:
        return review(db, scope, inbox_id, payment["id"], "missing_capture_reference")
    series_lock(db, scope, f"capture:{event.payment_ref}")
    existing = (
        db.execute(
            select(receipt).where(
                own_scope(receipt, scope),
                receipt.c.payment_ref == event.payment_ref,
                receipt.c.merchant_ref == payment["merchant_ref"],
            )
        )
        .mappings()
        .one_or_none()
    )
    if existing is not None:
        if existing["payment_id"] == payment["id"]:
            return "ignored"
        return review(db, scope, inbox_id, payment["id"], "capture_reference_reused")
    if not transition_allowed(PAYMENT, payment["status"], "captured"):
        return review(db, scope, inbox_id, payment["id"], "conflicting_capture")
    db.execute(
        update(payment_attempt)
        .where(own_scope(payment_attempt, scope), payment_attempt.c.id == payment["id"])
        .values(status="captured", payment_ref=event.payment_ref)
    )
    db.execute(
        insert(receipt).values(
            id=uuid4(),
            **scoped_values(scope),
            payment_id=payment["id"],
            merchant_ref=payment["merchant_ref"],
            payment_ref=event.payment_ref,
            amount_minor=payment["amount_minor"],
            currency=payment["currency"],
        )
    )
    now = datetime.now(UTC)
    if booking["mode"] != "manual" and booking["status"] == "held":
        quote = quote_for_booking(db, scope, booking)
        if (
            booking["hold_until"] > now
            and booking["starts_at"] > now
            and quote["expires_at"] > now
            and quote["status"] == "accepted"
        ):
            # Same transaction as capture and receipt. No network or notification.
            change_state(db, scope, booking, "confirmed", "verified_deposit")
            return "applied"
        change_state(db, scope, booking, "expired", "late_capture_expired")
        return review(db, scope, inbox_id, payment["id"], "late_capture")
    if booking["status"] == "confirmed":
        return "applied"
    # Manual diary verification or terminal booking: preserve captured funds, never oversell.
    return review(db, scope, inbox_id, payment["id"], "manual_or_unavailable_booking")


def process_refund(db, scope, payment, event, inbox_id):
    row = (
        db.execute(
            select(refund)
            .where(
                own_scope(refund, scope),
                refund.c.payment_id == payment["id"],
                refund.c.external_ref == event.refund_ref,
            )
            .with_for_update()
        )
        .mappings()
        .one_or_none()
    )
    if (
        row is None
        or payment["payment_ref"] != event.payment_ref
        or row["amount_minor"] != event.amount_minor
    ):
        return review(db, scope, inbox_id, payment["id"], "refund_mismatch")
    target = {"refund_settled": "settled", "refund_unknown": "pending_reconciliation"}[event.kind]
    if row["status"] == target or row["status"] == "settled":
        return "ignored"
    if not transition_allowed(REFUND, row["status"], target):
        return review(db, scope, inbox_id, payment["id"], "refund_state_conflict")
    db.execute(
        update(refund)
        .where(own_scope(refund, scope), refund.c.id == row["id"])
        .values(status=target, version=row["version"] + 1)
    )
    if target == "pending_reconciliation":
        return review(db, scope, inbox_id, payment["id"], "refund_unknown")
    return "applied"
