"""Campaign planning, signed comment rehearsal and evidence-based attribution."""

import hashlib
from datetime import UTC, datetime, timedelta
from typing import Annotated, Literal
from uuid import UUID, uuid4

from fastapi import APIRouter, Depends, Header, HTTPException, Query, Request
from pydantic import AwareDatetime, Field, ValidationError, model_validator
from sqlalchemy import func, insert, select, text, update

from app.core.settings import get_settings
from app.modules.bookings.service import scoped_values
from app.modules.catalogue.models import branch_offer, offer_revision
from app.modules.channels.adapter import Ref
from app.modules.channels.dispatch import scoped_row, tenant_lock
from app.modules.channels.routes import adapter
from app.modules.crm.routes import own_scope
from app.modules.crm.service import StrictModel
from app.modules.identity.auth import Db
from app.modules.quotes.routes import manager_scope
from app.modules.social.models import campaign, comment, event_log, metric

router = APIRouter(prefix="/v1/social/preview", tags=["social-preview"])


class Campaign(StrictModel):
    operation_key: UUID
    offer_id: UUID
    account_id: Ref
    platform: Literal["instagram", "facebook"]
    format: Literal["photo", "reel", "story", "live"]
    caption: str = Field(min_length=1, max_length=500)
    asset_ref: Ref
    rights_ref: Ref
    language: Literal["en", "hi"]
    site: str = Field(pattern=r"^[a-z0-9-]{1,50}$")
    keyword: str = Field(pattern=r"^[A-Z0-9]{1,30}$")
    scheduled_at: AwareDatetime
    expires_at: AwareDatetime

    @model_validator(mode="after")
    def valid_schedule(self):
        prefix = "demo-ig-" if self.platform == "instagram" else "demo-fb-"
        if not self.account_id.startswith(prefix) or self.scheduled_at >= self.expires_at:
            raise ValueError("Invalid campaign account or interval")
        return self


class SocialEvent(StrictModel):
    account_id: Ref
    post_ref: Ref
    comment_ref: Ref
    event_ref: Ref
    occurred_at: AwareDatetime
    kind: Literal["comment", "customer_reply", "live_comment"]
    keyword: str = Field(pattern=r"^[A-Z0-9]{1,30}$")


class Metric(StrictModel):
    evidence_ref: Ref
    kind: Literal["visit", "qualified_lead", "completed_sale", "ad_spend_minor"]
    value: int = Field(strict=True, ge=1, le=100_000_000)

    @model_validator(mode="after")
    def unit_count(self):
        if self.kind != "ad_spend_minor" and self.value != 1:
            raise ValueError("One evidence event equals one count")
        return self


def connection(db, account):
    return db.execute(
        text("SELECT public.resolve_preview_channel(:account)"), {"account": account}
    ).scalar_one()


def validate_offer(db, scope, row):
    # Explicit active assignment; approved offer publication must already exist.
    now = datetime.now(UTC)
    query = (
        select(branch_offer.c.offer_id)
        .join(
            offer_revision,
            (branch_offer.c.tenant_id == offer_revision.c.tenant_id)
            & (branch_offer.c.revision_id == offer_revision.c.id),
        )
        .where(
            branch_offer.c.tenant_id == scope.tenant_id,
            branch_offer.c.branch_id == scope.branch_id,
            branch_offer.c.offer_id == row["offer_id"],
            branch_offer.c.enabled.is_(True),
            branch_offer.c.active_from <= now,
            (branch_offer.c.active_until.is_(None) | (branch_offer.c.active_until > now)),
            offer_revision.c.published_at <= now,
        )
    )
    if db.execute(query).first() is None:
        raise HTTPException(409, "Enabled branch offer required")
    site = get_settings().demo_sites.get(row["site"])
    if not site or (site.tenant_id, site.branch_id) != (scope.tenant_id, scope.branch_id):
        raise HTTPException(409, "Registered demo landing page required")
    if connection(db, row["account_id"]) is None:
        raise HTTPException(404, "Connection not found")


