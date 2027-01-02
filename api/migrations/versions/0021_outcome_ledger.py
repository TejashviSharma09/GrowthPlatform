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

revision = "0021_outcome_ledger"
down_revision = "0020_ai_preview_run"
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


def downgrade():
    op.drop_table("outcome_event")
