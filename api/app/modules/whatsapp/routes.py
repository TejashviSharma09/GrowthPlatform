"""WhatsApp-shaped local rehearsal, no Meta network or credentials."""

import hashlib
import re
from typing import Annotated
from uuid import UUID, uuid4

from fastapi import APIRouter, Depends, Header, HTTPException, Request
from pydantic import AwareDatetime, Field, ValidationError
from sqlalchemy import select, text
from sqlalchemy.dialects.postgresql import insert as pg_insert

from app.modules.bookings.models import reservation
from app.modules.bookings.service import scoped_values
from app.modules.channels.adapter import InboundEvent, Ref
from app.modules.channels.dispatch import scoped_row, tenant_lock
from app.modules.channels.routes import adapter, receive
from app.modules.crm.routes import own_scope
from app.modules.crm.service import StrictModel
from app.modules.identity.auth import Db
from app.modules.quotes.routes import manager_scope
from app.modules.whatsapp.models import setup

router = APIRouter(prefix="/v1/whatsapp/preview", tags=["whatsapp-preview"])
Account = Annotated[str, Field(pattern=r"^demo-wa-[A-Za-z0-9_-]{1,72}$")]
FLAGS = (
    "ownership",
    "number_registered",
    "permissions",
    "subscribed",
    "webhook_verified",
    "templates_reviewed",
    "billing_owner",
    "escalation",
    "test_opt_in",
)


class Setup(StrictModel):
    account_id: Account
    ownership: bool
    number_registered: bool
    permissions: bool
    subscribed: bool
    webhook_verified: bool
    templates_reviewed: bool
    billing_owner: bool
    escalation: bool
    test_opt_in: bool
    evidence: Ref


class WhatsAppEvent(StrictModel):
    account_id: Account
    event_id: Ref
    conversation_ref: Ref
    occurred_at: AwareDatetime
    # Never persisted. Only synthetic rehearsal phrases, not real customer messages.
    message: str = Field(min_length=1, max_length=300)


def classify(message):
    value = " ".join(re.sub(r"[^\w ]", " ", message.casefold()).split())
    if re.search(
        r"\b(stop|unsubscribe|opt out|do not contact|don t contact|no more messages|remove me|"
        r"stop messaging|do not message|don t message|don t send|do not send)\b",
        value,
    ):
        return "opt_out"
    if value in {
        "hello",
        "hi",
        "hours",
        "opening hours",
        "appointment options",
        "book appointment",
    }:
        return "enquiry"
    # Unknown prices, disputes, natural-language requests, languages beyond the
    # tiny allowlist and uncertain cases go to a human, never automatic reply.
    return "human_requested"


def readiness(row):
    pending = [flag for flag in FLAGS if not row[flag]]
    return {"ready_for_preview": not pending, "pending": pending, "live_enabled": False}


@router.put("/setup")
def configure(tenant: UUID, branch: UUID, payload: Setup, request: Request, db: Db):
    with db.begin():
        scope = manager_scope(db, request, tenant, branch, write=True)
        if scope.role != "owner":
            raise HTTPException(403, "Owner approval required")
        tenant_lock(db, scope)
        active = db.execute(
            text("SELECT public.resolve_preview_channel(:account)"), {"account": payload.account_id}
        ).scalar_one()
        if active is None:
            raise HTTPException(404, "Connection not found")
        values = payload.model_dump(exclude={"account_id"})
        db.execute(
            pg_insert(setup)
            .values(id=uuid4(), **scoped_values(scope), account_id=payload.account_id, **values)
            .on_conflict_do_update(
                index_elements=[setup.c.tenant_id, setup.c.branch_id, setup.c.account_id],
                set_=values,
            )
        )
        return readiness(values)


@router.get("/setup")
def status(tenant: UUID, branch: UUID, account: Account, request: Request, db: Db):
    with db.begin():
        scope = manager_scope(db, request, tenant, branch)
        row = (
            db.execute(select(setup).where(own_scope(setup, scope), setup.c.account_id == account))
            .mappings()
            .one_or_none()
        )
        return readiness(row or dict.fromkeys(FLAGS, False))


async def verified_whatsapp(
    request: Request, signature: Annotated[str, Header(alias="X-Channel-Signature", max_length=64)]
):
    # Same signed preview contract, distinct account namespace; no public Meta webhook.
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
        parsed = WhatsAppEvent.model_validate_json(body)
        normalized = InboundEvent(
            **parsed.model_dump(exclude={"message"}), kind=classify(parsed.message)
        )
    except ValidationError:
        raise HTTPException(422, "Invalid event") from None
    # Opt-outs are accepted even when a setup checklist is incomplete. Generic
    # inbound is staff-only; readiness does not authorize outbound delivery.
    return normalized, hashlib.sha256(body).hexdigest()


@router.post("/events")
def event(
    tenant: UUID,
    branch: UUID,
    request: Request,
    db: Db,
    verified: Annotated[tuple[InboundEvent, str], Depends(verified_whatsapp)],
):
    return receive(tenant, branch, request, db, verified)


def appointment_copy(state):
    if state == "confirmed":
        return "Your appointment is confirmed. Speak to staff if you need to make a change."
    if state in {"requested", "held"}:
        return "Your appointment request is awaiting confirmation. Speak to staff for help."
    return "Please speak to staff about this appointment."


@router.get("/appointments/{ident}/draft")
def appointment(tenant: UUID, branch: UUID, ident: UUID, request: Request, db: Db):
    with db.begin():
        scope = manager_scope(db, request, tenant, branch)
        row = scoped_row(db, scope, reservation, ident)
        return {
            "draft": appointment_copy(row["status"]),
            "booking_status": row["status"],
            "choices": ["speak_to_staff", "request_change"],
            "sent": False,
        }
