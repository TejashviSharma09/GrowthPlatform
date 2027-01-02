"""Short-lived feedback capability and manually approved Google review rehearsal."""

import base64
import binascii
import hashlib
import hmac
import json
import re
from datetime import UTC, datetime
from html import escape
from typing import Annotated
from urllib.parse import parse_qs, urlencode
from uuid import UUID, uuid4

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from fastapi.responses import HTMLResponse
from pydantic import Field
from sqlalchemy import insert, select, text, update
from sqlalchemy.dialects.postgresql import insert as pg_insert

from app.core.settings import get_settings
from app.modules.bookings.models import reservation
from app.modules.bookings.service import scoped_values
from app.modules.channels.adapter import Ref
from app.modules.channels.dispatch import scoped_row, tenant_lock
from app.modules.channels.routes import adapter
from app.modules.crm.routes import own_scope
from app.modules.crm.service import StrictModel
from app.modules.crm.site import resolve_site
from app.modules.feedback.models import feedback, review
from app.modules.identity.auth import Db
from app.modules.quotes.routes import manager_scope

router = APIRouter(prefix="/v1/feedback/preview", tags=["feedback-preview"])
NEUTRAL = "All genuine customers may choose to leave an honest public review, positive or negative."
CATEGORIES = ("service", "waiting", "communication", "other")


def secret():
    settings = get_settings()
    if settings.outbound_mode != "fake" or settings.fake_channel_secret is None:
        raise HTTPException(503, "Feedback preview disabled")
    return settings.fake_channel_secret.get_secret_value()


def issue_token(key, site, booking, now):
    body = json.dumps({"s": site, "b": str(booking), "exp": now + 900}, separators=(",", ":"))
    encoded = base64.urlsafe_b64encode(body.encode()).decode().rstrip("=")
    signature = hmac.new(
        key.encode(), b"growth-feedback-v1\x00" + encoded.encode(), hashlib.sha256
    ).hexdigest()
    return f"{encoded}.{signature}"


def verify_token(key, token, now):
    try:
        encoded, signature = token.split(".")
        if len(token) > 512 or not re.fullmatch(r"[A-Za-z0-9_-]+", encoded):
            raise ValueError
        expected = hmac.new(
            key.encode(), b"growth-feedback-v1\x00" + encoded.encode(), hashlib.sha256
        ).hexdigest()
        if not hmac.compare_digest(expected, signature):
            raise ValueError
        raw = json.loads(base64.urlsafe_b64decode(encoded + "=" * (-len(encoded) % 4)))
        if not (type(raw["exp"]) is int and now < raw["exp"] <= now + 900):
            raise ValueError
        if not re.fullmatch(r"[a-z0-9-]{1,50}", raw["s"]):
            raise ValueError
        return raw["s"], UUID(raw["b"])
    except (ValueError, TypeError, KeyError, binascii.Error, UnicodeError):
        raise HTTPException(404, "Feedback link invalid or expired") from None


def timestamp():
    return int(datetime.now(UTC).timestamp())


@router.post("/reservations/{ident}/link")
def link(tenant: UUID, branch: UUID, ident: UUID, site: str, request: Request, db: Db):
    key = secret()
    with db.begin():
        scope = manager_scope(db, request, tenant, branch, write=True)
        booking = scoped_row(db, scope, reservation, ident)
        config = get_settings().demo_sites.get(site)
        if (
            booking["status"] != "completed"
            or not config
            or (config.tenant_id, config.branch_id) != (scope.tenant_id, scope.branch_id)
        ):
            raise HTTPException(409, "Completed booking and matching demo site required")
        token = issue_token(key, site, ident, timestamp())
    return {"path": "/v1/feedback/preview/form?" + urlencode({"token": token}), "expires_in": 900}


def page(contents):
    return HTMLResponse(
        '<!doctype html><html lang="en"><head><meta charset="utf-8">'
        '<meta name="viewport" content="width=device-width,initial-scale=1">'
        "<title>Private feedback preview</title></head><body><main>"
        + contents
        + "</main></body></html>"
    )


