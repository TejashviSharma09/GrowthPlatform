"""Manager/owner local bookings. No gateway or inventory side effects in Task 4.2."""

import hashlib
from datetime import UTC, datetime, timedelta
from typing import Annotated, Literal
from uuid import UUID, uuid4
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from fastapi import APIRouter, HTTPException, Query, Request
from pydantic import AwareDatetime, Field
from sqlalchemy import insert, select

from app.modules.bookings.models import booking_event, reservation
from app.modules.bookings.service import (
    journal,
    lock_reservation,
    manual_transition,
    scoped_values,
    series_lock,
)
from app.modules.crm.routes import own_scope
from app.modules.crm.service import StrictModel
from app.modules.identity.auth import Db
from app.modules.quotes.models import quote_version
from app.modules.quotes.routes import manager_scope

router = APIRouter(prefix="/v1/reservations", tags=["bookings"])


class BookingRequest(StrictModel):
    quote_id: UUID
    operation_key: UUID
    mode: Literal["manual", "exclusive", "shared"] = "manual"
    starts_at: AwareDatetime
    ends_at: AwareDatetime
    venue_timezone: str = Field(min_length=1, max_length=64)


class BookingChange(StrictModel):
    status: Literal["confirmed", "cancelled", "expired", "completed", "no_show", "needs_review"]
    expected_version: int = Field(strict=True, ge=1)
    external_ref: str | None = Field(default=None, pattern=r"^[A-Za-z0-9_-]{1,100}$")


def present(row):
    return {k: v for k, v in row.items() if k not in {"payload_hash", "operation_key"}}


@router.post("", status_code=201)
def create(tenant: UUID, branch: UUID, payload: BookingRequest, request: Request, db: Db):
    with db.begin():
        scope = manager_scope(db, request, tenant, branch, write=True)
        series_lock(db, scope, f"op:{payload.operation_key}")
        series_lock(db, scope, f"quote:{payload.quote_id}")
        digest = hashlib.sha256(payload.model_dump_json().encode()).hexdigest()
        old = (
            db.execute(
                select(reservation).where(
                    own_scope(reservation, scope),
                    reservation.c.operation_key == payload.operation_key,
                )
            )
            .mappings()
            .one_or_none()
        )
        if old is not None:
            if old["payload_hash"] != digest:
                raise HTTPException(409, "Operation key already used")
            return present(old)
        quote = (
            db.execute(
                select(quote_version).where(
                    own_scope(quote_version, scope), quote_version.c.id == payload.quote_id
                )
            )
            .mappings()
            .one_or_none()
        )
        now = datetime.now(UTC)
        if quote is None:
            raise HTTPException(404, "Quote not found")
        if quote["status"] != "accepted" or quote["expires_at"] <= now:
            raise HTTPException(409, "Current accepted, unexpired quote required")
        if db.execute(
            select(reservation.c.id).where(
                own_scope(reservation, scope), reservation.c.quote_id == payload.quote_id
            )
        ).first():
            raise HTTPException(409, "Quote already has a reservation")
        try:
            ZoneInfo(payload.venue_timezone)
        except (ZoneInfoNotFoundError, ValueError):
            raise HTTPException(422, "Unknown venue timezone") from None
        if not now < payload.starts_at < payload.ends_at <= now + timedelta(days=365):
            raise HTTPException(422, "Invalid future interval")
        if payload.ends_at - payload.starts_at > timedelta(days=7):
            raise HTTPException(422, "Interval exceeds demo limit")
        row = (
            db.execute(
                insert(reservation)
                .values(
                    id=uuid4(),
                    **scoped_values(scope),
                    quote_id=payload.quote_id,
                    operation_key=payload.operation_key,
                    payload_hash=digest,
                    mode=payload.mode,
                    status="requested",
                    version=1,
                    starts_at=payload.starts_at.astimezone(UTC),
                    ends_at=payload.ends_at.astimezone(UTC),
                    venue_timezone=payload.venue_timezone,
                )
                .returning(reservation)
            )
            .mappings()
            .one()
        )
        journal(db, scope, row["id"], 1, "requested", "create")
        return present(row)


@router.get("")
def listing(
    tenant: UUID,
    branch: UUID,
    request: Request,
    db: Db,
    limit: Annotated[int, Query(ge=1, le=100)] = 50,
    offset: Annotated[int, Query(ge=0, le=10000)] = 0,
):
    with db.begin():
        scope = manager_scope(db, request, tenant, branch)
        rows = db.execute(
            select(reservation)
            .where(own_scope(reservation, scope))
            .order_by(reservation.c.created_at.desc(), reservation.c.id)
            .limit(limit)
            .offset(offset)
        ).mappings()
        return [present(row) for row in rows]


@router.patch("/{booking_id}")
def change(
    tenant: UUID, branch: UUID, booking_id: UUID, payload: BookingChange, request: Request, db: Db
):
    with db.begin():
        scope = manager_scope(db, request, tenant, branch, write=True)
        row = lock_reservation(db, scope, booking_id)
        return present(manual_transition(db, scope, row, payload))


@router.get("/{booking_id}/journal")
def events(tenant: UUID, branch: UUID, booking_id: UUID, request: Request, db: Db):
    with db.begin():
        scope = manager_scope(db, request, tenant, branch)
        rows = db.execute(
            select(booking_event)
            .where(own_scope(booking_event, scope), booking_event.c.reservation_id == booking_id)
            .order_by(booking_event.c.version)
            .limit(100)
        ).mappings()
        return [dict(row) for row in rows]