@router.post("/campaigns", status_code=201)
def create(tenant: UUID, branch: UUID, payload: Campaign, request: Request, db: Db):
    with db.begin():
        scope = manager_scope(db, request, tenant, branch, write=True)
        tenant_lock(db, scope)
        digest = hashlib.sha256(payload.model_dump_json().encode()).hexdigest()
        old = (
            db.execute(
                select(campaign).where(
                    own_scope(campaign, scope), campaign.c.operation_key == payload.operation_key
                )
            )
            .mappings()
            .one_or_none()
        )
        if old:
            if old["payload_hash"] != digest:
                raise HTTPException(409, "Operation key reused")
            return dict(old)
        values = payload.model_dump()
        validate_offer(db, scope, values)
        return dict(
            db.execute(
                insert(campaign)
                .values(
                    id=uuid4(),
                    **scoped_values(scope),
                    **values,
                    payload_hash=digest,
                    state="draft",
                )
                .returning(campaign)
            )
            .mappings()
            .one()
        )


@router.post("/campaigns/{ident}/approve")
def approve(tenant: UUID, branch: UUID, ident: UUID, request: Request, db: Db):
    with db.begin():
        scope = manager_scope(db, request, tenant, branch, write=True)
        if scope.role != "owner":
            raise HTTPException(403, "Owner approval required")
        tenant_lock(db, scope)
        row = scoped_row(db, scope, campaign, ident)
        if row["state"] != "draft" or row["expires_at"] <= datetime.now(UTC):
            raise HTTPException(409, "Unexpired draft required")
        validate_offer(db, scope, row)
        db.execute(
            update(campaign)
            .where(own_scope(campaign, scope), campaign.c.id == ident)
            .values(state="approved")
        )
        return {"state": "approved"}


@router.post("/campaigns/{ident}/publish-preview")
def publish(tenant: UUID, branch: UUID, ident: UUID, request: Request, db: Db):
    adapter()  # fake explicitly enabled
    with db.begin():
        scope = manager_scope(db, request, tenant, branch, write=True)
        tenant_lock(db, scope)
        row = scoped_row(db, scope, campaign, ident)
        if row["state"] in {"simulated", "manual"}:
            return {"state": row["state"], "post_ref": row["post_ref"]}
        now = datetime.now(UTC)
        if row["state"] != "approved" or not row["scheduled_at"] <= now < row["expires_at"]:
            raise HTTPException(409, "Approved due campaign required")
        validate_offer(db, scope, row)
        state = "simulated" if row["format"] == "photo" else "manual"
        post = f"demo-post-{ident.hex}" if state == "simulated" else None
        db.execute(
            update(campaign)
            .where(own_scope(campaign, scope), campaign.c.id == ident)
            .values(state=state, post_ref=post)
        )
        return {"state": state, "post_ref": post}


def comment_action(platform, kind, match, occurred, now):
    if occurred > now or not match:
        return "ignored"
    if platform != "instagram" or kind != "comment":
        return "manual"
    return "private_reply_preview" if now - occurred < timedelta(days=7) else "manual"


def followup_open(last_reply, now):
    return last_reply is not None and timedelta(0) <= now - last_reply < timedelta(hours=24)


async def verified(
    request: Request, signature: Annotated[str, Header(alias="X-Channel-Signature", max_length=64)]
):
    preview = adapter()
    raw = bytearray()
    async for part in request.stream():
        if len(raw) + len(part) > 4096:
            raise HTTPException(413, "Event too large")
        raw.extend(part)
    body = bytes(raw)
    if not preview.verify_inbound(body, signature):
        raise HTTPException(403, "Invalid signature")
    try:
        return SocialEvent.model_validate_json(body), hashlib.sha256(body).hexdigest()
    except ValidationError:
        raise HTTPException(422, "Invalid event") from None


