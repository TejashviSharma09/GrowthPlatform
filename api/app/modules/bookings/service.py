"""Transaction-owned booking operations used by the API and payment processor."""

from datetime import UTC, datetime
from uuid import uuid4

from fastapi import HTTPException
from sqlalchemy import insert, select, text, update

from app.modules.bookings.models import booking_event, reservation
from app.modules.bookings.states import RESERVATION, occupies_capacity, transition_allowed
from app.modules.capacity.repository import release_capacity
from app.modules.crm.routes import own_scope


def scoped_values(scope):
    return {"tenant_id": scope.tenant_id, "branch_id": scope.branch_id}


def series_lock(db, scope, key):
    db.execute(
        text("SELECT pg_advisory_xact_lock(hashtextextended(:key, 0))"),
        {"key": f"booking:{scope.tenant_id}:{scope.branch_id}:{key}"},
    )


def lock_reservation(db, scope, booking_id):
    row = (
        db.execute(
            select(reservation)
            .where(own_scope(reservation, scope), reservation.c.id == booking_id)
            .with_for_update()
        )
        .mappings()
        .one_or_none()
    )
    if row is None:
        raise HTTPException(404, "Reservation not found")
    return row


def journal(db, scope, booking_id, version, status, reason):
    db.execute(
        insert(booking_event).values(
            id=uuid4(),
            **scoped_values(scope),
            reservation_id=booking_id,
            version=version,
            status=status,
            actor_id=scope.membership_id,
            reason=reason,
        )
    )


def change_state(db, scope, row, target, reason, *, expected_version=None, **values):
    if expected_version is not None and row["version"] != expected_version:
        raise HTTPException(409, "Reservation changed")
    if row["status"] == target:
        return dict(row)
    if not transition_allowed(RESERVATION, row["status"], target):
        raise HTTPException(409, "Invalid reservation transition")
    new_version = row["version"] + 1
    result = (
        db.execute(
            update(reservation)
            .where(own_scope(reservation, scope), reservation.c.id == row["id"])
            .values(status=target, version=new_version, **values)
            .returning(reservation)
        )
        .mappings()
        .one()
    )
    if occupies_capacity(row["status"]) and not occupies_capacity(target):
        release_capacity(db, scope, row["id"])
    journal(db, scope, row["id"], new_version, target, reason)
    return dict(result)


def manual_transition(db, scope, row, payload):
    now = datetime.now(UTC)
    target = payload.status
    if row["mode"] != "manual" and target == "confirmed":
        raise HTTPException(409, "Capacity allocation is required")
    if target == "confirmed":
        if not payload.external_ref or row["starts_at"] <= now:
            raise HTTPException(422, "Future interval and verified diary reference required")
    elif payload.external_ref is not None:
        raise HTTPException(422, "Reference is valid for confirmation only")
    if target == "expired" and (row["hold_until"] or row["starts_at"]) > now:
        raise HTTPException(409, "Request has not expired")
    if target in {"completed", "no_show"} and row["ends_at"] > now:
        raise HTTPException(409, "Reservation has not ended")
    values = {"external_ref": payload.external_ref} if target == "confirmed" else {}
    return change_state(
        db, scope, row, target, "manual", expected_version=payload.expected_version, **values
    )
