"""Frozen schema for 0011_bookings."""

from alembic import op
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
    text,
)

revision = "0011_bookings"
down_revision = "0010_quotes"
branch_labels = None
depends_on = None

SCOPE = (
    "tenant_id = NULLIF(current_setting('app.tenant_id', true), '')::uuid AND "
    "branch_id = NULLIF(current_setting('app.branch_id', true), '')::uuid AND "
    "NULLIF(current_setting('app.membership_id', true), '') IS NOT NULL"
)


def scoped_fk(column, target, name):
    return ForeignKeyConstraint(
        ["tenant_id", "branch_id", column],
        [f"{target}.tenant_id", f"{target}.branch_id", f"{target}.id"],
        name=name,
    )


def branch_record(name, *columns):
    op.create_table(
        name,
        Column("id", Uuid, primary_key=True),
        Column("tenant_id", Uuid, nullable=False),
        Column("branch_id", Uuid, nullable=False),
        Column("created_at", DateTime(timezone=True), nullable=False, server_default=text("now()")),
        *columns,
        ForeignKeyConstraint(
            ["tenant_id", "branch_id"],
            ["branches.tenant_id", "branches.id"],
            name=f"fk_{name}_branch",
        ),
        UniqueConstraint("tenant_id", "branch_id", "id", name=f"uq_{name}_scope_id"),
    )


def protect(table, mutable):
    op.execute(f"ALTER TABLE {table} ENABLE ROW LEVEL SECURITY")
    op.execute(f"ALTER TABLE {table} FORCE ROW LEVEL SECURITY")
    op.execute(
        f"CREATE POLICY owner_maintenance ON {table} FOR ALL TO growth_owner "
        "USING (true) WITH CHECK (true)"
    )
    op.execute(f"GRANT SELECT, INSERT ON {table} TO growth_app")
    op.execute(f"CREATE POLICY scoped_read ON {table} FOR SELECT TO growth_app USING ({SCOPE})")
    op.execute(
        f"CREATE POLICY scoped_insert ON {table} FOR INSERT TO growth_app WITH CHECK ({SCOPE})"
    )
    if mutable:
        op.execute(f"GRANT UPDATE ({mutable}) ON {table} TO growth_app")
        op.execute(
            f"CREATE POLICY scoped_update ON {table} FOR UPDATE TO growth_app "
            f"USING ({SCOPE}) WITH CHECK ({SCOPE})"
        )


def upgrade():
    branch_record(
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
        UniqueConstraint(
            "tenant_id", "branch_id", "operation_key", name="uq_reservation_operation"
        ),
        CheckConstraint("version > 0 AND ends_at > starts_at", name="ck_reservation_interval"),
        CheckConstraint(
            "mode IN ('manual','exclusive','shared') AND status IN "
            "('requested','held','confirmed','completed','expired','cancelled','no_show',"
            "'needs_review')",
            name="ck_reservation_state",
        ),
        CheckConstraint(
            "status <> 'held' OR hold_until IS NOT NULL", name="ck_reservation_hold"
        ),
    )

    branch_record(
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

    branch_record(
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
        CheckConstraint(
            "amount_minor > 0 AND currency = 'INR' AND provider = 'fake'",
            name="ck_payment_amount",
        ),
        CheckConstraint(
            "status IN ('created','pending','unknown','failed','captured','disputed',"
            "'needs_review')"
            " AND (status NOT IN ('captured','disputed') OR payment_ref IS NOT NULL)",
            name="ck_payment_state",
        ),
    )

    branch_record(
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
            "('approved','submitted','settled','pending_reconciliation') OR "
            "approved_by IS NOT NULL)",
            name="ck_refund_state",
        ),
    )
    protect("reservation", "status,version,hold_until,external_ref")
    protect("booking_event", "")
    protect("payment_attempt", "status,payment_ref")
    protect("refund", "status,version,approved_by,external_ref")


def downgrade():
    op.drop_table("refund")
    op.drop_table("payment_attempt")
    op.drop_table("booking_event")
    op.drop_table("reservation")
