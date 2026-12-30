"""Only expose one requested, session-authorized membership and branch."""

from alembic import op

revision = "0004_membership_context"
down_revision = "0003_local_identity"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("""
        CREATE FUNCTION public.resolve_membership_scope(
            p_session_hash varchar, p_tenant uuid, p_branch uuid
        ) RETURNS TABLE (membership_id uuid, user_id uuid, role varchar, access_version integer)
        LANGUAGE sql STABLE SECURITY DEFINER
        SET search_path = pg_catalog, public
        AS $$
            SELECT m.id, m.user_id, m.role, m.access_version
            FROM public.auth_sessions s
            JOIN public.users u ON u.id = s.user_id AND u.status = 'active'
            JOIN public.memberships m ON m.user_id = u.id AND m.status = 'active'
            JOIN public.branches b ON b.tenant_id = m.tenant_id AND b.id = p_branch
            WHERE s.token_hash = p_session_hash AND s.expires_at > statement_timestamp()
              AND m.tenant_id = p_tenant
              AND (m.role = 'owner' OR EXISTS (
                  SELECT 1 FROM public.branch_grants g
                  WHERE g.tenant_id = m.tenant_id AND g.membership_id = m.id
                    AND g.branch_id = b.id
              ))
        $$
    """)
    op.execute(
        "REVOKE ALL ON FUNCTION public.resolve_membership_scope(varchar,uuid,uuid) FROM PUBLIC"
    )
    op.execute(
        "GRANT EXECUTE ON FUNCTION public.resolve_membership_scope(varchar,uuid,uuid) TO growth_app"
    )


def downgrade() -> None:
    op.execute("DROP FUNCTION public.resolve_membership_scope(varchar,uuid,uuid)")
