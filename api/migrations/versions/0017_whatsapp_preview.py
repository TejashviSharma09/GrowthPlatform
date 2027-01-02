"""Frozen 0017_whatsapp_preview schema."""

from alembic import op
from sqlalchemy import (
    Boolean,
    Column,
    DateTime,
    ForeignKeyConstraint,
    String,
    UniqueConstraint,
    Uuid,
    text,
)

revision = "0017_whatsapp_preview"
down_revision = "0016_channel_dispatch"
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
        "whatsapp_preview_setup",
        Column("account_id", String(85), nullable=False),
        Column("ownership", Boolean, nullable=False),
        Column("number_registered", Boolean, nullable=False),
        Column("permissions", Boolean, nullable=False),
        Column("subscribed", Boolean, nullable=False),
        Column("webhook_verified", Boolean, nullable=False),
        Column("templates_reviewed", Boolean, nullable=False),
        Column("billing_owner", Boolean, nullable=False),
        Column("escalation", Boolean, nullable=False),
        Column("test_opt_in", Boolean, nullable=False),
        Column("evidence", String(85), nullable=False),
        UniqueConstraint("tenant_id", "branch_id", "account_id", name="uq_whatsapp_setup_account"),
    )
    protect(
        "whatsapp_preview_setup",
        "ownership,number_registered,permissions,subscribed,webhook_verified,templates_reviewed,billing_owner,escalation,test_opt_in,evidence",
    )


def downgrade():
    op.drop_table("whatsapp_preview_setup")
