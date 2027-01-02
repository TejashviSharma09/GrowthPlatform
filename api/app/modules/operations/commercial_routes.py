from datetime import UTC, datetime, timedelta
from typing import Literal
from uuid import UUID

from fastapi import APIRouter, HTTPException, Request
from pydantic import AwareDatetime, Field
from sqlalchemy import insert, select, text, update

from app.core.settings import get_settings
from app.modules.crm.routes import own_scope
from app.modules.crm.service import StrictModel
from app.modules.identity.auth import Db
from app.modules.operations.commercial import (
    balance,
    canonical_customer,
    complete_days,
    eligible_receipt,
    existing,
    forecast,
    lock,
    reconcile_rewards,
    reward_points,
    same_or_conflict,
    suppression,
    values,
)
from app.modules.operations.commercial_models import movement, points, promotion, purchase, stock
from app.modules.operations.routes import manager_scope

router = APIRouter(prefix="/v1/operations/commercial", tags=["commercial previews"])


class Earn(StrictModel):
    operation_key: UUID
    receipt_id: UUID
    referrer_request: UUID | None = None


@router.post("/loyalty/earn")
def earn(tenant: UUID, branch: UUID, payload: Earn, request: Request, db: Db):
    with db.begin():
        scope = manager_scope(db, request, tenant, branch, write=True)
        lock(db, scope, "loyalty")
        receipt = eligible_receipt(db, scope, payload.receipt_id)
        customer = canonical_customer(db, scope, receipt["request_id"])
        kind = "earned"
        if payload.referrer_request:
            referrer = canonical_customer(db, scope, payload.referrer_request)
            if referrer == customer:
                raise HTTPException(422, "Self referral prohibited")
            customer, kind = referrer, "referral"
        delta = reward_points(receipt["amount_minor"])
        expected = dict(customer_id=customer, kind=kind, delta=delta, receipt_id=payload.receipt_id)
        old = existing(db, scope, points, payload.operation_key)
        if old:
            return {"id": same_or_conflict(old, expected)}
        if receipt["refunded"] or delta <= 0:
            raise HTTPException(409, "Receipt ineligible")
        if db.execute(
            select(points.c.id).where(
                own_scope(points, scope),
                points.c.receipt_id == payload.receipt_id,
                points.c.kind == kind,
            )
        ).scalar_one_or_none():
            raise HTTPException(409, "Receipt already rewarded")
        row = values(scope)
        db.execute(
            insert(points).values(
                **row, **expected, operation_key=payload.operation_key, actor_id=scope.membership_id
            )
        )
        return {"id": row["id"], "points": delta}


class Spend(StrictModel):
    operation_key: UUID
    customer_request: UUID
    points: int = Field(gt=0, le=1000000)
    kind: Literal["redeemed", "expired"]


@router.post("/loyalty/debit")
def debit(tenant: UUID, branch: UUID, payload: Spend, request: Request, db: Db):
    with db.begin():
        scope = manager_scope(db, request, tenant, branch, write=True)
        if payload.kind == "expired" and scope.role != "owner":
            raise HTTPException(403, "Owner required for expiry")
        lock(db, scope, "loyalty")
        reconcile_rewards(db, scope)
        customer = canonical_customer(db, scope, payload.customer_request)
        expected = dict(
            customer_id=customer, kind=payload.kind, delta=-payload.points, receipt_id=None
        )
        old = existing(db, scope, points, payload.operation_key)
        if old:
            return {"id": same_or_conflict(old, expected)}
        if balance(db, scope, customer) < payload.points:
            raise HTTPException(409, "Insufficient points")
        row = values(scope)
        db.execute(
            insert(points).values(
                **row, **expected, operation_key=payload.operation_key, actor_id=scope.membership_id
            )
        )
        return {"id": row["id"], "remaining": balance(db, scope, customer)}


@router.post("/loyalty/reconcile")
def loyalty_reconcile(tenant: UUID, branch: UUID, request: Request, db: Db):
    with db.begin():
        scope = manager_scope(db, request, tenant, branch, write=True)
        lock(db, scope, "loyalty")
        return {"reversed": reconcile_rewards(db, scope)}


