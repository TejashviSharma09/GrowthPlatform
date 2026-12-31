"""Frozen fake checkout inbox and receipt schema."""

from alembic import op
from sqlalchemy import (
    BigInteger,
    CheckConstraint,
    Column,
    DateTime,
    ForeignKeyConstraint,
    String,
    UniqueConstraint,
    Uuid,
    text,
)

revision = "0013_checkout"
down_revision = "0012_capacity"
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
        "payment_inbox",
        Column("merchant_ref", String(100), nullable=False),
        Column("event_id", String(100), nullable=False),
        Column("payload_hash", String(64), nullable=False),
        Column("kind", String(24), nullable=False),
        Column("result", String(24), nullable=False),
        UniqueConstraint(
            "tenant_id", "branch_id", "merchant_ref", "event_id", name="uq_inbox_event"
        ),
    )

    branch_record(
        "payment_receipt",
        Column("payment_id", Uuid, nullable=False),
        Column("merchant_ref", String(100), nullable=False),
        Column("payment_ref", String(100), nullable=False),
        Column("amount_minor", BigInteger, nullable=False),
        Column("currency", String(3), nullable=False),
        scoped_fk("payment_id", "payment_attempt", "fk_receipt_payment"),
        UniqueConstraint("payment_id", name="uq_receipt_attempt"),
        UniqueConstraint("merchant_ref", "payment_ref", name="uq_receipt_capture"),
        CheckConstraint("amount_minor > 0 AND currency = 'INR'", name="ck_receipt_amount"),
    )

    branch_record(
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
        CheckConstraint(
            "(resolved_at IS NULL) = (resolution_ref IS NULL)", name="ck_review_resolution"
        ),
    )
    protect("payment_inbox", "result")
    protect("payment_receipt", "")
    protect("payment_review", "resolved_at,resolution_ref")


def downgrade():
    op.drop_table("payment_review")
    op.drop_table("payment_receipt")
    op.drop_table("payment_inbox")
