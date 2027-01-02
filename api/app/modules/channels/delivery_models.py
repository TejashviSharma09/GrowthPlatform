"""Preview-only execution and audit state."""

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    Column,
    Date,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    String,
    Table,
    UniqueConstraint,
    Uuid,
)

from app.modules.bookings.models import scoped_fk
from app.modules.crm.models import branch_record
from app.modules.identity.models import metadata

control = Table(
    "channel_tenant_control",
    metadata,
    Column("tenant_id", Uuid, ForeignKey("tenants.id"), primary_key=True),
    Column("paused", Boolean, nullable=False),
    Column("day", Date, nullable=False),
    Column("attempts", Integer, nullable=False),
    CheckConstraint("attempts >= 0", name="ck_channel_control_attempts"),
)

permission = branch_record(
    "channel_permission",
    Column("conversation_id", Uuid, nullable=False),
    Column("service_consent", Boolean, nullable=False),
    Column("marketing_consent", Boolean, nullable=False),
    Column("service_template", Boolean, nullable=False),
    Column("marketing_template", Boolean, nullable=False),
    Column("evidence_ref", String(85), nullable=False),
    scoped_fk("conversation_id", "channel_conversation", "fk_permission_conversation"),
    UniqueConstraint("conversation_id", name="uq_channel_permission_conversation"),
)

delivery = branch_record(
    "channel_delivery",
    Column("outbox_id", Uuid, nullable=False),
    Column("logical_key", Uuid, nullable=False),
    Column("purpose", String(20), nullable=False),
    Column("scenario", String(24), nullable=False),
    Column("state", String(24), nullable=False),
    Column("attempts", Integer, nullable=False),
    Column("next_at", DateTime(timezone=True), nullable=False),
    Column("reason", String(40), nullable=False),
    Column("provider_ref", String(100)),
    scoped_fk("outbox_id", "channel_outbox", "fk_delivery_outbox"),
    UniqueConstraint("outbox_id", name="uq_delivery_outbox"),
    UniqueConstraint("tenant_id", "branch_id", "logical_key", name="uq_delivery_logical_key"),
    CheckConstraint("purpose IN ('service','marketing')", name="ck_delivery_purpose"),
    CheckConstraint(
        "scenario IN ('success','transient','ambiguous','rejected','invalid_credentials')",
        name="ck_delivery_scenario",
    ),
    CheckConstraint(
        "state IN ('queued','retry','simulated','suppressed','review','failed')",
        name="ck_delivery_state",
    ),
    CheckConstraint("attempts BETWEEN 0 AND 3", name="ck_delivery_attempts"),
    CheckConstraint(
        "(state = 'simulated') = (provider_ref IS NOT NULL)", name="ck_delivery_receipt"
    ),
    Index("ix_delivery_due", "tenant_id", "branch_id", "state", "next_at"),
)

delivery_event = branch_record(
    "channel_delivery_event",
    Column("delivery_id", Uuid, nullable=False),
    Column("state", String(24), nullable=False),
    Column("reason", String(40), nullable=False),
    Column("attempt", Integer, nullable=False),
    scoped_fk("delivery_id", "channel_delivery", "fk_delivery_event_delivery"),
    CheckConstraint("attempt BETWEEN 0 AND 3", name="ck_delivery_event_attempt"),
    Index("ix_delivery_event", "tenant_id", "branch_id", "delivery_id", "created_at"),
)