@router.get("/loyalty/{customer_request}")
def loyalty_balance(customer_request: UUID, tenant: UUID, branch: UUID, request: Request, db: Db):
    with db.begin():
        scope = manager_scope(db, request, tenant, branch)
        customer = canonical_customer(db, scope, customer_request)
        return {
            "customer_id": customer,
            "points": balance(db, scope, customer),
            "basis": "recorded ledger; reconcile refunds before redemption",
        }


class Campaign(StrictModel):
    operation_key: UUID
    customers: list[UUID] = Field(min_length=1, max_length=100)
    test_customer: UUID
    rights_ref: str = Field(pattern=r"^[A-Za-z0-9_-]{1,85}$")
    template_code: Literal["loyalty", "rebook"]
    unit_cost_minor: int = Field(ge=0, le=100000)
    stop_at: AwareDatetime


@router.post("/campaigns")
def campaign(tenant: UUID, branch: UUID, payload: Campaign, request: Request, db: Db):
    with db.begin():
        scope = manager_scope(db, request, tenant, branch, write=True)
        lock(db, scope, "campaign")
        customers = sorted({str(canonical_customer(db, scope, c)) for c in payload.customers})
        test = canonical_customer(db, scope, payload.test_customer)
        if str(test) not in customers:
            raise HTTPException(422, "Test customer must be in audience")
        expected = dict(
            audience=customers,
            test_customer=test,
            rights_ref=payload.rights_ref,
            template_code=payload.template_code,
            unit_cost_minor=payload.unit_cost_minor,
            stop_at=payload.stop_at,
        )
        old = existing(db, scope, promotion, payload.operation_key)
        if old:
            return {"id": same_or_conflict(old, expected)}
        if not datetime.now(UTC) < payload.stop_at <= datetime.now(UTC) + timedelta(days=30):
            raise HTTPException(422, "Invalid stop date")
        row = values(scope)
        db.execute(
            insert(promotion).values(
                **row, **expected, operation_key=payload.operation_key, state="draft"
            )
        )
        return {
            "id": row["id"],
            "audience_count": len(customers),
            "estimated_cost_minor": len(customers) * payload.unit_cost_minor,
            "suppression": suppression(db, scope, customers),
        }


@router.post("/campaigns/{ident}/{action}")
def campaign_action(
    ident: UUID,
    action: Literal["approve", "preview"],
    tenant: UUID,
    branch: UUID,
    request: Request,
    db: Db,
):
    with db.begin():
        scope = manager_scope(db, request, tenant, branch, write=True)
        if scope.role != "owner":
            raise HTTPException(403, "Owner required")
        row = (
            db.execute(
                select(promotion)
                .where(own_scope(promotion, scope), promotion.c.id == ident)
                .with_for_update()
            )
            .mappings()
            .one_or_none()
        )
        if not row:
            raise HTTPException(404, "Campaign not found")
        if row["stop_at"] <= datetime.now(UTC):
            raise HTTPException(409, "Campaign expired")
        audience = suppression(db, scope, row["audience"])
        if action == "approve":
            if not any(
                str(r["customer_id"]) == str(row["test_customer"]) and r["eligible"]
                for r in audience
            ):
                raise HTTPException(409, "Test customer suppressed")
            if row["state"] == "draft":
                db.execute(
                    update(promotion)
                    .where(own_scope(promotion, scope), promotion.c.id == ident)
                    .values(state="approved", approved_by=scope.membership_id)
                )
        elif row["state"] != "approved":
            raise HTTPException(409, "Approval required")
        paused = (
            db.execute(
                text("SELECT paused FROM channel_tenant_control WHERE tenant_id=:t"), {"t": tenant}
            ).scalar_one_or_none()
            is not False
        )
        paused = paused or not get_settings().preview_dispatch_enabled
        return {
            "state": "approved",
            "paused": paused,
            "audience": audience,
            "estimated_cost_minor": len(audience) * row["unit_cost_minor"],
            "sent": False,
        }


class Product(StrictModel):
    sku: str = Field(pattern=r"^[A-Za-z0-9_-]{1,60}$")
    unit: Literal["each", "g", "ml"]
    reorder_at: int = Field(ge=0, le=1000000000)


