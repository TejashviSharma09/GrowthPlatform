"""Durable CRM records, scoped to a branch and exact catalogue snapshots."""

from sqlalchemy import (
    BigInteger,
    Boolean,
    CheckConstraint,
    Column,
    DateTime,
    ForeignKeyConstraint,
    Index,
    Integer,
    String,
    Table,
    UniqueConstraint,
    Uuid,
)
from sqlalchemy.dialects.postgresql import JSONB

from app.modules.identity.models import created_at, metadata, uuid_id


def branch_record(name, *columns):
    return Table(
        name,
        metadata,
        uuid_id(),
        Column("tenant_id", Uuid, nullable=False),
        Column("branch_id", Uuid, nullable=False),
        created_at(),
        *columns,
        ForeignKeyConstraint(
            ["tenant_id", "branch_id"],
            ["branches.tenant_id", "branches.id"],
            name=f"fk_{name}_branch",
        ),
        UniqueConstraint("tenant_id", "branch_id", "id", name=f"uq_{name}_scope_id"),
    )


customer_request = branch_record(
    "customer_request",
    Column("offer_id", Uuid, nullable=False),
    Column("offer_revision_id", Uuid, nullable=False),
    Column("form_revision_id", Uuid, nullable=False),
    Column("reference", Uuid, nullable=False, unique=True),
    Column("idempotency_hash", String(64), nullable=False),
    Column("payload_hash", String(64), nullable=False),
    Column("email", String(254), nullable=False),
    Column("answers", JSONB, nullable=False),
    Column("selection", JSONB, nullable=False),
    Column("price_minor", BigInteger),
    Column("duration_minutes", Integer, nullable=False),
    Column("source", String(20), nullable=False),
    Column("due_at", DateTime(timezone=True), nullable=False),
    ForeignKeyConstraint(
        ["tenant_id", "offer_id", "offer_revision_id"],
        ["offer_revision.tenant_id", "offer_revision.offer_id", "offer_revision.id"],
        name="fk_request_offer_revision",
    ),
    ForeignKeyConstraint(
        ["tenant_id", "offer_id", "offer_revision_id", "form_revision_id"],
        [
            "form_revision.tenant_id",
            "form_revision.offer_id",
            "form_revision.revision_id",
            "form_revision.id",
        ],
        name="fk_request_form_revision",
    ),
    UniqueConstraint("tenant_id", "branch_id", "idempotency_hash", name="uq_request_retry"),
    UniqueConstraint(
        "tenant_id", "branch_id", "id", "offer_revision_id", name="uq_request_quote_revision"
    ),
    CheckConstraint("source IN ('web', 'csv')", name="ck_request_source"),
    CheckConstraint(
        "duration_minutes > 0 AND (price_minor IS NULL OR price_minor >= 0)",
        name="ck_request_amount",
    ),
)


def request_fk(name):
    return ForeignKeyConstraint(
        ["tenant_id", "branch_id", "request_id"],
        ["customer_request.tenant_id", "customer_request.branch_id", "customer_request.id"],
        name=name,
    )


marketing_consent = branch_record(
    "marketing_consent",
    Column("request_id", Uuid, nullable=False, unique=True),
    Column("opt_in", Boolean, nullable=False),
    request_fk("fk_consent_request"),
)

lead = branch_record(
    "lead",
    Column("request_id", Uuid, nullable=False, unique=True),
    Column("assigned_membership_id", Uuid),
    Column("status", String(20), nullable=False),
    Column("version", Integer, nullable=False),
    Column("due_at", DateTime(timezone=True), nullable=False),
    Column("reason", String(30)),
    Column("outcome_ref", String(100)),
    request_fk("fk_lead_request"),
    ForeignKeyConstraint(
        ["tenant_id", "assigned_membership_id"],
        ["memberships.tenant_id", "memberships.id"],
        name="fk_lead_assignee",
    ),
    CheckConstraint(
        "status IN ('new','assigned','contacted','qualified','won','lost')",
        name="ck_lead_status",
    ),
    CheckConstraint("version >= 1", name="ck_lead_version"),
    Index("ix_lead_queue", "tenant_id", "branch_id", "status", "due_at"),
)


def lead_fk(name):
    return ForeignKeyConstraint(
        ["tenant_id", "branch_id", "lead_id"],
        ["lead.tenant_id", "lead.branch_id", "lead.id"],
        name=name,
    )


lead_activity = branch_record(
    "lead_activity",
    Column("lead_id", Uuid, nullable=False),
    Column("actor_membership_id", Uuid),
    Column("kind", String(30), nullable=False),
    Column("detail", String(200), nullable=False),
    lead_fk("fk_activity_lead"),
    ForeignKeyConstraint(
        ["tenant_id", "actor_membership_id"],
        ["memberships.tenant_id", "memberships.id"],
        name="fk_activity_actor",
    ),
    Index("ix_activity_lead", "tenant_id", "branch_id", "lead_id", "created_at"),
)

crm_outbox = branch_record(
    "crm_outbox",
    Column("lead_id", Uuid, nullable=False),
    Column("event_type", String(40), nullable=False),
    Column("processed_at", DateTime(timezone=True)),
    lead_fk("fk_outbox_lead"),
    UniqueConstraint("lead_id", "event_type", name="uq_outbox_event"),
)

crm_import_batch = branch_record(
    "crm_import_batch",
    Column("batch_key", Uuid, nullable=False),
    Column("payload_hash", String(64), nullable=False),
    Column("receipt", JSONB, nullable=False),
    UniqueConstraint("tenant_id", "branch_id", "batch_key", name="uq_crm_import_batch_key"),
)
