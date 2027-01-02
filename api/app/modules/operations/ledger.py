"""Reconcile authoritative local records; never infer cash from reservations."""

from datetime import UTC, datetime
from uuid import UUID, uuid4

from fastapi import HTTPException
from sqlalchemy import select, text
from sqlalchemy.dialects.postgresql import insert

from app.modules.crm.models import lead
from app.modules.crm.routes import own_scope
from app.modules.operations.models import outcome

# Existing RLS is enforced on every source; joins also match branch/tenant or globally unique IDs.
# A refund's settlement timestamp is currently unavailable: use first observation, not request time.
SYNC_SQL = """
WITH candidates(entity_id, lead_id, event_type, source, source_ref, occurred_at,
                actor_id, currency, amount_minor) AS (
    SELECT l.id, l.id, 'lead.created', 'crm', l.id, l.created_at,
           NULL::uuid, NULL::varchar, NULL::bigint FROM lead l
    UNION ALL
    SELECT a.lead_id, a.lead_id, 'lead.' || a.detail, 'crm_activity', a.id,
           a.created_at, a.actor_membership_id, NULL, NULL
    FROM lead_activity a WHERE a.kind='state' AND a.detail IN ('contacted','qualified','lost','won')
    UNION ALL
    SELECT a.lead_id, a.lead_id, 'lead.contacted', 'crm_activity', a.id,
           a.created_at, a.actor_membership_id, NULL, NULL
    FROM lead_activity a WHERE a.kind IN ('call','email','visit') AND a.detail='contacted'
    UNION ALL
    SELECT q.id, l.id, 'quote.sent', 'quote', q.id, q.approved_at,
           q.approved_by, NULL, NULL
    FROM quote_version q JOIN lead l ON l.request_id=q.request_id WHERE q.approved_at IS NOT NULL
    UNION ALL
    SELECT b.reservation_id, l.id,
           CASE b.status WHEN 'confirmed' THEN 'booking.confirmed'
                         WHEN 'completed' THEN 'visit.completed'
                         WHEN 'no_show' THEN 'visit.no_show' ELSE 'booking.cancelled' END,
           'booking_event', b.id, b.created_at, b.actor_id, NULL, NULL
    FROM booking_event b JOIN reservation r ON r.id=b.reservation_id
    JOIN quote_version q ON q.id=r.quote_id JOIN lead l ON l.request_id=q.request_id
    WHERE b.status IN ('confirmed','completed','no_show','cancelled')
    UNION ALL
    SELECT p.id, l.id, 'payment.captured', 'receipt', p.id, p.created_at,
           NULL, p.currency, p.amount_minor
    FROM payment_receipt p JOIN payment_attempt a ON a.id=p.payment_id
    JOIN reservation r ON r.id=a.reservation_id JOIN quote_version q ON q.id=r.quote_id
    JOIN lead l ON l.request_id=q.request_id
    UNION ALL
    SELECT f.id, l.id, 'payment.refunded', 'settled_refund', f.id, now(),
           f.approved_by, a.currency, f.amount_minor
    FROM refund f JOIN payment_attempt a ON a.id=f.payment_id
    JOIN reservation r ON r.id=a.reservation_id JOIN quote_version q ON q.id=r.quote_id
    JOIN lead l ON l.request_id=q.request_id WHERE f.status='settled'
    UNION ALL
    SELECT conversation_id, NULL, 'contact.opted_out', 'channel_inbox', id, event_at,
           NULL, NULL, NULL FROM channel_inbox WHERE kind='opt_out'
)
INSERT INTO outcome_event (id, tenant_id, branch_id, entity_id, lead_id, event_type,
    source, source_ref, occurred_at, actor_id, workflow_version, currency, amount_minor)
SELECT gen_random_uuid(), :tenant, :branch, c.entity_id, c.lead_id, c.event_type,
    c.source, c.source_ref, c.occurred_at, c.actor_id, 1, c.currency, c.amount_minor
FROM candidates c WHERE NOT EXISTS (
    SELECT 1 FROM outcome_event e WHERE e.tenant_id=:tenant AND e.branch_id=:branch
    AND e.source=c.source AND e.source_ref=c.source_ref AND e.event_type=c.event_type
)
ORDER BY c.occurred_at, c.source_ref, c.event_type LIMIT :limit
ON CONFLICT ON CONSTRAINT uq_outcome_source DO NOTHING
RETURNING id
"""


def reconcile(db, scope, limit=500):
    return len(
        db.execute(
            text(SYNC_SQL),
            {
                "tenant": scope.tenant_id,
                "branch": scope.branch_id,
                "limit": limit,
            },
        ).all()
    )


def append_manual(db, scope, lead_id, event_type, source_ref, occurred_at):
    if not db.execute(
        select(lead.c.id).where(own_scope(lead, scope), lead.c.id == lead_id)
    ).scalar_one_or_none():
        raise HTTPException(404, "Lead not found")
    values = dict(
        id=uuid4(),
        tenant_id=scope.tenant_id,
        branch_id=scope.branch_id,
        entity_id=lead_id,
        lead_id=lead_id,
        event_type=event_type,
        source="staff_attested",
        source_ref=source_ref,
        occurred_at=occurred_at,
        actor_id=scope.membership_id,
        workflow_version=1,
    )
    result = db.execute(
        insert(outcome)
        .values(**values)
        .on_conflict_do_nothing(constraint="uq_outcome_source")
        .returning(outcome.c.id)
    ).scalar_one_or_none()
    if result is not None:
        return result
    existing = (
        db.execute(
            select(outcome).where(
                own_scope(outcome, scope),
                outcome.c.source == "staff_attested",
                outcome.c.source_ref == source_ref,
                outcome.c.event_type == event_type,
            )
        )
        .mappings()
        .one()
    )
    if existing["lead_id"] != lead_id or existing["occurred_at"] != occurred_at:
        raise HTTPException(409, "Source reference already used")
    return existing["id"]


def reverse_manual(db, scope, event_id: UUID):
    row = (
        db.execute(
            select(outcome).where(
                own_scope(outcome, scope),
                outcome.c.id == event_id,
                outcome.c.source == "staff_attested",
            )
        )
        .mappings()
        .one_or_none()
    )
    if not row:
        raise HTTPException(404, "Correctable event not found")
    db.execute(
        insert(outcome)
        .values(
            id=uuid4(),
            tenant_id=scope.tenant_id,
            branch_id=scope.branch_id,
            entity_id=row["entity_id"],
            lead_id=row["lead_id"],
            event_type="event.reversed",
            source="correction",
            source_ref=event_id,
            occurred_at=datetime.now(UTC),
            actor_id=scope.membership_id,
            workflow_version=1,
            reverses_id=event_id,
        )
        .on_conflict_do_nothing(constraint="uq_outcome_reversal")
    )
    return {"reversed": event_id}
