"""Idempotent capacity release, called inside the locked reservation transaction."""

from sqlalchemy import update

from app.modules.capacity.models import allocation, seat_claim, shared_session
from app.modules.crm.routes import own_scope


def release_capacity(db, scope, booking_id):
    db.execute(
        update(allocation)
        .where(
            own_scope(allocation, scope),
            allocation.c.reservation_id == booking_id,
            allocation.c.active.is_(True),
        )
        .values(active=False)
    )
    claim = db.execute(
        update(seat_claim)
        .where(
            own_scope(seat_claim, scope),
            seat_claim.c.reservation_id == booking_id,
            seat_claim.c.active.is_(True),
        )
        .values(active=False)
        .returning(seat_claim.c.session_id, seat_claim.c.quantity)
    ).one_or_none()
    if claim is not None:
        result = db.execute(
            update(shared_session)
            .where(
                own_scope(shared_session, scope),
                shared_session.c.id == claim.session_id,
                shared_session.c.reserved >= claim.quantity,
            )
            .values(reserved=shared_session.c.reserved - claim.quantity)
        )
        if result.rowcount != 1:
            raise RuntimeError("Capacity counter invariant violated")
