"""Local commercial previews; no external transfers, ad dispatch or purchasing."""

from datetime import UTC, timedelta
from uuid import uuid4

from fastapi import HTTPException
from sqlalchemy import func, insert, select, text

from app.modules.crm.routes import own_scope
from app.modules.operations.commercial_models import points


def lock(db, scope, domain):
    db.execute(
        text("SELECT pg_advisory_xact_lock(hashtextextended(:key, 0))"),
        {"key": f"{scope.branch_id}:{domain}"},
    )


def values(scope):
    return {"id": uuid4(), "tenant_id": scope.tenant_id, "branch_id": scope.branch_id}


def canonical_customer(db, scope, request_id):
    customer = db.execute(
        text("""
        SELECT r2.id FROM customer_request r JOIN customer_request r2 ON r2.email=r.email
        WHERE r.id=:request AND r.tenant_id=:tenant AND r.branch_id=:branch
        AND r2.tenant_id=:tenant AND r2.branch_id=:branch
        ORDER BY r2.created_at,r2.id LIMIT 1
    """),
        {"request": request_id, "tenant": scope.tenant_id, "branch": scope.branch_id},
    ).scalar_one_or_none()
    if customer is None:
        raise HTTPException(404, "Customer not found")
    return customer


def existing(db, scope, table, key):
    return (
        db.execute(select(table).where(own_scope(table, scope), table.c.operation_key == key))
        .mappings()
        .one_or_none()
    )


def same_or_conflict(row, expected):
    if any(row[k] != v for k, v in expected.items()):
        raise HTTPException(409, "Operation key reused with different input")
    return row["id"]


def balance(db, scope, customer):
    return db.execute(
        select(func.coalesce(func.sum(points.c.delta), 0)).where(
            own_scope(points, scope), points.c.customer_id == customer
        )
    ).scalar_one()


def reconcile_rewards(db, scope):
    # Any settled refund revokes the entire associated award: conservative pilot policy.
    rows = (
        db.execute(
            text("""
        SELECT p.id,p.customer_id,p.delta FROM loyalty_entry p
        JOIN payment_receipt r ON r.id=p.receipt_id
        WHERE p.tenant_id=:tenant AND p.branch_id=:branch AND p.kind IN ('earned','referral')
        AND EXISTS (SELECT 1 FROM refund f WHERE f.payment_id=r.payment_id AND f.status='settled')
        AND NOT EXISTS (SELECT 1 FROM loyalty_entry x WHERE x.reverses_id=p.id)
    """),
            {"tenant": scope.tenant_id, "branch": scope.branch_id},
        )
        .mappings()
        .all()
    )
    for row in rows:
        db.execute(
            insert(points).values(
                **values(scope),
                customer_id=row["customer_id"],
                operation_key=uuid4(),
                kind="reversed",
                delta=-row["delta"],
                reverses_id=row["id"],
                actor_id=scope.membership_id,
            )
        )
    return len(rows)


def eligible_receipt(db, scope, receipt_id):
    row = (
        db.execute(
            text("""
        SELECT r.amount_minor,q.request_id, EXISTS
        (SELECT 1 FROM refund f WHERE f.payment_id=p.id AND f.status='settled') AS refunded
        FROM payment_receipt r JOIN payment_attempt p ON p.id=r.payment_id
        JOIN reservation b ON b.id=p.reservation_id JOIN quote_version q ON q.id=b.quote_id
        WHERE r.id=CAST(:id AS uuid) AND r.tenant_id=:tenant AND r.branch_id=:branch
    """),
            {"id": receipt_id, "tenant": scope.tenant_id, "branch": scope.branch_id},
        )
        .mappings()
        .one_or_none()
    )
    if row is None:
        raise HTTPException(404, "Verified receipt not found")
    return row


def reward_points(amount_minor):
    return amount_minor // 10000


def suppression(db, scope, customers):
    # Most recent explicit CRM consent and any staff-attested refusal; no provider mapping.
    result = []
    for customer in customers:
        allowed = db.execute(
            text("""
            SELECT COALESCE((SELECT m.opt_in FROM marketing_consent m
              JOIN customer_request rr ON rr.id=m.request_id
              WHERE rr.email=r.email ORDER BY m.created_at DESC,m.id DESC LIMIT 1),false)
              AND NOT EXISTS (SELECT 1 FROM outcome_event e JOIN lead l ON l.id=e.lead_id
                JOIN customer_request rr ON rr.id=l.request_id WHERE rr.email=r.email
                AND e.event_type='contact.refused'
                AND NOT EXISTS (SELECT 1 FROM outcome_event rev WHERE rev.reverses_id=e.id))
            FROM customer_request r WHERE r.id=CAST(:id AS uuid)
            AND r.tenant_id=:tenant AND r.branch_id=:branch
        """),
            {"id": customer, "tenant": scope.tenant_id, "branch": scope.branch_id},
        ).scalar_one_or_none()
        result.append({"customer_id": customer, "eligible": allowed is True})
    return result


def stock_delta(kind, quantity):
    return -quantity if kind in ("usage", "waste") else quantity if kind != "count" else 0


def forecast(series):
    """Hold out last seven complete days. Compare prior-week and 4-week weekday mean."""
    if len(series) < 42 or sum(series[:-7]) < 14:
        return {"status": "insufficient data", "recommended": "manual_rules"}
    recent, seasonal = [], []
    for i in range(len(series) - 7, len(series)):
        recent.append(abs(series[i] - series[i - 7]))
        seasonal.append(abs(series[i] - sum(series[i - j * 7] for j in range(1, 5)) / 4))
    baseline_error = sum(recent) / 7
    model_error = sum(seasonal) / 7
    use_model = model_error < baseline_error
    prediction = [
        sum(series[-j * 7 + i] for j in range(1, 5)) / 4 if use_model else series[-7 + i]
        for i in range(7)
    ]
    error = max(seasonal if use_model else recent)
    return {
        "status": "evaluated",
        "recommended": "weekday_mean" if use_model else "prior_week",
        "baseline_mae": baseline_error,
        "candidate_mae": model_error,
        "next_7_days": prediction,
        "observed_max_error": error,
        "uncertainty": "held-out maximum absolute error, not a confidence interval",
    }


def complete_days(now, days=56):
    end = now.astimezone(UTC).replace(hour=0, minute=0, second=0, microsecond=0)
    return end - timedelta(days=days), end
