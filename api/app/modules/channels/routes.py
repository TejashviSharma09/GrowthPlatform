"""Authenticated synthetic callback. No public webhook or outbound delivery."""

import hashlib
from datetime import UTC, datetime, timedelta
from typing import Annotated
from uuid import UUID, uuid4

from fastapi import APIRouter, Depends, Header, HTTPException, Query, Request
from pydantic import ValidationError
from sqlalchemy import insert, select, text, update

from app.core.settings import get_settings
from app.modules.bookings.service import scoped_values, series_lock
from app.modules.channels.adapter import InboundEvent, PreviewAdapter
from app.modules.channels.dispatch import suppress_pending
from app.modules.channels.models import conversation, inbox, outbox
from app.modules.crm.routes import own_scope
from app.modules.identity.auth import Db
from app.modules.quotes.routes import manager_scope

router = APIRouter(prefix="/v1/channels", tags=["channel-preview"])


def adapter():
    settings = get_settings()
    if settings.outbound_mode != "fake" or settings.fake_channel_secret is None:
        raise HTTPException(503, "Channel preview disabled")
    return PreviewAdapter(settings.fake_channel_secret.get_secret_value())


async def verified_event(
    request: Request,
    signature: Annotated[str, Header(alias="X-Channel-Signature", max_length=64)],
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
        return preview.normalise_event(body), hashlib.sha256(body).hexdigest()
    except ValidationError:
        raise HTTPException(422, "Invalid event") from None


@router.post("/preview/events")
def receive(
    tenant: UUID,
    branch: UUID,
    request: Request,
    db: Db,
    verified: Annotated[tuple[InboundEvent, str], Depends(verified_event)],
):
    event, payload_hash = verified
    with db.begin():
        scope = manager_scope(db, request, tenant, branch, write=True)
        connection = db.execute(
            text("SELECT public.resolve_preview_channel(:account)"),
            {"account": event.account_id},
        ).scalar_one()
        if connection is None:
            raise HTTPException(404, "Connection not found")
        # Serialise all events per registered account, including distinct conversations.
        series_lock(db, scope, f"channel:{connection}")
        previous = (
            db.execute(
                select(inbox).where(
                    own_scope(inbox, scope),
                    inbox.c.connection_id == connection,
                    inbox.c.provider_event_id == event.event_id,
                )
            )
            .mappings()
            .one_or_none()
        )
        if previous:
            if previous["payload_hash"] != payload_hash:
                raise HTTPException(409, "Event ID reused")
            return {"id": previous["id"], "replay": True, "status": "received"}
        if event.occurred_at > datetime.now(UTC) + timedelta(minutes=1):
            raise HTTPException(422, "Invalid event time")
        current = (
            db.execute(
                select(conversation).where(
                    own_scope(conversation, scope),
                    conversation.c.connection_id == connection,
                    conversation.c.conversation_ref == event.conversation_ref,
                )
            )
            .mappings()
            .one_or_none()
        )
        last = current["last_inbound_at"] if current else None
        last = max(last, event.occurred_at) if last else event.occurred_at
        values = {
            "last_inbound_at": last,
            "opted_out": bool(current and current["opted_out"]) or event.kind == "opt_out",
            "human_takeover": bool(current and current["human_takeover"])
            or event.kind in {"opt_out", "human_requested"},
        }
        if current is None:
            conversation_id = uuid4()
            db.execute(
                insert(conversation).values(
                    id=conversation_id,
                    **scoped_values(scope),
                    connection_id=connection,
                    conversation_ref=event.conversation_ref,
                    assigned_to=scope.membership_id,
                    **values,
                )
            )
        else:
            conversation_id = current["id"]
            db.execute(
                update(conversation)
                .where(own_scope(conversation, scope), conversation.c.id == conversation_id)
                .values(**values)
            )
        if event.kind in {"opt_out", "human_requested"}:
            suppress_pending(
                db,
                scope,
                conversation_id,
                "opted_out" if event.kind == "opt_out" else "human_takeover",
            )
        event_id = uuid4()
        db.execute(
            insert(inbox).values(
                id=event_id,
                **scoped_values(scope),
                connection_id=connection,
                conversation_id=conversation_id,
                account_id=event.account_id,
                provider_event_id=event.event_id,
                event_at=event.occurred_at,
                payload_hash=payload_hash,
                kind=event.kind,
                delivery_status="received",
            )
        )
        draft = {
            "enquiry": "staff_review",
            "opt_out": "opt_out_recorded",
            "human_requested": "human_requested",
        }[event.kind]
        db.execute(
            insert(outbox).values(
                id=uuid4(),
                **scoped_values(scope),
                inbox_id=event_id,
                conversation_id=conversation_id,
                draft_code=draft,
                status="manual_review",
            )
        )
        return {"id": event_id, "replay": False, "status": "received"}


@router.get("/preview/queue")
def queue(
    tenant: UUID,
    branch: UUID,
    request: Request,
    db: Db,
    limit: Annotated[int, Query(ge=1, le=100)] = 50,
    offset: Annotated[int, Query(ge=0, le=10000)] = 0,
):
    # The manual queue remains accessible when the preview gateway is paused.
    with db.begin():
        scope = manager_scope(db, request, tenant, branch)
        rows = db.execute(
            select(
                outbox.c.id,
                outbox.c.conversation_id,
                outbox.c.draft_code,
                outbox.c.status,
                outbox.c.created_at,
                conversation.c.assigned_to,
                conversation.c.human_takeover,
                conversation.c.opted_out,
            )
            .join(conversation, outbox.c.conversation_id == conversation.c.id)
            .where(own_scope(outbox, scope), own_scope(conversation, scope))
            .order_by(outbox.c.created_at.desc(), outbox.c.id)
            .limit(limit)
            .offset(offset)
        ).mappings()
        return [dict(row) for row in rows]
