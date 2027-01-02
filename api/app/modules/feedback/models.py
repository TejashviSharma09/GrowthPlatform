from sqlalchemy import (
    CheckConstraint,
    Column,
    DateTime,
    ForeignKeyConstraint,
    Integer,
    String,
    UniqueConstraint,
    Uuid,
)

from app.modules.bookings.models import scoped_fk
from app.modules.crm.models import branch_record

feedback = branch_record(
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

review = branch_record(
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
    UniqueConstraint("tenant_id", "branch_id", "account_id", "review_ref", name="uq_google_review"),
    CheckConstraint("rating BETWEEN 1 AND 5", name="ck_google_review_rating"),
    CheckConstraint("reply_code IN ('thanks','apology')", name="ck_google_review_reply"),
    CheckConstraint("state IN ('draft','approved','simulated')", name="ck_google_review_state"),
    CheckConstraint("(state = 'draft') = (approved_by IS NULL)", name="ck_google_review_approval"),
)
