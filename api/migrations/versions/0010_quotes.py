"""Phase 4.1 versioned INR quote snapshots and scoped lifecycle."""

from alembic import op
from sqlalchemy import (
    BigInteger,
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

revision = "0010_quotes"
down_revision = "0009_crm_followup"
branch_labels = None
depends_on = None

SCOPE = (
    "tenant_id = NULLIF(current_setting('app.tenant_id', true), '')::uuid AND "
    "branch_id = NULLIF(current_setting('app.branch_id', true), '')::uuid AND "
    "NULLIF(current_setting('app.membership_id', true), '') IS NOT NULL"
)


def upgrade():
    op.create_unique_constraint(
        "uq_request_quote_revision",
        "customer_request",
        ["tenant_id", "branch_id", "id", "offer_revision_id"],
    )
    op.create_table(
        "quote_version",
        Column("id", Uuid, primary_key=True),
        Column("tenant_id", Uuid, nullable=False),
        Column("branch_id", Uuid, nullable=False),
        Column("created_at", DateTime(timezone=True), nullable=False, server_default=text("now()")),
        ForeignKeyConstraint(
            ["tenant_id", "branch_id"],
            ["branches.tenant_id", "branches.id"],
            name="fk_quote_version_branch",
        ),
        UniqueConstraint("tenant_id", "branch_id", "id", name="uq_quote_version_scope_id"),
        Column("request_id", Uuid, nullable=False),
        Column("version", Integer, nullable=False),
        Column("operation_key", Uuid, nullable=False),
        Column("payload_hash", String(64), nullable=False),
        Column("status", String(20), nullable=False),
        Column("offer_revision_id", Uuid, nullable=False),
        Column("service_name", String(200), nullable=False),
        Column("currency", String(3), nullable=False),
        Column("tax_treatment", String(20), nullable=False),
        Column("unit_minor", BigInteger, nullable=False),
        Column("quantity", Integer, nullable=False),
        Column("travel_minor", BigInteger, nullable=False),
        Column("fee_minor", BigInteger, nullable=False),
        Column("discount_minor", BigInteger, nullable=False),
        Column("subtotal_minor", BigInteger, nullable=False),
        Column("total_minor", BigInteger, nullable=False),
        Column("deposit_bps", Integer, nullable=False),
        Column("deposit_minor", BigInteger, nullable=False),
        Column("cancellation_terms", String(300), nullable=False),
        Column("expires_at", DateTime(timezone=True), nullable=False),
        Column("created_by", Uuid, nullable=False),
        Column("approved_by", Uuid),
        Column("approved_at", DateTime(timezone=True)),
        Column("accepted_by", Uuid),
        Column("accepted_at", DateTime(timezone=True)),
        Column("acceptance_ref", String(100)),
        ForeignKeyConstraint(
            ["tenant_id", "branch_id", "request_id", "offer_revision_id"],
            [
                "customer_request.tenant_id",
                "customer_request.branch_id",
                "customer_request.id",
                "customer_request.offer_revision_id",
            ],
            name="fk_quote_request",
        ),
        ForeignKeyConstraint(
            ["tenant_id", "created_by"],
            ["memberships.tenant_id", "memberships.id"],
            name="fk_quote_creator",
        ),
        ForeignKeyConstraint(
            ["tenant_id", "approved_by"],
            ["memberships.tenant_id", "memberships.id"],
            name="fk_quote_approver",
        ),
        ForeignKeyConstraint(
            ["tenant_id", "accepted_by"],
            ["memberships.tenant_id", "memberships.id"],
            name="fk_quote_accepter",
        ),
        UniqueConstraint(
            "tenant_id", "branch_id", "request_id", "version", name="uq_quote_version"
        ),
        UniqueConstraint("tenant_id", "branch_id", "operation_key", name="uq_quote_operation"),
        CheckConstraint("version > 0 AND quantity BETWEEN 1 AND 100", name="ck_quote_quantity"),
        CheckConstraint(
            "currency = 'INR' AND tax_treatment IN ('inclusive','not_applicable')",
            name="ck_quote_currency_tax",
        ),
        CheckConstraint(
            "unit_minor BETWEEN 0 AND 100000000 AND travel_minor BETWEEN 0 AND 100000000 AND "
            "fee_minor BETWEEN 0 AND 100000000 AND discount_minor BETWEEN 0 AND 100000000 AND "
            "subtotal_minor = unit_minor * quantity + travel_minor + fee_minor AND "
            "total_minor = subtotal_minor - discount_minor AND total_minor >= 0 AND "
            "deposit_bps BETWEEN 0 AND 10000 AND "
            "deposit_minor = (total_minor * deposit_bps + 5000) / 10000",
            name="ck_quote_money",
        ),
        CheckConstraint(
            "status IN ('draft','sent','accepted','expired','superseded','declined') AND "
            "((approved_by IS NULL AND approved_at IS NULL) OR "
            "(approved_by IS NOT NULL AND approved_at IS NOT NULL)) AND "
            "(status NOT IN ('sent','accepted','declined') OR approved_at IS NOT NULL) AND "
            "((status = 'accepted' AND accepted_by IS NOT NULL AND accepted_at IS NOT NULL "
            "AND acceptance_ref IS NOT NULL AND accepted_at < expires_at) OR "
            "(status <> 'accepted' AND accepted_by IS NULL AND accepted_at IS NULL "
            "AND acceptance_ref IS NULL))",
            name="ck_quote_state",
        ),
    )
    op.create_index(
        "uq_quote_open",
        "quote_version",
        ["tenant_id", "branch_id", "request_id"],
        unique=True,
        postgresql_where=text("status IN ('draft','sent','accepted')"),
    )
    op.execute("ALTER TABLE quote_version ENABLE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE quote_version FORCE ROW LEVEL SECURITY")
    op.execute(
        "CREATE POLICY owner_maintenance ON quote_version FOR ALL TO growth_owner "
        "USING (true) WITH CHECK (true)"
    )
    op.execute("GRANT SELECT, INSERT ON quote_version TO growth_app")
    op.execute(
        "GRANT UPDATE (status,approved_by,approved_at,accepted_by,accepted_at,acceptance_ref) "
        "ON quote_version TO growth_app"
    )
    op.execute(
        f"CREATE POLICY staff_read ON quote_version FOR SELECT TO growth_app USING ({SCOPE})"
    )
    op.execute(
        f"CREATE POLICY staff_insert ON quote_version FOR INSERT TO growth_app WITH CHECK ({SCOPE})"
    )
    op.execute(
        f"CREATE POLICY staff_update ON quote_version FOR UPDATE TO growth_app "
        f"USING ({SCOPE}) WITH CHECK ({SCOPE})"
    )


def downgrade():
    op.drop_table("quote_version")
    op.drop_constraint("uq_request_quote_revision", "customer_request", type_="unique")
