from sqlalchemy import Boolean, Column, String, UniqueConstraint

from app.modules.crm.models import branch_record

setup = branch_record(
    "whatsapp_preview_setup",
    Column("account_id", String(85), nullable=False),
    Column("ownership", Boolean, nullable=False),
    Column("number_registered", Boolean, nullable=False),
    Column("permissions", Boolean, nullable=False),
    Column("subscribed", Boolean, nullable=False),
    Column("webhook_verified", Boolean, nullable=False),
    Column("templates_reviewed", Boolean, nullable=False),
    Column("billing_owner", Boolean, nullable=False),
    Column("escalation", Boolean, nullable=False),
    Column("test_opt_in", Boolean, nullable=False),
    Column("evidence", String(85), nullable=False),
    UniqueConstraint("tenant_id", "branch_id", "account_id", name="uq_whatsapp_setup_account"),
)
