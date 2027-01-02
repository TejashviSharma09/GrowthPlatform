"""Frozen 0016_channel_dispatch schema."""

from alembic import op
from sqlalchemy import (
    Boolean,
    CheckConstraint,
    Column,
    Date,
    DateTime,
    ForeignKey,
    ForeignKeyConstraint,
    Index,
    Integer,
    String,
    UniqueConstraint,
    Uuid,
    text,
)

revision = "0016_channel_dispatch"
down_revision = "0015_channel_preview"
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
    op.create_table(
        "channel_tenant_control",
        Column("tenant_id", Uuid, ForeignKey("tenants.id"), primary_key=True),
        Column("paused", Boolean, nullable=False),
        Column("day", Date, nullable=False),
        Column("attempts", Integer, nullable=False),
        CheckConstraint("attempts >= 0", name="ck_channel_control_attempts"),
    )
    op.execute("ALTER TABLE channel_tenant_control ENABLE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE channel_tenant_control FORCE ROW LEVEL SECURITY")
    op.execute(
        "CREATE POLICY owner_maintenance ON channel_tenant_control FOR ALL TO growth_owner "
        "USING (true) WITH CHECK (true)"
    )
    predicate = (
        "tenant_id = NULLIF(current_setting('app.tenant_id', true), '')::uuid AND "
        "NULLIF(current_setting('app.membership_id', true), '') IS NOT NULL"
    )
    op.execute(
        "GRANT SELECT, INSERT, UPDATE (paused, day, attempts) "
        "ON channel_tenant_control TO growth_app"
    )
    op.execute(
        "CREATE POLICY scoped_access ON channel_tenant_control FOR ALL TO growth_app "
        f"USING ({predicate}) WITH CHECK ({predicate})"
    )
    op.execute("GRANT UPDATE (assigned_to) ON channel_conversation TO growth_app")

    branch_record(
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
    branch_record(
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
    branch_record(
        "channel_delivery_event",
        Column("delivery_id", Uuid, nullable=False),
        Column("state", String(24), nullable=False),
        Column("reason", String(40), nullable=False),
        Column("attempt", Integer, nullable=False),
        scoped_fk("delivery_id", "channel_delivery", "fk_delivery_event_delivery"),
        CheckConstraint("attempt BETWEEN 0 AND 3", name="ck_delivery_event_attempt"),
        Index("ix_delivery_event", "tenant_id", "branch_id", "delivery_id", "created_at"),
    )
    protect(
        "channel_permission",
        "service_consent,marketing_consent,service_template,marketing_template,evidence_ref",
    )
    protect("channel_delivery", "state,attempts,next_at,reason,provider_ref")
    protect("channel_delivery_event", "")


def downgrade():
    op.execute("REVOKE UPDATE (assigned_to) ON channel_conversation FROM growth_app")
    op.drop_table("channel_tenant_control")
    op.drop_table("channel_delivery_event")
    op.drop_table("channel_delivery")
    op.drop_table("channel_permission")
