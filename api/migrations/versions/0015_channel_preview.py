"""Preview messaging inbox and manual review outbox."""

from alembic import op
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
    text,
)

revision = "0015_channel_preview"
down_revision = "0014_phase4_integrity"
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


def upgrade():
    op.create_unique_constraint(
        "uq_channel_scope_id", "channel_connections", ["tenant_id", "branch_id", "id"]
    )
    op.execute("""
        CREATE FUNCTION public.resolve_preview_channel(p_account varchar) RETURNS uuid
        LANGUAGE sql STABLE SECURITY DEFINER
        SET search_path = pg_catalog, public
        AS $$
            SELECT c.id FROM public.channel_connections c
            JOIN public.memberships m ON m.tenant_id = c.tenant_id
            WHERE c.provider = 'preview' AND c.provider_account_id = p_account
              AND c.status = 'active'
              AND c.tenant_id = NULLIF(current_setting('app.tenant_id', true), '')::uuid
              AND c.branch_id = NULLIF(current_setting('app.branch_id', true), '')::uuid
              AND m.id = NULLIF(current_setting('app.membership_id', true), '')::uuid
              AND m.user_id = NULLIF(current_setting('app.user_id', true), '')::uuid
              AND m.access_version = NULLIF(current_setting('app.access_version', true), '')::int
              AND m.status = 'active' AND m.role IN ('manager','owner')
              AND (m.role = 'owner' OR EXISTS (
                  SELECT 1 FROM public.branch_grants g
                  WHERE g.tenant_id = m.tenant_id AND g.membership_id = m.id
                    AND g.branch_id = c.branch_id
              ))
        $$
    """)
    op.execute("REVOKE ALL ON FUNCTION public.resolve_preview_channel(varchar) FROM PUBLIC")
    op.execute("GRANT EXECUTE ON FUNCTION public.resolve_preview_channel(varchar) TO growth_app")
    branch_record(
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

    branch_record(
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

    branch_record(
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

    protect("channel_conversation", "last_inbound_at,opted_out,human_takeover")
    protect("channel_inbox", "")
    protect("channel_outbox", "")


def downgrade():
    op.drop_table("channel_outbox")
    op.drop_table("channel_inbox")
    op.drop_table("channel_conversation")
    op.execute("DROP FUNCTION public.resolve_preview_channel(varchar)")
    op.drop_constraint("uq_channel_scope_id", "channel_connections", type_="unique")
