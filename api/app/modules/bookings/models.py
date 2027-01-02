"""Branch-owned reservation, payment attempt, refund and journal records."""

from sqlalchemy import (
    BigInteger,
    CheckConstraint,
    Column,
    DateTime,
    ForeignKeyConstraint,
    Integer,
    String,
    UniqueConstraint,
    Uuid,
)

from app.modules.crm.models import branch_record


def scoped_fk(column, target, name):
    return ForeignKeyConstraint(
        ["tenant_id", "branch_id", column],
        [f"{target}.tenant_id", f"{target}.branch_id", f"{target}.id"],
        name=name,
    )


reservation = branch_record(
    "reservation",
    Column("quote_id", Uuid, nullable=False),
    Column("operation_key", Uuid, nullable=False),
    Column("payload_hash", String(64), nullable=False),
    Column("mode", String(20), nullable=False),
    Column("status", String(20), nullable=False),
    Column("version", Integer, nullable=False),
    Column("starts_at", DateTime(timezone=True), nullable=False),
    Column("ends_at", DateTime(timezone=True), nullable=False),
    Column("venue_timezone", String(64), nullable=False),
    Column("hold_until", DateTime(timezone=True)),
    Column("external_ref", String(100)),
    scoped_fk("quote_id", "quote_version", "fk_reservation_quote"),
    UniqueConstraint("tenant_id", "branch_id", "quote_id", name="uq_reservation_quote"),
    UniqueConstraint("tenant_id", "branch_id", "operation_key", name="uq_reservation_operation"),
    CheckConstraint("version > 0 AND ends_at > starts_at", name="ck_reservation_interval"),
    CheckConstraint(
        "mode IN ('manual','exclusive','shared') AND status IN "
        "('requested','held','confirmed','completed','expired','cancelled','no_show',"
        "'needs_review')",
        name="ck_reservation_state",
    ),
    CheckConstraint("status <> 'held' OR hold_until IS NOT NULL", name="ck_reservation_hold"),
)

booking_event = branch_record(
    "booking_event",
    Column("reservation_id", Uuid, nullable=False),
    Column("version", Integer, nullable=False),
    Column("status", String(20), nullable=False),
    Column("actor_id", Uuid, nullable=False),
    Column("reason", String(40), nullable=False),
    scoped_fk("reservation_id", "reservation", "fk_booking_event_reservation"),
    ForeignKeyConstraint(
        ["tenant_id", "actor_id"],
        ["memberships.tenant_id", "memberships.id"],
        name="fk_booking_event_actor",
    ),
    UniqueConstraint("reservation_id", "version", name="uq_booking_event_version"),
)

payment_attempt = branch_record(
    "payment_attempt",
    Column("reservation_id", Uuid, nullable=False),
    Column("operation_key", Uuid, nullable=False),
    Column("merchant_ref", String(100), nullable=False),
    Column("provider", String(20), nullable=False),
    Column("order_ref", String(100), nullable=False),
    Column("payment_ref", String(100)),
    Column("status", String(20), nullable=False),
    Column("amount_minor", BigInteger, nullable=False),
    Column("currency", String(3), nullable=False),
    scoped_fk("reservation_id", "reservation", "fk_payment_reservation"),
    UniqueConstraint("tenant_id", "branch_id", "reservation_id", name="uq_payment_reservation"),
    UniqueConstraint("tenant_id", "branch_id", "operation_key", name="uq_payment_operation"),
    UniqueConstraint("provider", "merchant_ref", "order_ref", name="uq_payment_order"),
    UniqueConstraint("provider", "merchant_ref", "payment_ref", name="uq_payment_capture"),
    UniqueConstraint(
        "tenant_id",
        "branch_id",
        "id",
        "merchant_ref",
        "payment_ref",
        "amount_minor",
        "currency",
        name="uq_payment_receipt_snapshot",
    ),
    CheckConstraint(
        "amount_minor > 0 AND currency = 'INR' AND provider = 'fake'",
        name="ck_payment_amount",
    ),
    CheckConstraint(
        "status IN ('created','pending','unknown','failed','captured','disputed','needs_review')"
        " AND (status NOT IN ('captured','disputed') OR payment_ref IS NOT NULL)",
        name="ck_payment_state",
    ),
)

refund = branch_record(
    "refund",
    Column("payment_id", Uuid, nullable=False),
    Column("operation_key", Uuid, nullable=False),
    Column("amount_minor", BigInteger, nullable=False),
    Column("status", String(24), nullable=False),
    Column("version", Integer, nullable=False),
    Column("approved_by", Uuid),
    Column("external_ref", String(100)),
    scoped_fk("payment_id", "payment_attempt", "fk_refund_payment"),
    ForeignKeyConstraint(
        ["tenant_id", "approved_by"],
        ["memberships.tenant_id", "memberships.id"],
        name="fk_refund_approver",
    ),
    UniqueConstraint("tenant_id", "branch_id", "operation_key", name="uq_refund_operation"),
    CheckConstraint("amount_minor > 0 AND version > 0", name="ck_refund_amount"),
    CheckConstraint(
        "status IN ('requested','approved','submitted','settled','failed',"
        "'pending_reconciliation') AND (status NOT IN "
        "('approved','submitted','settled','pending_reconciliation') OR approved_by IS NOT NULL)",
        name="ck_refund_state",
    ),
)
