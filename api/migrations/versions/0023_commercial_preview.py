"""Phase 7 scoped persistence (frozen schema)."""

from alembic import op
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
    text,
)
from sqlalchemy.dialects.postgresql import JSONB

revision = "0023_commercial_preview"

down_revision = "0022_retention_rules"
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
    indexes = [item for item in columns if isinstance(item, Index)]
    op.create_table(
        name,
        Column("id", Uuid, primary_key=True),
        Column("tenant_id", Uuid, nullable=False),
        Column("branch_id", Uuid, nullable=False),
        Column("created_at", DateTime(timezone=True), nullable=False, server_default=text("now()")),
        *(item for item in columns if not isinstance(item, Index)),
        ForeignKeyConstraint(
            ["tenant_id", "branch_id"],
            ["branches.tenant_id", "branches.id"],
            name=f"fk_{name}_branch",
        ),
        UniqueConstraint("tenant_id", "branch_id", "id", name=f"uq_{name}_scope_id"),
    )
    for index in indexes:
        op.create_index(index.name, name, [str(expr) for expr in index.expressions])
    op.execute(f"ALTER TABLE {name} ENABLE ROW LEVEL SECURITY")
    op.execute(f"ALTER TABLE {name} FORCE ROW LEVEL SECURITY")
    op.execute(
        f"CREATE POLICY owner_maintenance ON {name} FOR ALL TO growth_owner "
        "USING (true) WITH CHECK (true)"
    )
    op.execute(f"GRANT SELECT, INSERT ON {name} TO growth_app")
    op.execute(f"CREATE POLICY scoped_read ON {name} FOR SELECT TO growth_app USING ({SCOPE})")
    op.execute(
        f"CREATE POLICY scoped_insert ON {name} FOR INSERT TO growth_app WITH CHECK ({SCOPE})"
    )


def upgrade():
    branch_record(
        "loyalty_entry",
        Column("customer_id", Uuid, nullable=False),
        Column("operation_key", Uuid, nullable=False),
        Column("kind", String(20), nullable=False),
        Column("delta", BigInteger, nullable=False),
        Column("receipt_id", Uuid),
        Column("reverses_id", Uuid),
        Column("actor_id", Uuid, nullable=False),
        UniqueConstraint("tenant_id", "branch_id", "operation_key", name="uq_loyalty_operation"),
        UniqueConstraint("tenant_id", "branch_id", "receipt_id", "kind", name="uq_loyalty_receipt"),
        UniqueConstraint("reverses_id", name="uq_loyalty_reverse"),
        scoped_fk("reverses_id", "loyalty_entry", "fk_loyalty_reversal"),
        CheckConstraint(
            "(kind IN ('earned','referral') AND delta>0 AND receipt_id IS NOT NULL "
            "AND reverses_id IS NULL) OR (kind IN ('redeemed','expired') AND delta<0 "
            "AND receipt_id IS NULL AND reverses_id IS NULL) OR "
            "(kind='reversed' AND delta<0 AND receipt_id IS NULL AND reverses_id IS NOT NULL)",
            name="ck_loyalty_delta",
        ),
        Index("ix_loyalty_customer", "tenant_id", "branch_id", "customer_id"),
    )

    branch_record(
        "retention_campaign",
        Column("operation_key", Uuid, nullable=False),
        Column("audience", JSONB, nullable=False),
        Column("test_customer", Uuid, nullable=False),
        Column("rights_ref", String(85), nullable=False),
        Column("template_code", String(30), nullable=False),
        Column("unit_cost_minor", BigInteger, nullable=False),
        Column("stop_at", DateTime(timezone=True), nullable=False),
        Column("state", String(20), nullable=False),
        Column("approved_by", Uuid),
        UniqueConstraint(
            "tenant_id", "branch_id", "operation_key", name="uq_retention_campaign_op"
        ),
        CheckConstraint("unit_cost_minor>=0", name="ck_retention_campaign_cost"),
        CheckConstraint(
            "state IN ('draft','approved') AND (state='approved')=(approved_by IS NOT NULL)",
            name="ck_retention_campaign_state",
        ),
    )

    branch_record(
        "inventory_product",
        Column("sku", String(60), nullable=False),
        Column("unit", String(10), nullable=False),
        Column("reorder_at", BigInteger, nullable=False),
        UniqueConstraint("tenant_id", "branch_id", "sku", name="uq_inventory_sku"),
        CheckConstraint("unit IN ('each','g','ml') AND reorder_at>=0", name="ck_inventory_unit"),
    )

    branch_record(
        "inventory_movement",
        Column("product_id", Uuid, nullable=False),
        Column("operation_key", Uuid, nullable=False),
        Column("batch", String(60), nullable=False),
        Column("kind", String(20), nullable=False),
        Column("quantity", BigInteger, nullable=False),
        scoped_fk("product_id", "inventory_product", "fk_inventory_product"),
        UniqueConstraint("tenant_id", "branch_id", "operation_key", name="uq_inventory_operation"),
        CheckConstraint(
            "kind IN ('opening','receipt','usage','waste','count') AND quantity>=0",
            name="ck_inventory_movement",
        ),
        Index("ix_inventory_batch", "tenant_id", "branch_id", "product_id", "batch"),
    )

    branch_record(
        "inventory_purchase_preview",
        Column("product_id", Uuid, nullable=False),
        Column("operation_key", Uuid, nullable=False),
        Column("quantity", BigInteger, nullable=False),
        Column("state", String(20), nullable=False),
        Column("approved_by", Uuid),
        scoped_fk("product_id", "inventory_product", "fk_inventory_purchase_product"),
        UniqueConstraint(
            "tenant_id", "branch_id", "operation_key", name="uq_inventory_purchase_op"
        ),
        CheckConstraint(
            "quantity>0 AND state IN ('draft','approved') "
            "AND (state='approved')=(approved_by IS NOT NULL)",
            name="ck_inventory_purchase",
        ),
    )

    branch_record(
        "staff_work_time",
        Column("operation_key", Uuid, nullable=False),
        Column("lead_id", Uuid, nullable=False),
        Column("membership_id", Uuid, nullable=False),
        Column("minutes", Integer, nullable=False),
        Column("occurred_at", DateTime(timezone=True), nullable=False),
        scoped_fk("lead_id", "lead", "fk_work_time_lead"),
        ForeignKeyConstraint(
            ["tenant_id", "membership_id"],
            ["memberships.tenant_id", "memberships.id"],
            name="fk_work_time_actor",
        ),
        UniqueConstraint("tenant_id", "branch_id", "operation_key", name="uq_work_time_operation"),
        CheckConstraint("minutes BETWEEN 1 AND 480", name="ck_work_time_minutes"),
        Index("ix_work_time_period", "tenant_id", "branch_id", "occurred_at"),
    )

    for table in ("retention_campaign", "inventory_purchase_preview"):
        op.execute(f"GRANT UPDATE (state, approved_by) ON {table} TO growth_app")
        op.execute(
            f"CREATE POLICY scoped_update ON {table} FOR UPDATE TO growth_app "
            f"USING ({SCOPE}) WITH CHECK ({SCOPE})"
        )


def downgrade():
    op.drop_table("staff_work_time")
    op.drop_table("inventory_purchase_preview")
    op.drop_table("inventory_movement")
    op.drop_table("inventory_product")
    op.drop_table("retention_campaign")
    op.drop_table("loyalty_entry")
