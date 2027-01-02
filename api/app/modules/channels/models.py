"""Branch-scoped, synthetic-only messaging records."""

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    Column,
    DateTime,
    ForeignKeyConstraint,
    Index,
    String,
    UniqueConstraint,
    Uuid,
)

from app.modules.bookings.models import scoped_fk
from app.modules.crm.models import branch_record


def connection_fk(name):
    return ForeignKeyConstraint(
        ["tenant_id", "branch_id", "connection_id"],
        [
            "channel_connections.tenant_id",
            "channel_connections.branch_id",
            "channel_connections.id",
        ],
        name=name,
    )


conversation = branch_record(
    "channel_conversation",
    Column("connection_id", Uuid, nullable=False),
    Column("conversation_ref", String(85), nullable=False),
    Column("assigned_to", Uuid, nullable=False),
    Column("last_inbound_at", DateTime(timezone=True)),
    Column("opted_out", Boolean, nullable=False),
    Column("human_takeover", Boolean, nullable=False),
    connection_fk("fk_channel_conversation_connection"),
    ForeignKeyConstraint(
        ["tenant_id", "assigned_to"],
        ["memberships.tenant_id", "memberships.id"],
        name="fk_channel_conversation_assignee",
    ),
    UniqueConstraint("connection_id", "conversation_ref", name="uq_channel_conversation_ref"),
)

inbox = branch_record(
    "channel_inbox",
    Column("connection_id", Uuid, nullable=False),
    Column("conversation_id", Uuid, nullable=False),
    Column("account_id", String(85), nullable=False),
    Column("provider_event_id", String(85), nullable=False),
    Column("event_at", DateTime(timezone=True), nullable=False),
    Column("payload_hash", String(64), nullable=False),
    Column("kind", String(20), nullable=False),
    Column("delivery_status", String(20), nullable=False),
    connection_fk("fk_channel_inbox_connection"),
    scoped_fk("conversation_id", "channel_conversation", "fk_channel_inbox_conversation"),
    UniqueConstraint("connection_id", "provider_event_id", name="uq_channel_inbox_event"),
    CheckConstraint(
        "kind IN ('enquiry','opt_out','human_requested')", name="ck_channel_inbox_kind"
    ),
    CheckConstraint("delivery_status = 'received'", name="ck_channel_inbox_delivery"),
)

outbox = branch_record(
    "channel_outbox",
    Column("inbox_id", Uuid, nullable=False),
    Column("conversation_id", Uuid, nullable=False),
    Column("draft_code", String(24), nullable=False),
    Column("status", String(20), nullable=False),
    scoped_fk("inbox_id", "channel_inbox", "fk_channel_outbox_inbox"),
    scoped_fk("conversation_id", "channel_conversation", "fk_channel_outbox_conversation"),
    UniqueConstraint("inbox_id", name="uq_channel_outbox_event"),
    CheckConstraint(
        "draft_code IN ('staff_review','opt_out_recorded','human_requested')",
        name="ck_channel_outbox_draft",
    ),
    CheckConstraint("status = 'manual_review'", name="ck_channel_outbox_status"),
    Index("ix_channel_outbox_queue", "tenant_id", "branch_id", "created_at"),
)
