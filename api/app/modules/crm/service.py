"""Authoritative estimates and transactional, idempotent request creation."""

import hashlib
import json
import re
from datetime import UTC, date, datetime
from typing import Literal
from uuid import UUID, uuid4
from zoneinfo import ZoneInfo

from fastapi import HTTPException
from pydantic import BaseModel, ConfigDict, Field, field_validator
from sqlalchemy import and_, insert, select, text
from sqlalchemy.orm import Session

from app.modules.catalogue.models import (
    branch_offer,
    form_revision,
    modifier,
    offer_revision,
    variant,
)
from app.modules.catalogue.service import list_offers, visible_at
from app.modules.crm.hours import business_due
from app.modules.crm.models import (
    crm_outbox,
    customer_request,
    lead,
    lead_activity,
    marketing_consent,
)
from app.modules.crm.site import PublicScope
from app.modules.identity.scope import Scope


class StrictModel(BaseModel):
    model_config = ConfigDict(extra="forbid")


class Selection(StrictModel):
    offer_revision: UUID
    form_revision: UUID
    variant_id: UUID | None = None
    modifier_ids: list[UUID] = Field(default_factory=list, max_length=20)

    @field_validator("modifier_ids")
    @classmethod
    def unique_modifiers(cls, values):
        if len(set(values)) != len(values):
            raise ValueError("Duplicate modifier")
        return sorted(values)


class Contact(StrictModel):
    email: str = Field(max_length=254)

    @field_validator("email")
    @classmethod
    def synthetic_email(cls, value):
        value = value.strip()
        # This installation intentionally accepts reserved synthetic addresses only.
        if not re.fullmatch(r"[A-Za-z0-9._+%-]{1,64}@example\.(com|org|net)", value, re.I):
            raise ValueError("Use a synthetic example.com/org/net address")
        local, domain = value.rsplit("@", 1)
        return local + "@" + domain.lower()


class Answers(StrictModel):
    preferred_date: date | None = None


class RequestBody(Selection):
    contact: Contact
    answers: Answers = Field(default_factory=Answers)
    marketing_opt_in: bool = False


class Estimate(StrictModel):
    offer_revision: UUID
    form_revision: UUID
    price_minor: int | None
    duration_minutes: int
    currency: Literal["INR"] = "INR"
    tax_treatment: str


class Receipt(StrictModel):
    reference: UUID
    status: Literal["requested"] = "requested"
    due_at: datetime


def bounded_children(db, table, scope, revision_id, *, enabled=False):
    stmt = select(table).where(
        table.c.tenant_id == scope.tenant_id, table.c.revision_id == revision_id
    )
    if enabled:
        stmt = stmt.where(table.c.enabled.is_(True))
    rows = db.execute(stmt.order_by(table.c.id).limit(101)).mappings().all()
    if len(rows) > 100:
        raise HTTPException(409, "Catalogue configuration exceeds demo limit")
    return rows


def catalogue_projection(db, scope, now):
    result = []
    for item in list_offers(db, scope, now, limit=100):
        forms = bounded_children(db, form_revision, scope, item.revision_id)
        if not forms:
            continue
        form = max(forms, key=lambda r: r["version"])
        if not supported_form(form["fields"]):
            continue
        data = item.model_dump()
        data["form_revision"] = form["id"]
        for key, table in (("variants", variant), ("modifiers", modifier)):
            data[key] = [
                {k: r[k] for k in ("id", "label", "price_delta_minor", "duration_delta_minutes")}
                for r in bounded_children(db, table, scope, item.revision_id, enabled=True)
            ]
        result.append(data)
    return result


def supported_form(fields):
    # First demo contract supports only the optional preferred_date field.
    return fields == [{"key": "preferred_date", "type": "date", "required": False}]


