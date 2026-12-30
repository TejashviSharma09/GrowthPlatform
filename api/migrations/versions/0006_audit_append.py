"""Permit only scoped branch-read audit append; no runtime audit read or mutation."""

from alembic import op

revision = "0006_audit_append"
down_revision = "0005_forced_rls"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("""
        CREATE POLICY branch_read_audit ON audit_events FOR INSERT TO growth_app
        WITH CHECK (
            tenant_id = NULLIF(current_setting('app.tenant_id', true), '')::uuid
            AND membership_id = NULLIF(current_setting('app.membership_id', true), '')::uuid
            AND service_account_id IS NULL
            AND action = 'branch.context.read' AND target_type = 'branch'
            AND target_id = NULLIF(current_setting('app.branch_id', true), '')::uuid
            AND reason_code = 'authorized_read'
        )
    """)
    op.execute("GRANT INSERT ON audit_events TO growth_app")


def downgrade() -> None:
    op.execute("REVOKE INSERT ON audit_events FROM growth_app")
    op.execute("DROP POLICY branch_read_audit ON audit_events")
