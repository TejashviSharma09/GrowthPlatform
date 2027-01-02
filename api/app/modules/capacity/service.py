"""Claim exclusive resources or shared seats atomically under booking row lock."""

from datetime import UTC, datetime, timedelta
from uuid import uuid4

from fastapi import HTTPException
from sqlalchemy import insert, select, update
from sqlalchemy.exc import IntegrityError

from app.modules.bookings.service import change_state, scoped_values
from app.modules.capacity.models import allocation, resource, seat_claim, shared_session
from app.modules.crm.routes import own_scope
from app.modules.quotes.models import quote_version


def quote_for_booking(db, scope, booking):
    return (
        db.execute(
            select(quote_version).where(
                own_scope(quote_version, scope), quote_version.c.id == booking["quote_id"]
            )
        )
        .mappings()
        .one()
    )


def hold(db, scope, booking, payload):
    now = datetime.now(UTC)
    if booking["version"] != payload.expected_version or booking["status"] != "requested":
        raise HTTPException(409, "Reservation changed or already allocated")
    quote = quote_for_booking(db, scope, booking)
    expiry = min(now + timedelta(minutes=15), booking["starts_at"], quote["expires_at"])
    if quote["status"] != "accepted" or expiry <= now:
        raise HTTPException(409, "Quote or slot expired")
    if booking["mode"] == "exclusive" and payload.resource_ids and payload.session_id is None:
        ids = sorted(payload.resource_ids)
        resources = (
            db.execute(
                select(resource)
                .where(own_scope(resource, scope), resource.c.id.in_(ids))
                .order_by(resource.c.id)
            )
            .mappings()
            .all()
        )
        if len(resources) != len(ids):
            raise HTTPException(404, "Resource not found")
        try:
            with db.begin_nested():
                for item in resources:
                    # Exclusion constraint arbitrates all concurrent writers.
                    db.execute(
                        insert(allocation).values(
                            id=uuid4(),
                            **scoped_values(scope),
                            reservation_id=booking["id"],
                            resource_id=item["id"],
                            starts_at=booking["starts_at"],
                            blocked_until=booking["ends_at"]
                            + timedelta(minutes=item["cleanup_minutes"]),
                            active=True,
                        )
                    )
        except IntegrityError as exc:
            if getattr(exc.orig, "sqlstate", None) == "23P01":
                raise HTTPException(409, "Resource unavailable") from None
            raise
    elif booking["mode"] == "shared" and payload.session_id and not payload.resource_ids:
        quantity = quote["quantity"]
        result = db.execute(
            update(shared_session)
            .where(
                own_scope(shared_session, scope),
                shared_session.c.id == payload.session_id,
                shared_session.c.starts_at == booking["starts_at"],
                shared_session.c.ends_at == booking["ends_at"],
                shared_session.c.reserved + quantity <= shared_session.c.capacity,
            )
            .values(reserved=shared_session.c.reserved + quantity)
        )
        if result.rowcount != 1:
            raise HTTPException(409, "Session unavailable or insufficient seats")
        db.execute(
            insert(seat_claim).values(
                id=uuid4(),
                **scoped_values(scope),
                reservation_id=booking["id"],
                session_id=payload.session_id,
                quantity=quantity,
                active=True,
            )
        )
    else:
        raise HTTPException(422, "Choose capacity matching reservation mode")
    return change_state(
        db,
        scope,
        booking,
        "held",
        "capacity_claimed",
        expected_version=payload.expected_version,
        hold_until=expiry,
    )


def confirm_hold(db, scope, booking, *, reason, paid=False):
    now = datetime.now(UTC)
    if booking["status"] != "held" or booking["hold_until"] <= now or booking["starts_at"] <= now:
        raise HTTPException(409, "No valid hold")
    quote = quote_for_booking(db, scope, booking)
    if quote["status"] != "accepted" or quote["expires_at"] <= now:
        raise HTTPException(409, "Quote expired")
    if quote["deposit_minor"] > 0 and not paid:
        raise HTTPException(409, "Verified deposit required")
    return change_state(db, scope, booking, "confirmed", reason)