@router.post("/inventory/products")
def product(tenant: UUID, branch: UUID, payload: Product, request: Request, db: Db):
    with db.begin():
        scope = manager_scope(db, request, tenant, branch, write=True)
        lock(db, scope, "inventory")
        row = (
            db.execute(select(stock).where(own_scope(stock, scope), stock.c.sku == payload.sku))
            .mappings()
            .one_or_none()
        )
        if row:
            return {"id": same_or_conflict(row, payload.model_dump())}
        row = values(scope)
        db.execute(insert(stock).values(**row, **payload.model_dump()))
        return {"id": row["id"]}


class Movement(StrictModel):
    operation_key: UUID
    product_id: UUID
    batch: str = Field(pattern=r"^[A-Za-z0-9_-]{1,60}$")
    kind: Literal["opening", "receipt", "usage", "waste", "count"]
    quantity: int = Field(ge=0, le=1000000000)
    unit: Literal["each", "g", "ml", "kg", "l"]
    servings: int = Field(default=1, ge=1, le=1000)


def get_product(db, scope, ident):
    row = (
        db.execute(select(stock).where(own_scope(stock, scope), stock.c.id == ident))
        .mappings()
        .one_or_none()
    )
    if row is None:
        raise HTTPException(404, "Product not found")
    return row


@router.post("/inventory/movements")
def move(tenant: UUID, branch: UUID, payload: Movement, request: Request, db: Db):
    with db.begin():
        scope = manager_scope(db, request, tenant, branch, write=True)
        lock(db, scope, "inventory")
        product = get_product(db, scope, payload.product_id)
        unit, factor = {"kg": ("g", 1000), "l": ("ml", 1000)}.get(payload.unit, (payload.unit, 1))
        if unit != product["unit"] or (payload.servings != 1 and payload.kind != "usage"):
            raise HTTPException(422, "Unit or recipe multiplier mismatch")
        expected = dict(
            product_id=payload.product_id,
            batch=payload.batch,
            kind=payload.kind,
            quantity=payload.quantity * factor * payload.servings,
        )
        old = existing(db, scope, movement, payload.operation_key)
        if old:
            return {"id": same_or_conflict(old, expected)}
        if (
            payload.kind == "opening"
            and db.execute(
                select(movement.c.id)
                .where(
                    own_scope(movement, scope),
                    movement.c.product_id == payload.product_id,
                    movement.c.batch == payload.batch,
                    movement.c.kind == "opening",
                )
                .limit(1)
            ).scalar_one_or_none()
        ):
            raise HTTPException(409, "Opening already recorded")
        row = values(scope)
        db.execute(insert(movement).values(**row, **expected, operation_key=payload.operation_key))
        return {"id": row["id"], "base_quantity": expected["quantity"]}


@router.get("/inventory/{ident}")
def inventory(ident: UUID, tenant: UUID, branch: UUID, request: Request, db: Db):
    with db.begin():
        scope = manager_scope(db, request, tenant, branch)
        product = get_product(db, scope, ident)
        rows = (
            db.execute(
                text("""
            SELECT batch,sum(CASE WHEN kind IN ('usage','waste') THEN -quantity
                   WHEN kind IN ('opening','receipt') THEN quantity ELSE 0 END) AS expected,
                   (array_agg(quantity ORDER BY created_at DESC,id DESC)
                    FILTER (WHERE kind='count'))[1] AS counted,
                   max(created_at) FILTER (WHERE kind='count') AS counted_at,
                   max(created_at) FILTER (WHERE kind<>'count') AS last_movement
            FROM inventory_movement WHERE product_id=:id GROUP BY batch ORDER BY batch LIMIT 100
        """),
                {"id": ident},
            )
            .mappings()
            .all()
        )
        batches = []
        for row in rows:
            current = row["counted_at"] and (
                not row["last_movement"] or row["counted_at"] >= row["last_movement"]
            )
            batches.append(
                dict(row) | {"discrepancy": row["counted"] - row["expected"] if current else None}
            )
        total = sum(r["expected"] for r in rows)
        return {
            "unit": product["unit"],
            "batches": batches,
            "truncated": len(rows) == 100,
            "reorder_review": len(rows) < 100 and total <= product["reorder_at"],
            "expected_total": total,
        }


