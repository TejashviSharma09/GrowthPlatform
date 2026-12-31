"""Phase 3.3 local CRM, exact snapshots and scoped policies."""

from alembic import op

revision = "0008_crm"
down_revision = "0007_catalogue"
branch_labels = None
depends_on = None

TABLES = ("customer_request", "marketing_consent", "lead", "lead_activity", "crm_outbox")
SCOPE = (
    "tenant_id = NULLIF(current_setting('app.tenant_id', true), '')::uuid AND "
    "branch_id = NULLIF(current_setting('app.branch_id', true), '')::uuid"
)
STAFF = "NULLIF(current_setting('app.membership_id', true), '') IS NOT NULL"
PUBLIC = "current_setting('app.public_demo', true) = 'yes' AND NOT (" + STAFF + ")"


def upgrade() -> None:
    op.create_unique_constraint(
        "uq_form_exact_revision",
        "form_revision",
        ["tenant_id", "offer_id", "revision_id", "id"],
    )
    op.execute("""
        CREATE TABLE customer_request (
        id UUID NOT NULL,
        tenant_id UUID NOT NULL,
        branch_id UUID NOT NULL,
        created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL,
        offer_id UUID NOT NULL,
        offer_revision_id UUID NOT NULL,
        form_revision_id UUID NOT NULL,
        reference UUID NOT NULL,
        idempotency_hash VARCHAR(64) NOT NULL,
        payload_hash VARCHAR(64) NOT NULL,
        email VARCHAR(254) NOT NULL,
        answers JSONB NOT NULL,
        selection JSONB NOT NULL,
        price_minor BIGINT,
        duration_minutes INTEGER NOT NULL,
        source VARCHAR(20) NOT NULL,
        due_at TIMESTAMP WITH TIME ZONE NOT NULL,
        PRIMARY KEY (id),
        CONSTRAINT fk_request_offer_revision FOREIGN KEY(tenant_id, offer_id,
            offer_revision_id) REFERENCES offer_revision (tenant_id, offer_id, id),
        CONSTRAINT fk_request_form_revision FOREIGN KEY(tenant_id, offer_id,
            offer_revision_id, form_revision_id) REFERENCES form_revision (tenant_id,
            offer_id, revision_id, id),
        CONSTRAINT uq_request_retry UNIQUE (tenant_id, branch_id, idempotency_hash),
        CONSTRAINT ck_request_source CHECK (source IN ('web', 'csv')),
        CONSTRAINT ck_request_amount CHECK (duration_minutes > 0 AND (price_minor IS NULL OR
            price_minor >= 0)),
        CONSTRAINT fk_customer_request_branch FOREIGN KEY(tenant_id, branch_id) REFERENCES
            branches (tenant_id, id),
        CONSTRAINT uq_customer_request_scope_id UNIQUE (tenant_id, branch_id, id),
        UNIQUE (reference)
        )
    """)
    op.execute("""
        CREATE TABLE marketing_consent (
        id UUID NOT NULL,
        tenant_id UUID NOT NULL,
        branch_id UUID NOT NULL,
        created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL,
        request_id UUID NOT NULL,
        opt_in BOOLEAN NOT NULL,
        PRIMARY KEY (id),
        CONSTRAINT fk_consent_request FOREIGN KEY(tenant_id, branch_id, request_id)
            REFERENCES customer_request (tenant_id, branch_id, id),
        CONSTRAINT fk_marketing_consent_branch FOREIGN KEY(tenant_id, branch_id) REFERENCES
            branches (tenant_id, id),
        CONSTRAINT uq_marketing_consent_scope_id UNIQUE (tenant_id, branch_id, id),
        UNIQUE (request_id)
        )
    """)
    op.execute("""
        CREATE TABLE lead (
        id UUID NOT NULL,
        tenant_id UUID NOT NULL,
        branch_id UUID NOT NULL,
        created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL,
        request_id UUID NOT NULL,
        assigned_membership_id UUID,
        status VARCHAR(20) NOT NULL,
        version INTEGER NOT NULL,
        due_at TIMESTAMP WITH TIME ZONE NOT NULL,
        reason VARCHAR(30),
        outcome_ref VARCHAR(100),
        PRIMARY KEY (id),
        CONSTRAINT fk_lead_request FOREIGN KEY(tenant_id, branch_id, request_id) REFERENCES
            customer_request (tenant_id, branch_id, id),
        CONSTRAINT fk_lead_assignee FOREIGN KEY(tenant_id, assigned_membership_id)
            REFERENCES memberships (tenant_id, id),
        CONSTRAINT ck_lead_status CHECK (status IN
            ('new','assigned','contacted','qualified','won','lost')),
        CONSTRAINT ck_lead_version CHECK (version >= 1),
        CONSTRAINT fk_lead_branch FOREIGN KEY(tenant_id, branch_id) REFERENCES branches
            (tenant_id, id),
        CONSTRAINT uq_lead_scope_id UNIQUE (tenant_id, branch_id, id),
        UNIQUE (request_id)
        )
    """)
    op.execute("""
        CREATE TABLE lead_activity (
        id UUID NOT NULL,
        tenant_id UUID NOT NULL,
        branch_id UUID NOT NULL,
        created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL,
        lead_id UUID NOT NULL,
        actor_membership_id UUID,
        kind VARCHAR(30) NOT NULL,
        detail VARCHAR(200) NOT NULL,
        PRIMARY KEY (id),
        CONSTRAINT fk_activity_lead FOREIGN KEY(tenant_id, branch_id, lead_id) REFERENCES
            lead (tenant_id, branch_id, id),
        CONSTRAINT fk_activity_actor FOREIGN KEY(tenant_id, actor_membership_id) REFERENCES
            memberships (tenant_id, id),
        CONSTRAINT fk_lead_activity_branch FOREIGN KEY(tenant_id, branch_id) REFERENCES
            branches (tenant_id, id),
        CONSTRAINT uq_lead_activity_scope_id UNIQUE (tenant_id, branch_id, id)
        )
    """)
    op.execute("""
        CREATE TABLE crm_outbox (
        id UUID NOT NULL,
        tenant_id UUID NOT NULL,
        branch_id UUID NOT NULL,
        created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL,
        lead_id UUID NOT NULL,
        event_type VARCHAR(40) NOT NULL,
        processed_at TIMESTAMP WITH TIME ZONE,
        PRIMARY KEY (id),
        CONSTRAINT fk_outbox_lead FOREIGN KEY(tenant_id, branch_id, lead_id) REFERENCES lead
            (tenant_id, branch_id, id),
        CONSTRAINT uq_outbox_event UNIQUE (lead_id, event_type),
        CONSTRAINT fk_crm_outbox_branch FOREIGN KEY(tenant_id, branch_id) REFERENCES
            branches (tenant_id, id),
        CONSTRAINT uq_crm_outbox_scope_id UNIQUE (tenant_id, branch_id, id)
        )
    """)
    op.execute("""
        CREATE INDEX ix_lead_queue ON lead (tenant_id, branch_id, status, due_at)
    """)
    op.execute("""
        CREATE INDEX ix_activity_lead ON lead_activity (tenant_id, branch_id, lead_id,
            created_at)
    """)
    for table in TABLES:
        op.execute(f"ALTER TABLE {table} ENABLE ROW LEVEL SECURITY")
        op.execute(f"ALTER TABLE {table} FORCE ROW LEVEL SECURITY")
        op.execute(
            f"CREATE POLICY owner_maintenance ON {table} FOR ALL TO growth_owner "
            "USING (true) WITH CHECK (true)"
        )
        op.execute(f"GRANT INSERT, SELECT ON {table} TO growth_app")
        read = f"({STAFF})"
        if table == "customer_request":
            read += f" OR ({PUBLIC} AND idempotency_hash = current_setting('app.retry_hash', true))"
        op.execute(
            f"CREATE POLICY scoped_read ON {table} FOR SELECT TO growth_app "
            f"USING ({SCOPE} AND ({read}))"
        )
        op.execute(
            f"CREATE POLICY scoped_insert ON {table} FOR INSERT TO growth_app "
            f"WITH CHECK ({SCOPE} AND (({STAFF}) OR ({PUBLIC})))"
        )
    op.execute(
        "GRANT UPDATE (assigned_membership_id,status,version,due_at,reason,outcome_ref) "
        "ON lead TO growth_app"
    )
    op.execute(
        f"CREATE POLICY staff_update ON lead FOR UPDATE TO growth_app "
        f"USING ({SCOPE} AND ({STAFF})) WITH CHECK ({SCOPE} AND ({STAFF}))"
    )
    op.execute("""
        CREATE FUNCTION public.crm_assignable(p_tenant uuid, p_branch uuid, p_member uuid)
        RETURNS boolean LANGUAGE sql STABLE SECURITY DEFINER
        SET search_path = pg_catalog, public AS $$
            SELECT EXISTS (
                SELECT 1 FROM public.memberships m
                JOIN public.users u ON u.id=m.user_id AND u.status='active'
                JOIN public.branches b ON b.id=p_branch AND b.tenant_id=p_tenant
                WHERE m.id=p_member AND m.tenant_id=p_tenant AND m.status='active'
                  AND p_tenant = NULLIF(current_setting('app.tenant_id',true),'')::uuid
                  AND p_branch = NULLIF(current_setting('app.branch_id',true),'')::uuid
                  AND NULLIF(current_setting('app.membership_id',true),'') IS NOT NULL
                  AND (m.role='owner' OR EXISTS (
                    SELECT 1 FROM public.branch_grants g WHERE g.tenant_id=p_tenant
                    AND g.branch_id=p_branch AND g.membership_id=m.id))
            )
        $$
    """)
    op.execute("REVOKE ALL ON FUNCTION public.crm_assignable(uuid,uuid,uuid) FROM PUBLIC")
    op.execute("GRANT EXECUTE ON FUNCTION public.crm_assignable(uuid,uuid,uuid) TO growth_app")


def downgrade() -> None:
    op.execute("DROP FUNCTION public.crm_assignable(uuid,uuid,uuid)")
    for table in reversed(TABLES):
        op.drop_table(table)
    op.drop_constraint("uq_form_exact_revision", "form_revision", type_="unique")