@router.get("/form", response_class=HTMLResponse)
def form(token: Annotated[str, Query(max_length=512)]):
    verify_token(secret(), token, timestamp())
    options = "".join(f'<option value="{value}">{value}</option>' for value in CATEGORIES)
    radios = "".join(
        f'<p><label><input type="radio" name="score" value="{i}" required> {i}</label></p>'
        for i in range(1, 6)
    )
    return page(
        "<h1>Private feedback</h1><p>Demo only. Do not enter personal information.</p>"
        '<form method="post" action="/v1/feedback/preview/form">'
        f'<input type="hidden" name="token" value="{escape(token, quote=True)}">'
        "<fieldset><legend>How was your experience? (1 poor, 5 excellent)</legend>"
        + radios
        + "</fieldset>"
        '<p><label>Category <select name="category">' + options + "</select></label></p>"
        '<button type="submit">Submit private feedback</button></form><p>' + NEUTRAL + "</p>"
    )


async def parse_form(request: Request):
    if request.headers.get("content-type", "").split(";")[0] != "application/x-www-form-urlencoded":
        raise HTTPException(415, "Form required")
    raw = bytearray()
    async for part in request.stream():
        if len(raw) + len(part) > 2048:
            raise HTTPException(413, "Form too large")
        raw.extend(part)
    try:
        values = parse_qs(raw.decode(), strict_parsing=True, max_num_fields=3)
        if set(values) != {"token", "score", "category"} or any(
            len(v) != 1 for v in values.values()
        ):
            raise ValueError
        token, score, category = (values[k][0] for k in ("token", "score", "category"))
        if score not in {"1", "2", "3", "4", "5"} or category not in CATEGORIES:
            raise ValueError
        return token, int(score), category
    except (ValueError, UnicodeError):
        raise HTTPException(422, "Invalid feedback") from None


@router.post("/form", response_class=HTMLResponse)
def submit(db: Db, data: Annotated[tuple[str, int, str], Depends(parse_form)]):
    token, score, category = data
    site, booking = verify_token(secret(), token, timestamp())
    with db.begin():
        scope, _ = resolve_site(db, site)
        db.execute(
            text("SELECT set_config('app.feedback_booking', :booking, true)"),
            {"booking": str(booking)},
        )
        inserted = db.execute(
            pg_insert(feedback)
            .values(
                id=uuid4(),
                **scoped_values(scope),
                reservation_id=booking,
                score=score,
                category=category,
            )
            .on_conflict_do_nothing(index_elements=[feedback.c.reservation_id])
            .returning(feedback.c.id)
        ).scalar_one_or_none()
        if inserted is None:
            old = db.execute(
                select(feedback.c.score, feedback.c.category).where(
                    own_scope(feedback, scope),
                    feedback.c.reservation_id == booking,
                )
            ).one_or_none()
            if old is None or (old.score, old.category) != (score, category):
                raise HTTPException(409, "Feedback already submitted")
    # Identical neutral review option regardless of score, including on replay.
    return page(
        "<h1>Thank you</h1><p>Private feedback received.</p><p>"
        + NEUTRAL
        + "</p><p>Public review link is manual in this preview.</p>"
    )


@router.get("/manager-queue")
def queue(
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
                select(feedback)
                .where(
                    own_scope(feedback, scope),
                    feedback.c.score <= 3,
                    feedback.c.resolved_at.is_(None),
                )
                .order_by(feedback.c.created_at, feedback.c.id)
                .limit(limit)
            ).mappings()
        ]


@router.post("/manager-queue/{ident}/resolve")
def resolve(tenant: UUID, branch: UUID, ident: UUID, request: Request, db: Db):
    with db.begin():
        scope = manager_scope(db, request, tenant, branch, write=True)
        tenant_lock(db, scope)
        row = scoped_row(db, scope, feedback, ident)
        if row["score"] > 3:
            raise HTTPException(409, "Manager escalation not required")
        if row["resolved_at"] is None:
            db.execute(
                update(feedback)
                .where(own_scope(feedback, scope), feedback.c.id == ident)
                .values(resolved_at=datetime.now(UTC))
            )
        return {"resolved": True}


