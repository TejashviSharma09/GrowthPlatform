"""Phase 7 scoped persistence (frozen schema)."""

from alembic import op
from sqlalchemy import (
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

revision = "0022_retention_rules"
down_revision = "0021_outcome_ledger"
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
        "retention_task",
        Column("rule", String(30), nullable=False),
        Column("rule_version", Integer, nullable=False),
        Column("customer_id", Uuid, nullable=False),
        Column("trigger_id", Uuid, nullable=False),
        Column("owner_id", Uuid, nullable=False),
        Column("due_at", DateTime(timezone=True), nullable=False),
        Column("status", String(20), nullable=False),
        Column("reason", String(40), nullable=False),
        scoped_fk("trigger_id", "outcome_event", "fk_retention_trigger"),
        ForeignKeyConstraint(
            ["tenant_id", "owner_id"],
            ["memberships.tenant_id", "memberships.id"],
            name="fk_retention_owner",
        ),
        UniqueConstraint(
            "tenant_id",
            "branch_id",
            "rule",
            "rule_version",
            "customer_id",
            "trigger_id",
            name="uq_retention_occurrence",
        ),
        CheckConstraint("rule_version > 0", name="ck_retention_version"),
        CheckConstraint("status IN ('pending','reviewed','suppressed')", name="ck_retention_state"),
        Index("ix_retention_queue", "tenant_id", "branch_id", "status", "due_at"),
    )

    op.execute("GRANT UPDATE (status, reason) ON retention_task TO growth_app")
    op.execute(
        "CREATE POLICY scoped_update ON retention_task FOR UPDATE TO growth_app "
        f"USING ({SCOPE}) WITH CHECK ({SCOPE})"
    )


def downgrade():
    op.drop_table("retention_task")
