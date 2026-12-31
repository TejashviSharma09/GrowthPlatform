"""Local capacity is authoritative only for explicitly configured resources."""

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    Column,
    DateTime,
    Integer,
    String,
    UniqueConstraint,
    Uuid,
    column,
    func,
    text,
)
from sqlalchemy.dialects.postgresql import ExcludeConstraint

from app.modules.bookings.models import scoped_fk
from app.modules.crm.models import branch_record

resource = branch_record(
    "capacity_resource",
    Column("label", String(80), nullable=False),
    Column("cleanup_minutes", Integer, nullable=False),
    CheckConstraint("cleanup_minutes BETWEEN 0 AND 120", name="ck_resource_cleanup"),
    UniqueConstraint("tenant_id", "branch_id", "label", name="uq_resource_label"),
)

shared_session = branch_record(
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

allocation = branch_record(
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

seat_claim = branch_record(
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
