"""Phase 3.1 catalogue snapshots and branch-scoped runtime reads."""

from alembic import op

revision = "0007_catalogue"
down_revision = "0006_audit_append"
branch_labels = None
depends_on = None

TABLES = (
    "offer",
    "offer_revision",
    "variant",
    "modifier",
    "media_asset",
    "form_revision",
    "branch_offer",
)
TENANT = "NULLIF(current_setting('app.tenant_id', true), '')::uuid"
BRANCH = "NULLIF(current_setting('app.branch_id', true), '')::uuid"


def upgrade() -> None:
    op.execute("""CREATE TABLE offer (
        id UUID NOT NULL,
        tenant_id UUID NOT NULL,
        slug VARCHAR(100) NOT NULL,
        created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL,
        PRIMARY KEY (id),
        CONSTRAINT uq_offer_tenant_id UNIQUE (tenant_id, id),
        CONSTRAINT uq_offer_tenant_slug UNIQUE (tenant_id, slug),
        FOREIGN KEY(tenant_id) REFERENCES tenants (id)
)
    """)
    op.execute("""CREATE TABLE offer_revision (
        id UUID NOT NULL,
        tenant_id UUID NOT NULL,
        offer_id UUID NOT NULL,
        version INTEGER NOT NULL,
        name VARCHAR(200) NOT NULL,
        currency VARCHAR(3) NOT NULL,
        price_minor BIGINT,
        tax_treatment VARCHAR(20) NOT NULL,
        duration_minutes INTEGER NOT NULL,
        availability_mode VARCHAR(20) NOT NULL,
        published_at TIMESTAMP WITH TIME ZONE,
        created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL,
        PRIMARY KEY (id),
        CONSTRAINT fk_revision_offer FOREIGN KEY(tenant_id, offer_id) REFERENCES offer
            (tenant_id, id),
        CONSTRAINT uq_revision_offer_id UNIQUE (tenant_id, offer_id, id),
        CONSTRAINT uq_revision_version UNIQUE (tenant_id, offer_id, version),
        CONSTRAINT ck_revision_positive CHECK (version > 0 AND duration_minutes > 0),
        CONSTRAINT ck_revision_currency CHECK (currency = 'INR'),
        CONSTRAINT ck_revision_tax CHECK (tax_treatment IN ('inclusive', 'exclusive',
            'not_applicable')),
        CONSTRAINT ck_revision_price CHECK ((availability_mode = 'fixed' AND price_minor
            IS NOT NULL AND price_minor >= 0) OR (availability_mode = 'enquiry' AND
            price_minor IS NULL)),
        FOREIGN KEY(tenant_id) REFERENCES tenants (id)
)
    """)
    op.execute("""CREATE TABLE variant (
        id UUID NOT NULL,
        tenant_id UUID NOT NULL,
        offer_id UUID NOT NULL,
        revision_id UUID NOT NULL,
        label VARCHAR(120) NOT NULL,
        price_delta_minor BIGINT NOT NULL,
        duration_delta_minutes INTEGER NOT NULL,
        enabled BOOLEAN NOT NULL,
        created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL,
        PRIMARY KEY (id),
        CONSTRAINT ck_variant_positive CHECK (price_delta_minor >= 0 AND
            duration_delta_minutes >= 0),
        CONSTRAINT uq_variant_label UNIQUE (tenant_id, revision_id, label),
        CONSTRAINT fk_variant_revision FOREIGN KEY(tenant_id, offer_id, revision_id)
            REFERENCES offer_revision (tenant_id, offer_id, id),
        FOREIGN KEY(tenant_id) REFERENCES tenants (id)
)
    """)
    op.execute("""CREATE TABLE modifier (
        id UUID NOT NULL,
        tenant_id UUID NOT NULL,
        offer_id UUID NOT NULL,
        revision_id UUID NOT NULL,
        label VARCHAR(120) NOT NULL,
        price_delta_minor BIGINT NOT NULL,
        duration_delta_minutes INTEGER NOT NULL,
        enabled BOOLEAN NOT NULL,
        created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL,
        PRIMARY KEY (id),
        CONSTRAINT ck_modifier_positive CHECK (price_delta_minor >= 0 AND
            duration_delta_minutes >= 0),
        CONSTRAINT uq_modifier_label UNIQUE (tenant_id, revision_id, label),
        CONSTRAINT fk_modifier_revision FOREIGN KEY(tenant_id, offer_id, revision_id)
            REFERENCES offer_revision (tenant_id, offer_id, id),
        FOREIGN KEY(tenant_id) REFERENCES tenants (id)
)
    """)
    op.execute("""CREATE TABLE media_asset (
        id UUID NOT NULL,
        tenant_id UUID NOT NULL,
        offer_id UUID NOT NULL,
        revision_id UUID NOT NULL,
        asset_key VARCHAR(200) NOT NULL,
        alt_text VARCHAR(200) NOT NULL,
        created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL,
        PRIMARY KEY (id),
        CONSTRAINT uq_media_revision_key UNIQUE (tenant_id, revision_id, asset_key),
        CONSTRAINT fk_media_asset_revision FOREIGN KEY(tenant_id, offer_id, revision_id)
            REFERENCES offer_revision (tenant_id, offer_id, id),
        FOREIGN KEY(tenant_id) REFERENCES tenants (id)
)
    """)
    op.execute("""CREATE TABLE form_revision (
        id UUID NOT NULL,
        tenant_id UUID NOT NULL,
        offer_id UUID NOT NULL,
        revision_id UUID NOT NULL,
        version INTEGER NOT NULL,
        fields JSONB NOT NULL,
        created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL,
        PRIMARY KEY (id),
        CONSTRAINT ck_form_fields CHECK (version > 0 AND jsonb_typeof(fields) =
            'array'),
        CONSTRAINT uq_form_revision_version UNIQUE (tenant_id, revision_id, version),
        CONSTRAINT fk_form_revision_revision FOREIGN KEY(tenant_id, offer_id,
            revision_id) REFERENCES offer_revision (tenant_id, offer_id, id),
        FOREIGN KEY(tenant_id) REFERENCES tenants (id)
)
    """)
    op.execute("""CREATE TABLE branch_offer (
        tenant_id UUID NOT NULL,
        branch_id UUID NOT NULL,
        offer_id UUID NOT NULL,
        revision_id UUID NOT NULL,
        enabled BOOLEAN NOT NULL,
        active_from TIMESTAMP WITH TIME ZONE NOT NULL,
        active_until TIMESTAMP WITH TIME ZONE,
        created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL,
        PRIMARY KEY (tenant_id, branch_id, offer_id),
        CONSTRAINT fk_assignment_branch FOREIGN KEY(tenant_id, branch_id) REFERENCES
            branches (tenant_id, id),
        CONSTRAINT fk_assignment_revision FOREIGN KEY(tenant_id, offer_id, revision_id)
            REFERENCES offer_revision (tenant_id, offer_id, id),
        CONSTRAINT ck_assignment_dates CHECK (active_until IS NULL OR active_until >
            active_from)
)
    """)
    # Prevent accidental changes in the ordinary offline publishing workflow.
    # The offline owner retains DELETE for disposable synthetic fixture maintenance.
    op.execute("""
        CREATE FUNCTION catalogue_revision_guard() RETURNS trigger LANGUAGE plpgsql AS $$
        BEGIN
            IF OLD.published_at IS NOT NULL THEN
                RAISE EXCEPTION 'Published revision is immutable' USING ERRCODE = '23514';
            END IF;
            RETURN NEW;
        END;
        $$
    """)
    op.execute("""
        CREATE TRIGGER revision_guard BEFORE UPDATE ON offer_revision
        FOR EACH ROW EXECUTE FUNCTION catalogue_revision_guard()
    """)
    op.execute("""
        CREATE FUNCTION catalogue_child_guard() RETURNS trigger LANGUAGE plpgsql AS $$
        DECLARE sealed timestamptz;
        BEGIN
            IF TG_OP = 'UPDATE' THEN
                SELECT published_at INTO sealed FROM offer_revision
                WHERE tenant_id = OLD.tenant_id AND id = OLD.revision_id FOR SHARE;
                IF sealed IS NOT NULL THEN
                    RAISE EXCEPTION 'Published revision is immutable' USING ERRCODE = '23514';
                END IF;
            END IF;
            SELECT published_at INTO sealed FROM offer_revision
            WHERE tenant_id = NEW.tenant_id AND id = NEW.revision_id FOR SHARE;
            IF sealed IS NOT NULL THEN
                RAISE EXCEPTION 'Published revision is immutable' USING ERRCODE = '23514';
            END IF;
            RETURN NEW;
        END;
        $$
    """)
    for table in ("variant", "modifier", "media_asset", "form_revision"):
        op.execute(
            f"CREATE TRIGGER child_guard BEFORE INSERT OR UPDATE ON {table} "
            "FOR EACH ROW EXECUTE FUNCTION catalogue_child_guard()"
        )
    op.execute("""
        CREATE FUNCTION catalogue_assignment_guard() RETURNS trigger LANGUAGE plpgsql AS $$
        DECLARE sealed timestamptz;
        BEGIN
            SELECT published_at INTO sealed FROM offer_revision
            WHERE tenant_id = NEW.tenant_id AND offer_id = NEW.offer_id
            AND id = NEW.revision_id FOR SHARE;
            IF sealed IS NULL THEN
                RAISE EXCEPTION 'Assign only published revisions' USING ERRCODE = '23514';
            END IF;
            RETURN NEW;
        END;
        $$
    """)
    op.execute("""
        CREATE TRIGGER assignment_guard BEFORE INSERT OR UPDATE ON branch_offer
        FOR EACH ROW EXECUTE FUNCTION catalogue_assignment_guard()
    """)
    for table in TABLES:
        op.execute(f"ALTER TABLE {table} ENABLE ROW LEVEL SECURITY")
        op.execute(f"ALTER TABLE {table} FORCE ROW LEVEL SECURITY")
        op.execute(
            f"CREATE POLICY owner_maintenance ON {table} FOR ALL TO growth_owner "
            "USING (true) WITH CHECK (true)"
        )
        op.execute(f"GRANT SELECT ON {table} TO growth_app")
    op.execute(
        "CREATE POLICY scoped_read ON branch_offer FOR SELECT TO growth_app "
        f"USING (tenant_id = {TENANT} AND branch_id = {BRANCH})"
    )
    for table in TABLES[:-1]:
        offer_key = "id" if table == "offer" else "offer_id"
        revision_match = (
            ""
            if table == "offer"
            else f" AND ba.revision_id = {table}."
            + ("id" if table == "offer_revision" else "revision_id")
        )
        op.execute(
            f"CREATE POLICY scoped_read ON {table} FOR SELECT TO growth_app USING "
            f"(tenant_id = {TENANT} AND EXISTS (SELECT 1 FROM branch_offer ba "
            f"WHERE ba.tenant_id = {table}.tenant_id AND ba.branch_id = {BRANCH} "
            f"AND ba.offer_id = {table}.{offer_key}{revision_match}))"
        )


def downgrade() -> None:
    # Policies on catalogue children depend on branch_offer. Drop them first.
    for table in TABLES:
        op.execute(f"DROP POLICY scoped_read ON {table}")
    for table in reversed(TABLES):
        op.drop_table(table)
    for name in ("catalogue_assignment_guard", "catalogue_child_guard", "catalogue_revision_guard"):
        op.execute(f"DROP FUNCTION {name}()")
