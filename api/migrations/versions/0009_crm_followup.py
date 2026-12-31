"""Phase 3.4 import receipts and scoped outbox acknowledgement."""

from alembic import op

revision = "0009_crm_followup"
down_revision = "0008_crm"
branch_labels = None
depends_on = None

SCOPE = (
    "tenant_id = NULLIF(current_setting('app.tenant_id', true), '')::uuid AND "
    "branch_id = NULLIF(current_setting('app.branch_id', true), '')::uuid AND "
    "NULLIF(current_setting('app.membership_id', true), '') IS NOT NULL"
)


def upgrade():
    op.execute("""
        CREATE TABLE crm_import_batch (
            id uuid PRIMARY KEY,
            tenant_id uuid NOT NULL,
            branch_id uuid NOT NULL,
            created_at timestamptz NOT NULL DEFAULT now(),
            batch_key uuid NOT NULL,
            payload_hash varchar(64) NOT NULL,
            receipt jsonb NOT NULL,
            CONSTRAINT fk_crm_import_batch_branch FOREIGN KEY (tenant_id, branch_id)
                REFERENCES branches (tenant_id,id),
            CONSTRAINT uq_crm_import_batch_scope_id UNIQUE (tenant_id,branch_id,id),
            CONSTRAINT uq_crm_import_batch_key UNIQUE (tenant_id,branch_id,batch_key)
        )
    """)
    op.execute("ALTER TABLE crm_import_batch ENABLE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE crm_import_batch FORCE ROW LEVEL SECURITY")
    op.execute(
        "CREATE POLICY owner_maintenance ON crm_import_batch FOR ALL TO growth_owner "
        "USING (true) WITH CHECK (true)"
    )
    op.execute("GRANT SELECT, INSERT ON crm_import_batch TO growth_app")
    op.execute(
        f"CREATE POLICY staff_read ON crm_import_batch FOR SELECT TO growth_app USING ({SCOPE})"
    )
    op.execute(
        f"CREATE POLICY staff_insert ON crm_import_batch FOR INSERT TO growth_app "
        f"WITH CHECK ({SCOPE})"
    )
    op.execute("GRANT UPDATE (processed_at) ON crm_outbox TO growth_app")
    op.execute(
        f"CREATE POLICY staff_ack ON crm_outbox FOR UPDATE TO growth_app "
        f"USING ({SCOPE}) WITH CHECK ({SCOPE})"
    )


def downgrade():
    op.execute("DROP POLICY staff_ack ON crm_outbox")
    op.execute("REVOKE UPDATE (processed_at) ON crm_outbox FROM growth_app")
    op.drop_table("crm_import_batch")