def estimate(db: Session, scope, payload: Selection, now: datetime):
    revision = db.execute(
        select(
            offer_revision,
            branch_offer.c.enabled,
            branch_offer.c.active_from,
            branch_offer.c.active_until,
        )
        .join(
            branch_offer,
            and_(
                branch_offer.c.tenant_id == offer_revision.c.tenant_id,
                branch_offer.c.offer_id == offer_revision.c.offer_id,
                branch_offer.c.revision_id == offer_revision.c.id,
            ),
        )
        .where(
            branch_offer.c.tenant_id == scope.tenant_id,
            branch_offer.c.branch_id == scope.branch_id,
            offer_revision.c.id == payload.offer_revision,
        )
    ).one_or_none()
    if revision is None or not visible_at(revision, now):
        raise HTTPException(409, "Offer changed or is unavailable")
    forms = bounded_children(db, form_revision, scope, revision.id)
    if not forms:
        raise HTTPException(409, "Form changed")
    form = max(forms, key=lambda r: r["version"])
    if form["id"] != payload.form_revision or not supported_form(form["fields"]):
        raise HTTPException(409, "Form changed")
    chosen = []
    for table, ids in (
        (variant, [payload.variant_id] if payload.variant_id else []),
        (modifier, payload.modifier_ids),
    ):
        available = {
            r["id"]: r for r in bounded_children(db, table, scope, revision.id, enabled=True)
        }
        if any(i not in available for i in ids):
            raise HTTPException(409, "Selected option unavailable")
        chosen.extend(available[i] for i in ids)
    price = revision.price_minor
    if price is not None:
        price += sum(c["price_delta_minor"] for c in chosen)
    duration = revision.duration_minutes + sum(c["duration_delta_minutes"] for c in chosen)
    if (price is not None and price > 2**53 - 1) or duration > 2**31 - 1:
        raise HTTPException(409, "Catalogue total exceeds demo limit")
    return revision.offer_id, Estimate(
        offer_revision=revision.id,
        form_revision=form["id"],
        price_minor=price,
        duration_minutes=duration,
        tax_treatment=revision.tax_treatment,
    )


def hash_text(value: str) -> str:
    return hashlib.sha256(value.encode()).hexdigest()


def payload_digest(payload: RequestBody, source: str):
    return hash_text(json.dumps([source, payload.model_dump(mode="json")], sort_keys=True))


def due_time(now: datetime) -> datetime:
    return business_due(now)


def create_request(
    db: Session,
    scope: Scope | PublicScope,
    payload: RequestBody,
    key: str,
    *,
    source: Literal["web", "csv"] = "web",
) -> Receipt:
    """Caller owns transaction; key lock serializes retries, unique constraint backs it."""
    key_hash = hash_text(key)
    digest = payload_digest(payload, source)
    db.execute(text("SELECT set_config('app.retry_hash', :h, true)"), {"h": key_hash})
    db.execute(
        text("SELECT pg_advisory_xact_lock(hashtextextended(:key, 0))"),
        {"key": f"{scope.tenant_id}:{scope.branch_id}:{key_hash}"},
    )
    existing = db.execute(
        select(
            customer_request.c.payload_hash, customer_request.c.reference, customer_request.c.due_at
        ).where(
            customer_request.c.tenant_id == scope.tenant_id,
            customer_request.c.branch_id == scope.branch_id,
            customer_request.c.idempotency_hash == key_hash,
        )
    ).one_or_none()
    if existing:
        if existing.payload_hash != digest:
            raise HTTPException(409, "Idempotency key was used for different data")
        return Receipt(reference=existing.reference, due_at=existing.due_at)
    now = datetime.now(UTC)
    if (
        payload.answers.preferred_date
        and payload.answers.preferred_date < now.astimezone(ZoneInfo("Asia/Kolkata")).date()
    ):
        raise HTTPException(422, "Preferred date is in the past")
    offer_id, quote = estimate(db, scope, payload, now)
    request_id, lead_id, reference = uuid4(), uuid4(), uuid4()
    scope_values = {"tenant_id": scope.tenant_id, "branch_id": scope.branch_id}
    due = due_time(now)
    db.execute(
        insert(customer_request).values(
            **scope_values,
            id=request_id,
            offer_id=offer_id,
            offer_revision_id=payload.offer_revision,
            form_revision_id=payload.form_revision,
            reference=reference,
            idempotency_hash=key_hash,
            payload_hash=digest,
            email=payload.contact.email,
            answers=payload.answers.model_dump(mode="json"),
            selection=payload.model_dump(mode="json", include={"variant_id", "modifier_ids"}),
            price_minor=quote.price_minor,
            duration_minutes=quote.duration_minutes,
            source=source,
            due_at=due,
        )
    )
    db.execute(
        insert(marketing_consent).values(
            **scope_values,
            id=uuid4(),
            request_id=request_id,
            opt_in=payload.marketing_opt_in,
        )
    )
    db.execute(
        insert(lead).values(
            **scope_values,
            id=lead_id,
            request_id=request_id,
            status="new",
            version=1,
            due_at=due,
        )
    )
    db.execute(
        insert(lead_activity).values(
            **scope_values,
            id=uuid4(),
            lead_id=lead_id,
            kind="created",
            detail=source,
            actor_membership_id=getattr(scope, "membership_id", None),
        )
    )
    db.execute(
        insert(crm_outbox).values(
            **scope_values,
            id=uuid4(),
            lead_id=lead_id,
            event_type="lead.created",
        )
    )
    return Receipt(reference=reference, due_at=due)
