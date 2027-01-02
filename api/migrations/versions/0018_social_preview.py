"""Frozen 0018_social_preview schema."""

from alembic import op
from sqlalchemy import (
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

revision = "0018_social_preview"
down_revision = "0017_whatsapp_preview"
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
        "social_campaign",
        Column("operation_key", Uuid, nullable=False),
        Column("payload_hash", String(64), nullable=False),
        Column("offer_id", Uuid, nullable=False),
        Column("account_id", String(85), nullable=False),
        Column("platform", String(12), nullable=False),
        Column("format", String(12), nullable=False),
        Column("caption", String(500), nullable=False),
        Column("asset_ref", String(85), nullable=False),
        Column("rights_ref", String(85), nullable=False),
        Column("language", String(12), nullable=False),
        Column("site", String(50), nullable=False),
        Column("keyword", String(30), nullable=False),
        Column("scheduled_at", DateTime(timezone=True), nullable=False),
        Column("expires_at", DateTime(timezone=True), nullable=False),
        Column("state", String(20), nullable=False),
        Column("post_ref", String(85)),
        ForeignKeyConstraint(
            ["tenant_id", "branch_id", "offer_id"],
            ["branch_offer.tenant_id", "branch_offer.branch_id", "branch_offer.offer_id"],
            name="fk_social_branch_offer",
        ),
        UniqueConstraint("tenant_id", "branch_id", "operation_key", name="uq_social_operation"),
        UniqueConstraint("account_id", "post_ref", name="uq_social_post"),
        CheckConstraint("platform IN ('instagram','facebook')", name="ck_social_platform"),
        CheckConstraint("format IN ('photo','reel','story','live')", name="ck_social_format"),
        CheckConstraint(
            "state IN ('draft','approved','simulated','manual')", name="ck_social_state"
        ),
        CheckConstraint("scheduled_at < expires_at", name="ck_social_window"),
        CheckConstraint("(state = 'simulated') = (post_ref IS NOT NULL)", name="ck_social_post"),
    )
    branch_record(
        "social_comment",
        Column("campaign_id", Uuid, nullable=False),
        Column("comment_ref", String(85), nullable=False),
        Column("action", String(30), nullable=False),
        Column("last_reply_at", DateTime(timezone=True)),
        scoped_fk("campaign_id", "social_campaign", "fk_social_comment_campaign"),
        UniqueConstraint("campaign_id", "comment_ref", name="uq_social_comment"),
        CheckConstraint(
            "action IN ('private_reply_preview','manual','ignored')", name="ck_social_action"
        ),
    )
    branch_record(
        "social_event",
        Column("campaign_id", Uuid, nullable=False),
        Column("event_ref", String(85), nullable=False),
        Column("payload_hash", String(64), nullable=False),
        Column("action", String(30), nullable=False),
        scoped_fk("campaign_id", "social_campaign", "fk_social_event_campaign"),
        UniqueConstraint("campaign_id", "event_ref", name="uq_social_event"),
    )
    branch_record(
        "social_metric",
        Column("campaign_id", Uuid, nullable=False),
        Column("evidence_ref", String(85), nullable=False),
        Column("kind", String(20), nullable=False),
        Column("value", Integer, nullable=False),
        scoped_fk("campaign_id", "social_campaign", "fk_social_metric_campaign"),
        UniqueConstraint("campaign_id", "kind", "evidence_ref", name="uq_social_metric_event"),
        CheckConstraint(
            "kind IN ('visit','qualified_lead','completed_sale','ad_spend_minor')",
            name="ck_social_metric_kind",
        ),
        CheckConstraint(
            "value > 0 AND (kind = 'ad_spend_minor' OR value = 1)", name="ck_social_metric_value"
        ),
    )
    protect("social_campaign", "state,post_ref")
    protect("social_comment", "last_reply_at")
    protect("social_event", "")
    protect("social_metric", "")


def downgrade():
    op.drop_table("social_metric")
    op.drop_table("social_event")
    op.drop_table("social_comment")
    op.drop_table("social_campaign")
