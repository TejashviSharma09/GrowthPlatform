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

campaign = branch_record(
    "social_campaign",
    Column("operation_key", Uuid, nullable=False),
    Column("payload_hash", String(64), nullable=False),
    Column("offer_id", Uuid, nullable=False),
    Column("account_id", String(85), nullable=False),
    Column("platform", String(12), nullable=False),
    Column("format", String(12), nullable=False),
    Column("caption", String(500), nullable=False),
    Column("asset_ref", String(85), nullable=False),
    Column("rights_ref", String(85), nullable=False),
    Column("language", String(12), nullable=False),
    Column("site", String(50), nullable=False),
    Column("keyword", String(30), nullable=False),
    Column("scheduled_at", DateTime(timezone=True), nullable=False),
    Column("expires_at", DateTime(timezone=True), nullable=False),
    Column("state", String(20), nullable=False),
    Column("post_ref", String(85)),
    ForeignKeyConstraint(
        ["tenant_id", "branch_id", "offer_id"],
        ["branch_offer.tenant_id", "branch_offer.branch_id", "branch_offer.offer_id"],
        name="fk_social_branch_offer",
    ),
    UniqueConstraint("tenant_id", "branch_id", "operation_key", name="uq_social_operation"),
    UniqueConstraint("account_id", "post_ref", name="uq_social_post"),
    CheckConstraint("platform IN ('instagram','facebook')", name="ck_social_platform"),
    CheckConstraint("format IN ('photo','reel','story','live')", name="ck_social_format"),
    CheckConstraint("state IN ('draft','approved','simulated','manual')", name="ck_social_state"),
    CheckConstraint("scheduled_at < expires_at", name="ck_social_window"),
    CheckConstraint("(state = 'simulated') = (post_ref IS NOT NULL)", name="ck_social_post"),
)

comment = branch_record(
    "social_comment",
    Column("campaign_id", Uuid, nullable=False),
    Column("comment_ref", String(85), nullable=False),
    Column("action", String(30), nullable=False),
    Column("last_reply_at", DateTime(timezone=True)),
    scoped_fk("campaign_id", "social_campaign", "fk_social_comment_campaign"),
    UniqueConstraint("campaign_id", "comment_ref", name="uq_social_comment"),
    CheckConstraint(
        "action IN ('private_reply_preview','manual','ignored')", name="ck_social_action"
    ),
)

event_log = branch_record(
    "social_event",
    Column("campaign_id", Uuid, nullable=False),
    Column("event_ref", String(85), nullable=False),
    Column("payload_hash", String(64), nullable=False),
    Column("action", String(30), nullable=False),
    scoped_fk("campaign_id", "social_campaign", "fk_social_event_campaign"),
    UniqueConstraint("campaign_id", "event_ref", name="uq_social_event"),
)

metric = branch_record(
    "social_metric",
    Column("campaign_id", Uuid, nullable=False),
    Column("evidence_ref", String(85), nullable=False),
    Column("kind", String(20), nullable=False),
    Column("value", Integer, nullable=False),
    scoped_fk("campaign_id", "social_campaign", "fk_social_metric_campaign"),
    UniqueConstraint("campaign_id", "kind", "evidence_ref", name="uq_social_metric_event"),
    CheckConstraint(
        "kind IN ('visit','qualified_lead','completed_sale','ad_spend_minor')",
        name="ck_social_metric_kind",
    ),
    CheckConstraint(
        "value > 0 AND (kind = 'ad_spend_minor' OR value = 1)", name="ck_social_metric_value"
    ),
)
