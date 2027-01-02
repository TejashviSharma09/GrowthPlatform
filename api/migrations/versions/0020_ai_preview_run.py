"""Frozen durable draft review checkpoint."""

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
from sqlalchemy.dialects.postgresql import JSONB

revision = "0020_ai_preview_run"
down_revision = "0019_feedback_preview"
branch_labels = None
depends_on = None

SCOPE = (
    "tenant_id = NULLIF(current_setting('app.tenant_id', true), '')::uuid AND "
    "branch_id = NULLIF(current_setting('app.branch_id', true), '')::uuid AND "
    "NULLIF(current_setting('app.membership_id', true), '') IS NOT NULL"
)


def upgrade():
    op.create_table(
        "ai_preview_run",
        Column("id", Uuid, primary_key=True),
        Column("tenant_id", Uuid, nullable=False),
        Column("branch_id", Uuid, nullable=False),
        Column("created_at", DateTime(timezone=True), nullable=False, server_default=text("now()")),
        Column("operation_key", Uuid, nullable=False),
        Column("membership_id", Uuid, nullable=False),
        Column("access_version", Integer, nullable=False),
        Column("request_hash", String(64), nullable=False),
        Column("draft", JSONB, nullable=False),
        Column("digest", String(64), nullable=False),
        Column("state", String(20), nullable=False),
        Column("version", Integer, nullable=False),
        Column("reviewer", Uuid),
        ForeignKeyConstraint(
            ["tenant_id", "branch_id"],
            ["branches.tenant_id", "branches.id"],
            name="fk_ai_preview_run_branch",
        ),
        UniqueConstraint("tenant_id", "branch_id", "id", name="uq_ai_preview_run_scope_id"),
        ForeignKeyConstraint(
            ["tenant_id", "membership_id"],
            ["memberships.tenant_id", "memberships.id"],
            name="fk_ai_run_creator",
        ),
        ForeignKeyConstraint(
            ["tenant_id", "reviewer"],
            ["memberships.tenant_id", "memberships.id"],
            name="fk_ai_run_reviewer",
        ),
        UniqueConstraint(
            "tenant_id", "branch_id", "membership_id", "operation_key", name="uq_ai_run_operation"
        ),
        CheckConstraint(
            "state IN ('pending','approved','rejected','completed')", name="ck_ai_run_state"
        ),
        CheckConstraint("version >= 1", name="ck_ai_run_version"),
        CheckConstraint("(state = 'pending') = (reviewer IS NULL)", name="ck_ai_run_reviewer"),
    )
    op.execute("ALTER TABLE ai_preview_run ENABLE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE ai_preview_run FORCE ROW LEVEL SECURITY")
    op.execute(
        "CREATE POLICY owner_maintenance ON ai_preview_run FOR ALL TO growth_owner "
        "USING (true) WITH CHECK (true)"
    )
    op.execute("GRANT SELECT, INSERT ON ai_preview_run TO growth_app")
    op.execute("GRANT UPDATE (state, version, reviewer) ON ai_preview_run TO growth_app")
    op.execute(
        f"CREATE POLICY scoped_read ON ai_preview_run FOR SELECT TO growth_app USING ({SCOPE})"
    )
    op.execute(
        "CREATE POLICY scoped_insert ON ai_preview_run FOR INSERT TO growth_app "
        f"WITH CHECK ({SCOPE})"
    )
    op.execute(
        f"CREATE POLICY scoped_update ON ai_preview_run FOR UPDATE TO growth_app "
        f"USING ({SCOPE}) WITH CHECK ({SCOPE})"
    )


def downgrade():
    op.drop_table("ai_preview_run")
