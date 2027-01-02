"""Frozen 0019_feedback_preview schema."""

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

revision = "0019_feedback_preview"
down_revision = "0018_social_preview"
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
        "customer_feedback",
        Column("reservation_id", Uuid, nullable=False),
        Column("score", Integer, nullable=False),
        Column("category", String(20), nullable=False),
        Column("resolved_at", DateTime(timezone=True)),
        scoped_fk("reservation_id", "reservation", "fk_feedback_reservation"),
        UniqueConstraint("reservation_id", name="uq_feedback_reservation"),
        CheckConstraint("score BETWEEN 1 AND 5", name="ck_feedback_score"),
        CheckConstraint(
            "category IN ('service','waiting','communication','other')", name="ck_feedback_category"
        ),
    )
    branch_record(
        "google_review_preview",
        Column("account_id", String(85), nullable=False),
        Column("review_ref", String(85), nullable=False),
        Column("rating", Integer, nullable=False),
        Column("reply_code", String(20), nullable=False),
        Column("state", String(20), nullable=False),
        Column("approved_by", Uuid),
        ForeignKeyConstraint(
            ["tenant_id", "approved_by"],
            ["memberships.tenant_id", "memberships.id"],
            name="fk_google_review_approver",
        ),
        UniqueConstraint(
            "tenant_id", "branch_id", "account_id", "review_ref", name="uq_google_review"
        ),
        CheckConstraint("rating BETWEEN 1 AND 5", name="ck_google_review_rating"),
        CheckConstraint("reply_code IN ('thanks','apology')", name="ck_google_review_reply"),
        CheckConstraint("state IN ('draft','approved','simulated')", name="ck_google_review_state"),
        CheckConstraint(
            "(state = 'draft') = (approved_by IS NULL)", name="ck_google_review_approval"
        ),
    )
    protect("customer_feedback", "resolved_at")
    # Capability is verified by API before public scope is bound. Public role
    # can select only the receipt for that exact completed reservation.
    public_scope = (
        "tenant_id = NULLIF(current_setting('app.tenant_id', true), '')::uuid AND "
        "branch_id = NULLIF(current_setting('app.branch_id', true), '')::uuid AND "
        "current_setting('app.public_demo', true) = 'yes' AND "
        "reservation_id = NULLIF(current_setting('app.feedback_booking', true), '')::uuid"
    )
    op.execute(
        "CREATE POLICY feedback_public_insert ON customer_feedback FOR INSERT TO growth_app "
        f"WITH CHECK ({public_scope} AND resolved_at IS NULL)"
    )
    op.execute(
        "CREATE POLICY feedback_public_read ON customer_feedback FOR SELECT TO growth_app "
        f"USING ({public_scope})"
    )
    protect("google_review_preview", "state,approved_by")


def downgrade():
    op.drop_table("google_review_preview")
    op.drop_table("customer_feedback")
