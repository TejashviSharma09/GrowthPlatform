"""Read-only catalogue projection; no public identity or checkout yet."""

from datetime import datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel
from sqlalchemy import and_, select
from sqlalchemy.orm import Session

from app.modules.catalogue.models import branch_offer, offer, offer_revision
from app.modules.identity.scope import Scope


class OfferView(BaseModel):
    slug: str
    revision_id: UUID
    version: int
    name: str
    currency: str
    price_minor: int | None
    tax_treatment: str
    duration_minutes: int
    availability_mode: Literal["fixed", "enquiry"]
    status: Literal["available", "unavailable"]
    price_label: str


def visible_at(row, now: datetime) -> bool:
    return bool(
        row.enabled
        and row.published_at is not None
        and row.published_at <= now
        and row.active_from <= now
        and (row.active_until is None or now < row.active_until)
    )


def list_offers(
    db: Session,
    scope: Scope,
    now: datetime,
    *,
    slug: str | None = None,
    offset: int = 0,
    limit: int = 50,
) -> list[OfferView]:
    statement = (
        select(
            offer.c.slug,
            offer_revision.c.id.label("revision_id"),
            offer_revision.c.version,
            offer_revision.c.name,
            offer_revision.c.currency,
            offer_revision.c.price_minor,
            offer_revision.c.tax_treatment,
            offer_revision.c.duration_minutes,
            offer_revision.c.availability_mode,
            offer_revision.c.published_at,
            branch_offer.c.enabled,
            branch_offer.c.active_from,
            branch_offer.c.active_until,
        )
        .select_from(
            branch_offer.join(
                offer,
                and_(
                    offer.c.tenant_id == branch_offer.c.tenant_id,
                    offer.c.id == branch_offer.c.offer_id,
                ),
            ).join(
                offer_revision,
                and_(
                    offer_revision.c.tenant_id == branch_offer.c.tenant_id,
                    offer_revision.c.offer_id == branch_offer.c.offer_id,
                    offer_revision.c.id == branch_offer.c.revision_id,
                ),
            )
        )
        .where(
            branch_offer.c.tenant_id == scope.tenant_id,
            branch_offer.c.branch_id == scope.branch_id,
            offer_revision.c.published_at.is_not(None),
            offer_revision.c.published_at <= now,
        )
        .order_by(offer.c.slug)
    )
    if slug is not None:
        statement = statement.where(offer.c.slug == slug)
    else:
        statement = (
            statement.where(
                branch_offer.c.enabled.is_(True),
                branch_offer.c.active_from <= now,
                (branch_offer.c.active_until.is_(None) | (branch_offer.c.active_until > now)),
            )
            .offset(offset)
            .limit(limit)
        )
    result = []
    for row in db.execute(statement):
        data = dict(row._mapping)
        data["status"] = "available" if visible_at(row, now) else "unavailable"
        if data["status"] == "unavailable":
            data["price_minor"] = None
        price = data["price_minor"]
        if data["status"] == "unavailable":
            data["price_label"] = "Unavailable"
        elif price is None:
            data["price_label"] = "Request an estimate"
        else:
            data["price_label"] = f"INR {price // 100}.{price % 100:02d}"
        result.append(OfferView.model_validate(data))
    return result