class Purchase(StrictModel):
    operation_key: UUID
    product_id: UUID
    quantity: int = Field(gt=0, le=1000000000)


@router.post("/inventory/purchases")
def draft_purchase(tenant: UUID, branch: UUID, payload: Purchase, request: Request, db: Db):
    with db.begin():
        scope = manager_scope(db, request, tenant, branch, write=True)
        lock(db, scope, "inventory")
        get_product(db, scope, payload.product_id)
        expected = payload.model_dump()
        old = existing(db, scope, purchase, payload.operation_key)
        if old:
            return {"id": same_or_conflict(old, expected)}
        row = values(scope)
        db.execute(insert(purchase).values(**row, **expected, state="draft"))
        return {"id": row["id"]}


@router.post("/inventory/purchases/{ident}/approve")
def approve_purchase(ident: UUID, tenant: UUID, branch: UUID, request: Request, db: Db):
    with db.begin():
        scope = manager_scope(db, request, tenant, branch, write=True)
        if scope.role != "owner":
            raise HTTPException(403, "Owner required")
        row = (
            db.execute(
                select(purchase)
                .where(own_scope(purchase, scope), purchase.c.id == ident)
                .with_for_update()
            )
            .mappings()
            .one_or_none()
        )
        if not row:
            raise HTTPException(404, "Purchase not found")
        if row["state"] == "draft":
            db.execute(
                update(purchase)
                .where(own_scope(purchase, scope), purchase.c.id == ident)
                .values(state="approved", approved_by=scope.membership_id)
            )
        return {"state": "approved", "ordered": False}


@router.get("/forecast")
def demand_forecast(tenant: UUID, branch: UUID, request: Request, db: Db):
    with db.begin():
        manager_scope(db, request, tenant, branch)
        start, end = complete_days(datetime.now(UTC))
        rows = (
            db.execute(
                text("""
            SELECT d.day, count(DISTINCT e.entity_id) AS n FROM
            generate_series(CAST(:start AS timestamptz),CAST(:end AS timestamptz)-interval '1 day',
                            interval '1 day') d(day)
            LEFT JOIN outcome_event e ON e.event_type='visit.completed'
                AND e.occurred_at>=d.day AND e.occurred_at<d.day+interval '1 day'
            GROUP BY d.day ORDER BY d.day
        """),
                {"start": start, "end": end},
            )
            .mappings()
            .all()
        )
        result = forecast([row["n"] for row in rows])
        return result | {
            "timezone": "UTC",
            "coverage": "local reconciled visits; missing days treated as zero",
            "start": start,
            "end": end,
        }


class WorkTime(StrictModel):
    operation_key: UUID
    lead_id: UUID
    minutes: int = Field(ge=1, le=480)
    occurred_at: AwareDatetime


@router.post("/staff-time")
def staff_time(tenant: UUID, branch: UUID, payload: WorkTime, request: Request, db: Db):
    from app.modules.crm.models import lead
    from app.modules.crm.routes import staff_scope
    from app.modules.operations.commercial_models import work_time

    with db.begin():
        scope = staff_scope(db, request, tenant, branch, write=True)
        lock(db, scope, "work-time")
        row = (
            db.execute(select(lead).where(own_scope(lead, scope), lead.c.id == payload.lead_id))
            .mappings()
            .one_or_none()
        )
        if not row:
            raise HTTPException(404, "Lead not found")
        if scope.role == "staff" and row["assigned_membership_id"] != scope.membership_id:
            raise HTTPException(403, "Assigned work only")
        expected = payload.model_dump() | {"membership_id": scope.membership_id}
        old = existing(db, scope, work_time, payload.operation_key)
        if old:
            return {"id": same_or_conflict(old, expected)}
        now = datetime.now(UTC)
        if not now - timedelta(days=30) <= payload.occurred_at <= now:
            raise HTTPException(422, "Record recent completed work")
        row = values(scope)
        db.execute(insert(work_time).values(**row, **expected))
        return {"id": row["id"]}
