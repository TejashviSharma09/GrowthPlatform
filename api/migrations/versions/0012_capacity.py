"""Frozen capacity schema; preinstall btree_gist as local admin."""

from alembic import op
from sqlalchemy import (
    Boolean,
    CheckConstraint,
    Column,
    DateTime,
    ForeignKeyConstraint,
    Integer,
    String,
    UniqueConstraint,
    Uuid,
    column,
    func,
    text,
)
from sqlalchemy.dialects.postgresql import ExcludeConstraint

revision = "0012_capacity"
down_revision = "0011_bookings"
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
        "capacity_resource",
        Column("label", String(80), nullable=False),
        Column("cleanup_minutes", Integer, nullable=False),
        CheckConstraint("cleanup_minutes BETWEEN 0 AND 120", name="ck_resource_cleanup"),
        UniqueConstraint("tenant_id", "branch_id", "label", name="uq_resource_label"),
    )

    branch_record(
        "capacity_session",
        Column("label", String(80), nullable=False),
        Column("starts_at", DateTime(timezone=True), nullable=False),
        Column("ends_at", DateTime(timezone=True), nullable=False),
        Column("capacity", Integer, nullable=False),
        Column("reserved", Integer, nullable=False),
        CheckConstraint(
            "ends_at > starts_at AND capacity BETWEEN 1 AND 10000 "
            "AND reserved BETWEEN 0 AND capacity", name="ck_session_capacity"
        ),
        UniqueConstraint(
            "tenant_id", "branch_id", "label", "starts_at", name="uq_session_slot"
        ),
    )

    branch_record(
        "capacity_allocation",
        Column("reservation_id", Uuid, nullable=False),
        Column("resource_id", Uuid, nullable=False),
        Column("starts_at", DateTime(timezone=True), nullable=False),
        Column("blocked_until", DateTime(timezone=True), nullable=False),
        Column("active", Boolean, nullable=False),
        scoped_fk("reservation_id", "reservation", "fk_allocation_booking"),
        scoped_fk("resource_id", "capacity_resource", "fk_allocation_resource"),
        UniqueConstraint("reservation_id", "resource_id", name="uq_allocation_resource"),
        CheckConstraint("blocked_until > starts_at", name="ck_allocation_interval"),
        ExcludeConstraint(
            ("resource_id", "="),
            (func.tstzrange(column("starts_at"), column("blocked_until"), "[)"), "&&"),
            where=text("active"),
            name="excl_active_resource_interval",
        ),
    )

    branch_record(
        "capacity_seat_claim",
        Column("reservation_id", Uuid, nullable=False),
        Column("session_id", Uuid, nullable=False),
        Column("quantity", Integer, nullable=False),
        Column("active", Boolean, nullable=False),
        scoped_fk("reservation_id", "reservation", "fk_seat_booking"),
        scoped_fk("session_id", "capacity_session", "fk_seat_session"),
        UniqueConstraint("reservation_id", name="uq_seat_booking"),
        CheckConstraint("quantity BETWEEN 1 AND 100", name="ck_seat_quantity"),
    )
    protect("capacity_resource", "")
    protect("capacity_session", "reserved")
    protect("capacity_allocation", "active")
    protect("capacity_seat_claim", "active")


def downgrade():
    op.drop_table("capacity_seat_claim")
    op.drop_table("capacity_allocation")
    op.drop_table("capacity_session")
    op.drop_table("capacity_resource")
