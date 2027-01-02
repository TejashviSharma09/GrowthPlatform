from sqlalchemy import (
    CheckConstraint,
    Column,
    ForeignKeyConstraint,
    Integer,
    String,
    UniqueConstraint,
    Uuid,
)
from sqlalchemy.dialects.postgresql import JSONB

from app.modules.crm.models import branch_record

run = branch_record(
    "ai_preview_run",
    Column("operation_key", Uuid, nullable=False),
    Column("membership_id", Uuid, nullable=False),
    Column("access_version", Integer, nullable=False),
    Column("request_hash", String(64), nullable=False),
    Column("draft", JSONB, nullable=False),
    Column("digest", String(64), nullable=False),
    Column("state", String(20), nullable=False),
    Column("version", Integer, nullable=False),
    Column("reviewer", Uuid),
    ForeignKeyConstraint(
        ["tenant_id", "membership_id"],
        ["memberships.tenant_id", "memberships.id"],
        name="fk_ai_run_creator",
    ),
    ForeignKeyConstraint(
        ["tenant_id", "reviewer"],
        ["memberships.tenant_id", "memberships.id"],
        name="fk_ai_run_reviewer",
    ),
    UniqueConstraint(
        "tenant_id", "branch_id", "membership_id", "operation_key", name="uq_ai_run_operation"
    ),
    CheckConstraint(
        "state IN ('pending','approved','rejected','completed')", name="ck_ai_run_state"
    ),
    CheckConstraint("version >= 1", name="ck_ai_run_version"),
    CheckConstraint("(state = 'pending') = (reviewer IS NULL)", name="ck_ai_run_reviewer"),
)
