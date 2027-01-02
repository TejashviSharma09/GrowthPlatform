from sqlalchemy import (
    CheckConstraint,
    Column,
    DateTime,
    ForeignKeyConstraint,
    Index,
    Integer,
    String,
    UniqueConstraint,
    Uuid,
)

from app.modules.bookings.models import scoped_fk
from app.modules.crm.models import branch_record

task = branch_record(
    "retention_task",
    Column("rule", String(30), nullable=False),
    Column("rule_version", Integer, nullable=False),
    Column("customer_id", Uuid, nullable=False),
    Column("trigger_id", Uuid, nullable=False),
    Column("owner_id", Uuid, nullable=False),
    Column("due_at", DateTime(timezone=True), nullable=False),
    Column("status", String(20), nullable=False),
    Column("reason", String(40), nullable=False),
    scoped_fk("trigger_id", "outcome_event", "fk_retention_trigger"),
    ForeignKeyConstraint(
        ["tenant_id", "owner_id"],
        ["memberships.tenant_id", "memberships.id"],
        name="fk_retention_owner",
    ),
    UniqueConstraint(
        "tenant_id",
        "branch_id",
        "rule",
        "rule_version",
        "customer_id",
        "trigger_id",
        name="uq_retention_occurrence",
    ),
    CheckConstraint("rule_version > 0", name="ck_retention_version"),
    CheckConstraint("status IN ('pending','reviewed','suppressed')", name="ck_retention_state"),
    Index("ix_retention_queue", "tenant_id", "branch_id", "status", "due_at"),
)
