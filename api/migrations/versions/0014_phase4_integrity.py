"""Phase 4 acceptance hardening: bind financial receipt to exact capture."""

from alembic import op

revision = "0014_phase4_integrity"
down_revision = "0013_checkout"
branch_labels = None
depends_on = None


def upgrade():
    op.create_unique_constraint(
        "uq_payment_receipt_snapshot",
        "payment_attempt",
        ["tenant_id", "branch_id", "id", "merchant_ref", "payment_ref", "amount_minor", "currency"],
    )
    op.create_foreign_key(
        "fk_receipt_exact_capture",
        "payment_receipt",
        "payment_attempt",
        [
            "tenant_id",
            "branch_id",
            "payment_id",
            "merchant_ref",
            "payment_ref",
            "amount_minor",
            "currency",
        ],
        ["tenant_id", "branch_id", "id", "merchant_ref", "payment_ref", "amount_minor", "currency"],
    )
    op.create_foreign_key(
        "fk_review_assignee",
        "payment_review",
        "memberships",
        ["tenant_id", "assigned_to"],
        ["tenant_id", "id"],
    )
    op.create_check_constraint(
        "ck_inbox_result", "payment_inbox", "result IN ('received','applied','ignored','review')"
    )


def downgrade():
    op.drop_constraint("ck_inbox_result", "payment_inbox", type_="check")
    op.drop_constraint("fk_review_assignee", "payment_review", type_="foreignkey")
    op.drop_constraint("fk_receipt_exact_capture", "payment_receipt", type_="foreignkey")
    op.drop_constraint("uq_payment_receipt_snapshot", "payment_attempt", type_="unique")
