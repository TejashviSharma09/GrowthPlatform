"""Force row security before granting narrowly scoped runtime reads."""

from alembic import op

revision = "0005_forced_rls"
down_revision = "0004_membership_context"
branch_labels = None
depends_on = None

TABLES = (
    "tenants",
    "branches",
    "memberships",
    "branch_grants",
    "service_accounts",
    "channel_connections",
    "audit_events",
)
TENANT = "NULLIF(current_setting('app.tenant_id', true), '')::uuid"
BRANCH = "NULLIF(current_setting('app.branch_id', true), '')::uuid"


def upgrade() -> None:
    for table in TABLES:
        op.execute(f"ALTER TABLE {table} ENABLE ROW LEVEL SECURITY")
        op.execute(f"ALTER TABLE {table} FORCE ROW LEVEL SECURITY")
        # Trusted offline owner and narrow SECURITY DEFINER lookup only.
        op.execute(
            f"CREATE POLICY owner_maintenance ON {table} FOR ALL TO growth_owner "
            "USING (true) WITH CHECK (true)"
        )
    op.execute(
        f"CREATE POLICY tenant_read ON tenants FOR SELECT TO growth_app USING (id = {TENANT})"
    )
    op.execute(
        "CREATE POLICY branch_read ON branches FOR SELECT TO growth_app "
        f"USING (tenant_id = {TENANT} AND id = {BRANCH})"
    )
    op.execute("GRANT SELECT ON tenants, branches TO growth_app")


def downgrade() -> None:
    op.execute("REVOKE SELECT ON tenants, branches FROM growth_app")
    op.execute("DROP POLICY branch_read ON branches")
    op.execute("DROP POLICY tenant_read ON tenants")
    for table in TABLES:
        op.execute(f"DROP POLICY owner_maintenance ON {table}")
        op.execute(f"ALTER TABLE {table} NO FORCE ROW LEVEL SECURITY")
        op.execute(f"ALTER TABLE {table} DISABLE ROW LEVEL SECURITY")
