"""Manager/owner quote creation, approval and manual acceptance for synthetic demos."""

import hashlib
from datetime import UTC, datetime, timedelta
from typing import Annotated, Literal
from uuid import UUID, uuid4

from fastapi import APIRouter, HTTPException, Query, Request
from pydantic import AwareDatetime, BaseModel, Field
from sqlalchemy import and_, insert, select, text, update

from app.modules.catalogue.models import offer_revision
from app.modules.crm.models import customer_request
from app.modules.crm.routes import own_scope, staff_scope
from app.modules.crm.service import StrictModel
from app.modules.identity.auth import Db
from app.modules.identity.scope import Action, authorize
from app.modules.quotes.models import quote_version as quotes
from app.modules.quotes.money import MAX_UNIT, calculate

router = APIRouter(prefix="/v1/quotes", tags=["quotes"])
Minor = Annotated[int, Field(strict=True, ge=0, le=MAX_UNIT)]


class Draft(StrictModel):
    operation_key: UUID
    expected_version: int = Field(strict=True, ge=0)
    quantity: int = Field(strict=True, ge=1, le=100)
    enquiry_unit_minor: Minor | None = None
    travel_minor: Minor = 0
    fee_minor: Minor = 0
    discount_minor: Minor = 0
    deposit_bps: int = Field(strict=True, ge=0, le=10_000)
    cancellation_terms: Literal["manual_review"]
    expires_at: AwareDatetime


class Transition(StrictModel):
    status: Literal["sent", "accepted", "declined", "expired"]
    acceptance_ref: str | None = Field(
        default=None, min_length=1, max_length=100, pattern=r"^[A-Za-z0-9_-]+$"
    )


class QuoteView(BaseModel):
    id: UUID
    tenant_id: UUID
    branch_id: UUID
    request_id: UUID
    version: int
    status: Literal["draft", "sent", "accepted", "expired", "superseded", "declined"]
    offer_revision_id: UUID
    service_name: str
    currency: Literal["INR"]
    tax_treatment: Literal["inclusive", "not_applicable"]
    unit_minor: int
    quantity: int
    travel_minor: int
    fee_minor: int
    discount_minor: int
    subtotal_minor: int
    total_minor: int
    deposit_bps: int
    deposit_minor: int
    balance_minor: int
    cancellation_terms: str
    expires_at: datetime
    created_at: datetime
    created_by: UUID
    approved_by: UUID | None
    approved_at: datetime | None
    accepted_by: UUID | None
    accepted_at: datetime | None
    acceptance_ref: str | None


def manager_scope(db, request, tenant, branch, *, write=False):
    scope = staff_scope(db, request, tenant, branch, write=write)
    authorize(scope, Action.ROUTE_LEAD, tenant, branch)
    return scope


def lock_series(db, scope, request_id):
    db.execute(
        text("SELECT pg_advisory_xact_lock(hashtextextended(:k, 0))"),
        {"k": f"quote:{scope.tenant_id}:{scope.branch_id}:{request_id}"},
    )


def present(row):
    result = dict(row)
    for key in ("payload_hash", "operation_key"):
        result.pop(key, None)
    result["balance_minor"] = result["total_minor"] - result["deposit_minor"]
    return result


@router.get("", response_model=list[QuoteView])
def history(
    tenant: UUID,
    branch: UUID,
    request_id: UUID,
    request: Request,
    db: Db,
    limit: Annotated[int, Query(ge=1, le=100)] = 50,
    offset: Annotated[int, Query(ge=0, le=10000)] = 0,
):
    with db.begin():
        scope = manager_scope(db, request, tenant, branch)
        rows = db.execute(
            select(quotes)
            .where(own_scope(quotes, scope), quotes.c.request_id == request_id)
            .order_by(quotes.c.version.desc())
            .limit(limit)
            .offset(offset)
        ).mappings()
        return [present(row) for row in rows]


