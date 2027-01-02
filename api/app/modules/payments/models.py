"""Verified inbox, financial effect and reconciliation work records."""

from sqlalchemy import (
    BigInteger,
    CheckConstraint,
    Column,
    DateTime,
    ForeignKeyConstraint,
    String,
    UniqueConstraint,
    Uuid,
)

from app.modules.bookings.models import scoped_fk
from app.modules.crm.models import branch_record

payment_inbox = branch_record(
    "payment_inbox",
    Column("merchant_ref", String(100), nullable=False),
    Column("event_id", String(100), nullable=False),
    Column("payload_hash", String(64), nullable=False),
    Column("kind", String(24), nullable=False),
    Column("result", String(24), nullable=False),
    UniqueConstraint("tenant_id", "branch_id", "merchant_ref", "event_id", name="uq_inbox_event"),
    CheckConstraint("result IN ('received','applied','ignored','review')", name="ck_inbox_result"),
)

receipt = branch_record(
    "payment_receipt",
    Column("payment_id", Uuid, nullable=False),
    Column("merchant_ref", String(100), nullable=False),
    Column("payment_ref", String(100), nullable=False),
    Column("amount_minor", BigInteger, nullable=False),
    Column("currency", String(3), nullable=False),
    scoped_fk("payment_id", "payment_attempt", "fk_receipt_payment"),
    ForeignKeyConstraint(
        [
            "tenant_id",
            "branch_id",
            "payment_id",
            "merchant_ref",
            "payment_ref",
            "amount_minor",
            "currency",
        ],
        [
            "payment_attempt.tenant_id",
            "payment_attempt.branch_id",
            "payment_attempt.id",
            "payment_attempt.merchant_ref",
            "payment_attempt.payment_ref",
            "payment_attempt.amount_minor",
            "payment_attempt.currency",
        ],
        name="fk_receipt_exact_capture",
    ),
    UniqueConstraint("payment_id", name="uq_receipt_attempt"),
    UniqueConstraint("merchant_ref", "payment_ref", name="uq_receipt_capture"),
    CheckConstraint("amount_minor > 0 AND currency = 'INR'", name="ck_receipt_amount"),
)

review_case = branch_record(
    "payment_review",
    Column("inbox_id", Uuid, nullable=False),
    Column("payment_id", Uuid),
    Column("reason", String(40), nullable=False),
    Column("assigned_to", Uuid, nullable=False),
    Column("resolved_at", DateTime(timezone=True)),
    Column("resolution_ref", String(100)),
    scoped_fk("inbox_id", "payment_inbox", "fk_review_event"),
    scoped_fk("payment_id", "payment_attempt", "fk_review_payment"),
    UniqueConstraint("inbox_id", name="uq_review_inbox"),
    ForeignKeyConstraint(
        ["tenant_id", "assigned_to"],
        ["memberships.tenant_id", "memberships.id"],
        name="fk_review_assignee",
    ),
    CheckConstraint(
        "(resolved_at IS NULL) = (resolution_ref IS NULL)", name="ck_review_resolution"
    ),
)
