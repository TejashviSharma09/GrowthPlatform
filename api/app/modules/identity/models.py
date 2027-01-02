"""Task 2.1 persistence contracts; no authentication or runtime access yet."""

from sqlalchemy import (
    CheckConstraint,
    Column,
    DateTime,
    ForeignKey,
    ForeignKeyConstraint,
    Index,
    Integer,
    String,
    Table,
    UniqueConstraint,
    Uuid,
    func,
    text,
)

from app.core.database import Base

metadata = Base.metadata


def uuid_id():
    return Column("id", Uuid, primary_key=True)


def tenant_id():
    return Column("tenant_id", Uuid, ForeignKey("tenants.id"), nullable=False)


def created_at():
    return Column("created_at", DateTime(timezone=True), nullable=False, server_default=func.now())


tenants = Table(
    "tenants",
    metadata,
    uuid_id(),
    Column("slug", String(100), nullable=False, unique=True),
    Column("name", String(200), nullable=False),
    created_at(),
)
users = Table(
    "users",
    metadata,
    uuid_id(),
    Column("status", String(20), nullable=False, server_default="active"),
    CheckConstraint("status IN ('active', 'disabled')", name="ck_users_status"),
    created_at(),
)
branches = Table(
    "branches",
    metadata,
    uuid_id(),
    tenant_id(),
    Column("name", String(200), nullable=False),
    UniqueConstraint("tenant_id", "id", name="uq_branches_tenant_id"),
    created_at(),
)
memberships = Table(
    "memberships",
    metadata,
    uuid_id(),
    tenant_id(),
    Column("user_id", Uuid, ForeignKey("users.id"), nullable=False),
    Column("role", String(20), nullable=False),
    Column("status", String(20), nullable=False, server_default="active"),
    Column("access_version", Integer, nullable=False, server_default=text("1")),
    UniqueConstraint("tenant_id", "id", name="uq_memberships_tenant_id"),
    UniqueConstraint("tenant_id", "user_id", name="uq_memberships_tenant_user"),
    CheckConstraint("role IN ('staff', 'manager', 'owner')", name="ck_memberships_role"),
    CheckConstraint("status IN ('active', 'revoked')", name="ck_memberships_status"),
    CheckConstraint("access_version >= 1", name="ck_memberships_access_version"),
    Index("ix_memberships_user_id", "user_id"),
    created_at(),
)
branch_grants = Table(
    "branch_grants",
    metadata,
    Column("tenant_id", Uuid, primary_key=True),
    Column("membership_id", Uuid, primary_key=True),
    Column("branch_id", Uuid, primary_key=True),
    ForeignKeyConstraint(
        ["tenant_id", "membership_id"],
        ["memberships.tenant_id", "memberships.id"],
        name="fk_grants_membership",
    ),
    ForeignKeyConstraint(
        ["tenant_id", "branch_id"],
        ["branches.tenant_id", "branches.id"],
        name="fk_grants_branch",
    ),
    Index("ix_grants_tenant_branch", "tenant_id", "branch_id"),
    created_at(),
)
service_accounts = Table(
    "service_accounts",
    metadata,
    uuid_id(),
    tenant_id(),
    Column("name", String(200), nullable=False),
    Column("status", String(20), nullable=False, server_default="disabled"),
    UniqueConstraint("tenant_id", "id", name="uq_service_accounts_tenant_id"),
    CheckConstraint("status IN ('active', 'disabled')", name="ck_service_accounts_status"),
    created_at(),
)
channel_connections = Table(
    "channel_connections",
    metadata,
    uuid_id(),
    tenant_id(),
    Column("branch_id", Uuid, nullable=True),
    Column("provider", String(50), nullable=False),
    Column("provider_account_id", String(200), nullable=False),
    Column("status", String(20), nullable=False, server_default="disabled"),
    UniqueConstraint("provider", "provider_account_id", name="uq_channel_provider_account"),
    UniqueConstraint("tenant_id", "branch_id", "id", name="uq_channel_scope_id"),
    ForeignKeyConstraint(
        ["tenant_id", "branch_id"],
        ["branches.tenant_id", "branches.id"],
        name="fk_channel_branch",
    ),
    CheckConstraint("status IN ('active', 'disabled')", name="ck_channel_status"),
    Index("ix_channels_tenant_branch", "tenant_id", "branch_id"),
    created_at(),
)
audit_events = Table(
    "audit_events",
    metadata,
    uuid_id(),
    tenant_id(),
    Column("membership_id", Uuid, nullable=True),
    Column("service_account_id", Uuid, nullable=True),
    Column("action", String(100), nullable=False),
    Column("target_type", String(100), nullable=False),
    Column("target_id", Uuid, nullable=False),
    Column("reason_code", String(100), nullable=False),
    ForeignKeyConstraint(
        ["tenant_id", "membership_id"],
        ["memberships.tenant_id", "memberships.id"],
        name="fk_audit_membership",
    ),
    ForeignKeyConstraint(
        ["tenant_id", "service_account_id"],
        ["service_accounts.tenant_id", "service_accounts.id"],
        name="fk_audit_service_account",
    ),
    CheckConstraint(
        "(membership_id IS NULL) <> (service_account_id IS NULL)",
        name="ck_audit_one_actor",
    ),
    created_at(),
    Index("ix_audit_tenant_created", "tenant_id", "created_at"),
    Index("ix_audit_tenant_membership", "tenant_id", "membership_id"),
    Index("ix_audit_tenant_service", "tenant_id", "service_account_id"),
)