@router.post("/{request_id}", status_code=201, response_model=QuoteView)
def draft(
    tenant: UUID, branch: UUID, request_id: UUID, payload: Draft, request: Request, db: Db
):
    with db.begin():
        scope = manager_scope(db, request, tenant, branch, write=True)
        # Lock operation key first, then series; serialize cross-series key reuse too.
        db.execute(
            text("SELECT pg_advisory_xact_lock(hashtextextended(:k, 0))"),
            {"k": f"quote-op:{tenant}:{branch}:{payload.operation_key}"},
        )
        lock_series(db, scope, request_id)
        digest = hashlib.sha256(payload.model_dump_json().encode()).hexdigest()
        existing = (
            db.execute(
                select(quotes).where(
                    own_scope(quotes, scope), quotes.c.operation_key == payload.operation_key
                )
            )
            .mappings()
            .one_or_none()
        )
        if existing is not None:
            if existing["request_id"] != request_id or existing["payload_hash"] != digest:
                raise HTTPException(409, "Operation key already used")
            return present(existing)
        source = db.execute(
            select(
                customer_request.c.price_minor,
                customer_request.c.offer_revision_id,
                offer_revision.c.name,
                offer_revision.c.tax_treatment,
            )
            .join(
                offer_revision,
                and_(
                    offer_revision.c.tenant_id == customer_request.c.tenant_id,
                    offer_revision.c.offer_id == customer_request.c.offer_id,
                    offer_revision.c.id == customer_request.c.offer_revision_id,
                ),
            )
            .where(own_scope(customer_request, scope), customer_request.c.id == request_id)
        ).one_or_none()
        if source is None:
            raise HTTPException(404, "Request not found")
        latest = (
            db.execute(
                select(quotes)
                .where(own_scope(quotes, scope), quotes.c.request_id == request_id)
                .order_by(quotes.c.version.desc())
                .limit(1)
            )
            .mappings()
            .one_or_none()
        )
        version = latest["version"] if latest else 0
        if version != payload.expected_version or (latest and latest["status"] == "accepted"):
            raise HTTPException(409, "Quote changed or already accepted")
        now = datetime.now(UTC)
        if not now < payload.expires_at <= now + timedelta(days=30):
            raise HTTPException(422, "Expiry must be within the next 30 days")
        if source.tax_treatment not in {"inclusive", "not_applicable"}:
            raise HTTPException(422, "Exclusive tax requires a configured tax policy")
        unit = source.price_minor
        if unit is None:
            unit = payload.enquiry_unit_minor
            if unit is None:
                raise HTTPException(422, "Enquiry price required")
        elif payload.enquiry_unit_minor is not None:
            raise HTTPException(422, "Fixed catalogue estimate cannot be overridden")
        try:
            amounts = calculate(
                unit,
                payload.quantity,
                payload.travel_minor,
                payload.fee_minor,
                payload.discount_minor,
                payload.deposit_bps,
            )
        except ValueError as exc:
            raise HTTPException(422, str(exc)) from exc
        if latest and latest["status"] in {"draft", "sent"}:
            db.execute(
                update(quotes)
                .where(own_scope(quotes, scope), quotes.c.id == latest["id"])
                .values(status="superseded")
            )
        row = (
            db.execute(
                insert(quotes)
                .values(
                    id=uuid4(),
                    tenant_id=tenant,
                    branch_id=branch,
                    request_id=request_id,
                    version=version + 1,
                    operation_key=payload.operation_key,
                    payload_hash=digest,
                    status="draft",
                    offer_revision_id=source.offer_revision_id,
                    service_name=source.name,
                    currency="INR",
                    tax_treatment=source.tax_treatment,
                    unit_minor=unit,
                    quantity=payload.quantity,
                    travel_minor=payload.travel_minor,
                    fee_minor=payload.fee_minor,
                    discount_minor=payload.discount_minor,
                    subtotal_minor=amounts.subtotal_minor,
                    total_minor=amounts.total_minor,
                    deposit_bps=payload.deposit_bps,
                    deposit_minor=amounts.deposit_minor,
                    cancellation_terms=payload.cancellation_terms,
                    expires_at=payload.expires_at,
                    created_by=scope.membership_id,
                )
                .returning(quotes)
            )
            .mappings()
            .one()
        )
        return present(row)


@router.patch("/{quote_id}", response_model=QuoteView)
def transition(
    tenant: UUID, branch: UUID, quote_id: UUID, payload: Transition, request: Request, db: Db
):
    with db.begin():
        scope = manager_scope(db, request, tenant, branch, write=True)
        source = db.execute(
            select(quotes.c.request_id).where(own_scope(quotes, scope), quotes.c.id == quote_id)
        ).scalar_one_or_none()
        if source is None:
            raise HTTPException(404, "Quote not found")
        lock_series(db, scope, source)
        row = (
            db.execute(select(quotes).where(own_scope(quotes, scope), quotes.c.id == quote_id))
            .mappings()
            .one()
        )
        if (payload.status == "accepted") != (payload.acceptance_ref is not None):
            raise HTTPException(422, "Acceptance reference required only for acceptance")
        if row["status"] == payload.status:
            if row["acceptance_ref"] != payload.acceptance_ref:
                raise HTTPException(409, "Acceptance already recorded with another reference")
            return present(row)
        now = datetime.now(UTC)
        allowed = {"draft": {"sent", "expired"}, "sent": {"accepted", "declined", "expired"}}
        if payload.status not in allowed.get(row["status"], set()):
            raise HTTPException(409, "Invalid quote transition")
        if (now >= row["expires_at"]) != (payload.status == "expired"):
            raise HTTPException(409, "Quote expiry conflicts with requested transition")
        values = {"status": payload.status}
        if payload.status == "sent":
            values.update(approved_by=scope.membership_id, approved_at=now)
        if payload.status == "accepted":
            values.update(
                accepted_by=scope.membership_id,
                accepted_at=now,
                acceptance_ref=payload.acceptance_ref,
            )
        result = (
            db.execute(
                update(quotes)
                .where(own_scope(quotes, scope), quotes.c.id == quote_id)
                .values(**values)
                .returning(quotes)
            )
            .mappings()
            .one()
        )
        return present(result)
