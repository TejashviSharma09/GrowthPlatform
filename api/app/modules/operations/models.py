"""Append-only, scoped outcome ledger. Source IDs reference controlled records, not PII."""

from sqlalchemy import (
    BigInteger,
    CheckConstraint,
    Column,
    DateTime,
    ForeignKeyConstraint,
    Index,
    Integer,
    String,
    UniqueConstraint,
    Uuid,
)

from app.modules.bookings.models import scoped_fk
from app.modules.crm.models import branch_record

outcome = branch_record(
    "outcome_event",
    Column("entity_id", Uuid, nullable=False),
    Column("lead_id", Uuid),
    Column("event_type", String(40), nullable=False),
    Column("source", String(30), nullable=False),
    Column("source_ref", Uuid, nullable=False),
    Column("occurred_at", DateTime(timezone=True), nullable=False),
    Column("actor_id", Uuid),
    Column("workflow_version", Integer, nullable=False),
    Column("currency", String(3)),
    Column("amount_minor", BigInteger),
    Column("reverses_id", Uuid),
    scoped_fk("reverses_id", "outcome_event", "fk_outcome_reversal"),
    ForeignKeyConstraint(
        ["tenant_id", "actor_id"],
        ["memberships.tenant_id", "memberships.id"],
        name="fk_outcome_actor",
    ),
    UniqueConstraint(
        "tenant_id",
        "branch_id",
        "source",
        "source_ref",
        "event_type",
        name="uq_outcome_source",
    ),
    UniqueConstraint("reverses_id", name="uq_outcome_reversal"),
    CheckConstraint("workflow_version > 0", name="ck_outcome_version"),
    CheckConstraint(
        "(event_type IN ('payment.captured','payment.refunded') AND "
        "currency IS NOT NULL AND amount_minor IS NOT NULL AND "
        "currency = 'INR' AND amount_minor > 0) OR "
        "(event_type NOT IN ('payment.captured','payment.refunded') "
        "AND currency IS NULL AND amount_minor IS NULL)",
        name="ck_outcome_money",
    ),
    CheckConstraint(
        "(event_type = 'event.reversed') = (reverses_id IS NOT NULL)",
        name="ck_outcome_reversal",
    ),
    Index("ix_outcome_period", "tenant_id", "branch_id", "event_type", "occurred_at"),
    Index("ix_outcome_lead", "tenant_id", "branch_id", "lead_id", "occurred_at"),
)