@router.post("/campaigns/{ident}/events")
def ingest(
    tenant: UUID,
    branch: UUID,
    ident: UUID,
    request: Request,
    db: Db,
    signed: Annotated[tuple[SocialEvent, str], Depends(verified)],
):
    event, digest = signed
    with db.begin():
        scope = manager_scope(db, request, tenant, branch, write=True)
        tenant_lock(db, scope)
        row = scoped_row(db, scope, campaign, ident)
        if (
            row["state"] != "simulated"
            or row["post_ref"] != event.post_ref
            or row["account_id"] != event.account_id
            or connection(db, event.account_id) is None
        ):
            raise HTTPException(404, "Active campaign not found")
        old = (
            db.execute(
                select(event_log).where(
                    own_scope(event_log, scope),
                    event_log.c.campaign_id == ident,
                    event_log.c.event_ref == event.event_ref,
                )
            )
            .mappings()
            .one_or_none()
        )
        if old:
            if old["payload_hash"] != digest:
                raise HTTPException(409, "Event ID reused")
            return {"action": old["action"], "replay": True}
        current = (
            db.execute(
                select(comment).where(
                    own_scope(comment, scope),
                    comment.c.campaign_id == ident,
                    comment.c.comment_ref == event.comment_ref,
                )
            )
            .mappings()
            .one_or_none()
        )
        now = datetime.now(UTC)
        if event.occurred_at > now or event.occurred_at < row["scheduled_at"]:
            raise HTTPException(422, "Future event")
        if event.kind == "customer_reply":
            action = "manual"
            if current and current["action"] == "private_reply_preview":
                last = max(current["last_reply_at"] or event.occurred_at, event.occurred_at)
                db.execute(
                    update(comment)
                    .where(own_scope(comment, scope), comment.c.id == current["id"])
                    .values(last_reply_at=last)
                )
                action = (
                    "followup_preview"
                    if followup_open(last, now) and row["expires_at"] > now
                    else "manual"
                )
        elif current:
            action = "duplicate_comment"
        else:
            action = comment_action(
                row["platform"], event.kind, event.keyword == row["keyword"], event.occurred_at, now
            )
            if row["expires_at"] <= now:
                action = "manual"
            db.execute(
                insert(comment).values(
                    id=uuid4(),
                    **scoped_values(scope),
                    campaign_id=ident,
                    comment_ref=event.comment_ref,
                    action=action,
                )
            )
        db.execute(
            insert(event_log).values(
                id=uuid4(),
                **scoped_values(scope),
                campaign_id=ident,
                event_ref=event.event_ref,
                payload_hash=digest,
                action=action,
            )
        )
        return {
            "action": action,
            "replay": False,
            "landing_site": row["site"] if action == "private_reply_preview" else None,
            "sent": False,
        }


@router.post("/campaigns/{ident}/metrics")
def record_metric(
    tenant: UUID, branch: UUID, ident: UUID, payload: Metric, request: Request, db: Db
):
    with db.begin():
        scope = manager_scope(db, request, tenant, branch, write=True)
        tenant_lock(db, scope)
        scoped_row(db, scope, campaign, ident)
        old = (
            db.execute(
                select(metric).where(
                    own_scope(metric, scope),
                    metric.c.campaign_id == ident,
                    metric.c.kind == payload.kind,
                    metric.c.evidence_ref == payload.evidence_ref,
                )
            )
            .mappings()
            .one_or_none()
        )
        if old and old["value"] != payload.value:
            raise HTTPException(409, "Evidence reused")
        if not old:
            db.execute(
                insert(metric).values(
                    id=uuid4(), **scoped_values(scope), campaign_id=ident, **payload.model_dump()
                )
            )
        return {"recorded": True, "replay": old is not None}


@router.get("/campaigns")
def plans(
    tenant: UUID,
    branch: UUID,
    request: Request,
    db: Db,
    limit: Annotated[int, Query(ge=1, le=100)] = 50,
):
    with db.begin():
        scope = manager_scope(db, request, tenant, branch)
        return [
            dict(row)
            for row in db.execute(
                select(campaign)
                .where(own_scope(campaign, scope))
                .order_by(campaign.c.scheduled_at, campaign.c.id)
                .limit(limit)
            ).mappings()
        ]


@router.get("/campaigns/{ident}/metrics")
def metrics(tenant: UUID, branch: UUID, ident: UUID, request: Request, db: Db):
    with db.begin():
        scope = manager_scope(db, request, tenant, branch)
        scoped_row(db, scope, campaign, ident)
        return dict(
            db.execute(
                select(metric.c.kind, func.sum(metric.c.value))
                .where(
                    own_scope(metric, scope),
                    metric.c.campaign_id == ident,
                )
                .group_by(metric.c.kind)
            ).all()
        )
