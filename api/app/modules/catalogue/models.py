"""Tenant-owned, versioned catalogue. Branch assignments select published snapshots."""

from sqlalchemy import (
    BigInteger,
    Boolean,
    CheckConstraint,
    Column,
    DateTime,
    ForeignKeyConstraint,
    Integer,
    String,
    Table,
    UniqueConstraint,
    Uuid,
)
from sqlalchemy.dialects.postgresql import JSONB

from app.modules.identity.models import created_at, metadata, tenant_id, uuid_id

offer = Table(
    "offer",
    metadata,
    uuid_id(),
    tenant_id(),
    Column("slug", String(100), nullable=False),
    UniqueConstraint("tenant_id", "id", name="uq_offer_tenant_id"),
    UniqueConstraint("tenant_id", "slug", name="uq_offer_tenant_slug"),
    created_at(),
)
offer_revision = Table(
    "offer_revision",
    metadata,
    uuid_id(),
    tenant_id(),
    Column("offer_id", Uuid, nullable=False),
    Column("version", Integer, nullable=False),
    Column("name", String(200), nullable=False),
    Column("currency", String(3), nullable=False),
    Column("price_minor", BigInteger),
    Column("tax_treatment", String(20), nullable=False),
    Column("duration_minutes", Integer, nullable=False),
    Column("availability_mode", String(20), nullable=False),
    Column("published_at", DateTime(timezone=True)),
    ForeignKeyConstraint(
        ["tenant_id", "offer_id"], ["offer.tenant_id", "offer.id"], name="fk_revision_offer"
    ),
    UniqueConstraint("tenant_id", "offer_id", "id", name="uq_revision_offer_id"),
    UniqueConstraint("tenant_id", "offer_id", "version", name="uq_revision_version"),
    CheckConstraint("version > 0 AND duration_minutes > 0", name="ck_revision_positive"),
    CheckConstraint("currency = 'INR'", name="ck_revision_currency"),
    CheckConstraint(
        "tax_treatment IN ('inclusive', 'exclusive', 'not_applicable')",
        name="ck_revision_tax",
    ),
    CheckConstraint(
        "(availability_mode = 'fixed' AND price_minor IS NOT NULL AND price_minor >= 0) OR "
        "(availability_mode = 'enquiry' AND price_minor IS NULL)",
        name="ck_revision_price",
    ),
    created_at(),
)


def revision_child(name, *columns):
    return Table(
        name,
        metadata,
        uuid_id(),
        tenant_id(),
        Column("offer_id", Uuid, nullable=False),
        Column("revision_id", Uuid, nullable=False),
        *columns,
        ForeignKeyConstraint(
            ["tenant_id", "offer_id", "revision_id"],
            ["offer_revision.tenant_id", "offer_revision.offer_id", "offer_revision.id"],
            name=f"fk_{name}_revision",
        ),
        created_at(),
    )


def choice(name):
    return revision_child(
        name,
        Column("label", String(120), nullable=False),
        Column("price_delta_minor", BigInteger, nullable=False),
        Column("duration_delta_minutes", Integer, nullable=False),
        Column("enabled", Boolean, nullable=False),
        CheckConstraint(
            "price_delta_minor >= 0 AND duration_delta_minutes >= 0",
            name=f"ck_{name}_positive",
        ),
        UniqueConstraint("tenant_id", "revision_id", "label", name=f"uq_{name}_label"),
    )


variant = choice("variant")
modifier = choice("modifier")
media_asset = revision_child(
    "media_asset",
    Column("asset_key", String(200), nullable=False),
    Column("alt_text", String(200), nullable=False),
    UniqueConstraint("tenant_id", "revision_id", "asset_key", name="uq_media_revision_key"),
)
form_revision = revision_child(
    "form_revision",
    Column("version", Integer, nullable=False),
    Column("fields", JSONB, nullable=False),
    CheckConstraint("version > 0 AND jsonb_typeof(fields) = 'array'", name="ck_form_fields"),
    UniqueConstraint("tenant_id", "revision_id", "version", name="uq_form_revision_version"),
    UniqueConstraint("tenant_id", "offer_id", "revision_id", "id", name="uq_form_exact_revision"),
)
branch_offer = Table(
    "branch_offer",
    metadata,
    Column("tenant_id", Uuid, primary_key=True),
    Column("branch_id", Uuid, primary_key=True),
    Column("offer_id", Uuid, primary_key=True),
    Column("revision_id", Uuid, nullable=False),
    Column("enabled", Boolean, nullable=False),
    Column("active_from", DateTime(timezone=True), nullable=False),
    Column("active_until", DateTime(timezone=True)),
    ForeignKeyConstraint(
        ["tenant_id", "branch_id"],
        ["branches.tenant_id", "branches.id"],
        name="fk_assignment_branch",
    ),
    ForeignKeyConstraint(
        ["tenant_id", "offer_id", "revision_id"],
        ["offer_revision.tenant_id", "offer_revision.offer_id", "offer_revision.id"],
        name="fk_assignment_revision",
    ),
    CheckConstraint(
        "active_until IS NULL OR active_until > active_from", name="ck_assignment_dates"
    ),
    created_at(),
)