class Review(StrictModel):
    account_id: Annotated[str, Field(pattern=r"^demo-gbp-[A-Za-z0-9_-]{1,70}$")]
    review_ref: Ref
    rating: int = Field(strict=True, ge=1, le=5)


def reply_code(rating):
    return "thanks" if rating >= 4 else "apology"


def reply_text(code):
    return {
        "thanks": "Thank you for taking the time to share your experience.",
        "apology": "Thank you for your feedback. We are sorry your experience fell short. "
        "Please contact our team directly so we can help.",
    }[code]


def active_account(db, account):
    if (
        db.execute(
            text("SELECT public.resolve_preview_channel(:account)"), {"account": account}
        ).scalar_one()
        is None
    ):
        raise HTTPException(404, "Connection not found")


@router.post("/google-reviews", status_code=201)
def ingest_review(tenant: UUID, branch: UUID, payload: Review, request: Request, db: Db):
    adapter()
    with db.begin():
        scope = manager_scope(db, request, tenant, branch, write=True)
        tenant_lock(db, scope)
        active_account(db, payload.account_id)
        old = (
            db.execute(
                select(review).where(
                    own_scope(review, scope),
                    review.c.account_id == payload.account_id,
                    review.c.review_ref == payload.review_ref,
                )
            )
            .mappings()
            .one_or_none()
        )
        if old:
            if old["rating"] != payload.rating:
                raise HTTPException(409, "Changed review requires manual reconciliation")
            return {"id": old["id"], "draft": reply_text(old["reply_code"]), "state": old["state"]}
        ident = uuid4()
        code = reply_code(payload.rating)
        db.execute(
            insert(review).values(
                id=ident,
                **scoped_values(scope),
                **payload.model_dump(),
                reply_code=code,
                state="draft",
            )
        )
        return {"id": ident, "draft": reply_text(code), "state": "draft"}


@router.post("/google-reviews/{ident}/approve")
def approve(tenant: UUID, branch: UUID, ident: UUID, request: Request, db: Db):
    with db.begin():
        scope = manager_scope(db, request, tenant, branch, write=True)
        if scope.role != "owner":
            raise HTTPException(403, "Owner approval required")
        tenant_lock(db, scope)
        row = scoped_row(db, scope, review, ident)
        active_account(db, row["account_id"])
        if row["state"] == "draft":
            db.execute(
                update(review)
                .where(own_scope(review, scope), review.c.id == ident)
                .values(state="approved", approved_by=scope.membership_id)
            )
        return {"approved": True}


@router.post("/google-reviews/{ident}/publish-preview")
def publish(tenant: UUID, branch: UUID, ident: UUID, request: Request, db: Db):
    adapter()
    with db.begin():
        scope = manager_scope(db, request, tenant, branch, write=True)
        tenant_lock(db, scope)
        row = scoped_row(db, scope, review, ident)
        active_account(db, row["account_id"])
        if row["state"] not in {"approved", "simulated"}:
            raise HTTPException(409, "Approval required")
        db.execute(
            update(review)
            .where(own_scope(review, scope), review.c.id == ident)
            .values(state="simulated")
        )
        return {"state": "simulated", "published": False}


@router.get("/google-reviews")
def reviews(
    tenant: UUID,
    branch: UUID,
    request: Request,
    db: Db,
    limit: Annotated[int, Query(ge=1, le=100)] = 50,
):
    with db.begin():
        scope = manager_scope(db, request, tenant, branch)
        return [
            {**dict(row), "draft": reply_text(row["reply_code"])}
            for row in db.execute(
                select(review)
                .where(own_scope(review, scope))
                .order_by(review.c.created_at.desc(), review.c.id)
                .limit(limit)
            ).mappings()
        ]
