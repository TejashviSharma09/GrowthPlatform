"""Explicit demo inventory setup, allocation and hold expiration."""

from datetime import UTC, datetime
from typing import Annotated
from uuid import UUID, uuid4

from fastapi import APIRouter, HTTPException, Query, Request
from pydantic import AwareDatetime, Field, field_validator
from sqlalchemy import insert, select
from sqlalchemy.exc import IntegrityError

from app.modules.bookings.models import reservation
from app.modules.bookings.routes import present
from app.modules.bookings.service import change_state, lock_reservation, scoped_values
from app.modules.capacity.models import resource, shared_session
from app.modules.capacity.service import confirm_hold, hold
from app.modules.crm.routes import own_scope
from app.modules.crm.service import StrictModel
from app.modules.identity.auth import Db
from app.modules.quotes.routes import manager_scope

router = APIRouter(prefix="/v1/capacity", tags=["capacity"])


class ResourceInput(StrictModel):
    label: str = Field(min_length=1, max_length=80, pattern=r"^[A-Za-z0-9 _-]+$")
    cleanup_minutes: int = Field(strict=True, ge=0, le=120)


class SessionInput(StrictModel):
    label: str = Field(min_length=1, max_length=80, pattern=r"^[A-Za-z0-9 _-]+$")
    starts_at: AwareDatetime
    ends_at: AwareDatetime
    capacity: int = Field(strict=True, ge=1, le=10000)


class HoldInput(StrictModel):
    expected_version: int = Field(strict=True, ge=1)
    resource_ids: list[UUID] = Field(default_factory=list, max_length=10)
    session_id: UUID | None = None

    @field_validator("resource_ids")
    @classmethod
    def unique_resources(cls, values):
        if len(values) != len(set(values)):
            raise ValueError("Duplicate resource")
        return values


class VersionInput(StrictModel):
    expected_version: int = Field(strict=True, ge=1)


@router.post("/resources", status_code=201)
def add_resource(tenant: UUID, branch: UUID, payload: ResourceInput, request: Request, db: Db):
    try:
        with db.begin():
            scope = manager_scope(db, request, tenant, branch, write=True)
            row = (
                db.execute(
                    insert(resource)
                    .values(id=uuid4(), **scoped_values(scope), **payload.model_dump())
                    .returning(resource)
                )
                .mappings()
                .one()
            )
            return dict(row)
    except IntegrityError as exc:
        if getattr(exc.orig, "sqlstate", None) == "23505":
            raise HTTPException(409, "Resource already exists") from None
        raise


@router.post("/sessions", status_code=201)
def add_session(tenant: UUID, branch: UUID, payload: SessionInput, request: Request, db: Db):
    if not datetime.now(UTC) < payload.starts_at < payload.ends_at:
        raise HTTPException(422, "Future session interval required")
    try:
        with db.begin():
            scope = manager_scope(db, request, tenant, branch, write=True)
            row = (
                db.execute(
                    insert(shared_session)
                    .values(id=uuid4(), **scoped_values(scope), **payload.model_dump(), reserved=0)
                    .returning(shared_session)
                )
                .mappings()
                .one()
            )
            return dict(row)
    except IntegrityError as exc:
        if getattr(exc.orig, "sqlstate", None) == "23505":
            raise HTTPException(409, "Session already exists") from None
        raise


@router.get("")
def inventory(
    tenant: UUID,
    branch: UUID,
    request: Request,
    db: Db,
    limit: Annotated[int, Query(ge=1, le=100)] = 50,
):
    with db.begin():
        scope = manager_scope(db, request, tenant, branch)
        return {
            table.name: [
                dict(row)
                for row in db.execute(
                    select(table).where(own_scope(table, scope)).order_by(table.c.id).limit(limit)
                ).mappings()
            ]
            for table in (resource, shared_session)
        }


@router.post("/{booking_id}/hold")
def claim(
    tenant: UUID, branch: UUID, booking_id: UUID, payload: HoldInput, request: Request, db: Db
):
    with db.begin():
        scope = manager_scope(db, request, tenant, branch, write=True)
        booking = lock_reservation(db, scope, booking_id)
        return present(hold(db, scope, booking, payload))


@router.post("/{booking_id}/confirm")
def confirm(
    tenant: UUID, branch: UUID, booking_id: UUID, payload: VersionInput, request: Request, db: Db
):
    with db.begin():
        scope = manager_scope(db, request, tenant, branch, write=True)
        booking = lock_reservation(db, scope, booking_id)
        if booking["version"] != payload.expected_version:
            raise HTTPException(409, "Reservation changed")
        return present(confirm_hold(db, scope, booking, reason="zero_deposit"))


@router.post("/expire")
def expire(
    tenant: UUID,
    branch: UUID,
    request: Request,
    db: Db,
    limit: Annotated[int, Query(ge=1, le=100)] = 50,
):
    with db.begin():
        scope = manager_scope(db, request, tenant, branch, write=True)
        rows = (
            db.execute(
                select(reservation)
                .where(
                    own_scope(reservation, scope),
                    reservation.c.status == "held",
                    reservation.c.hold_until <= datetime.now(UTC),
                )
                .order_by(reservation.c.id)
                .limit(limit)
                .with_for_update(skip_locked=True)
            )
            .mappings()
            .all()
        )
        for row in rows:
            change_state(db, scope, row, "expired", "hold_expired")
        return {"expired": len(rows)}
