"""Opaque sessions and local password + TOTP authentication."""

from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from pydantic import BaseModel, Field, SecretStr
from sqlalchemy import delete, select, update
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from app.core.database import get_session
from app.core.settings import get_settings
from app.modules.identity.auth_models import credentials, rate_buckets, recovery_tokens, sessions
from app.modules.identity.crypto import (
    digest,
    hash_password,
    matching_totp_step,
    new_token,
    verify_password,
)
from app.modules.identity.models import users

router = APIRouter(prefix="/auth", tags=["identity"])
COOKIE = "__Host-growth_session"
Db = Annotated[Session, Depends(get_session)]


class Login(BaseModel):
    username: str = Field(pattern=r"^[a-z0-9_.-]{3,80}$")
    password: SecretStr = Field(min_length=1, max_length=128)
    code: SecretStr = Field(min_length=6, max_length=6)


class Recovery(BaseModel):
    token: SecretStr = Field(min_length=43, max_length=43)
    password: SecretStr = Field(min_length=12, max_length=128)


class SessionResult(BaseModel):
    user_id: UUID
    csrf_token: str


@dataclass(frozen=True)
class Actor:
    user_id: UUID
    token_hash: str
    csrf_hash: str


def utcnow():
    return datetime.now(UTC)


def require_origin(request: Request) -> None:
    if request.headers.get("origin") != get_settings().public_origin:
        raise HTTPException(403, "Forbidden")


def require_csrf(request: Request, actor: Actor) -> None:
    import hmac

    require_origin(request)
    supplied = request.headers.get("x-csrf-token", "")
    if len(supplied) != 43 or not hmac.compare_digest(digest(supplied), actor.csrf_hash):
        raise HTTPException(403, "Forbidden")


def current_actor(db: Session, request: Request) -> Actor:
    token = request.cookies.get(COOKIE, "")
    if len(token) != 43:
        raise HTTPException(401, "Authentication required")
    row = db.execute(
        select(sessions.c.user_id, sessions.c.token_hash, sessions.c.csrf_hash)
        .join(users, users.c.id == sessions.c.user_id)
        .where(
            sessions.c.token_hash == digest(token),
            sessions.c.expires_at > utcnow(),
            users.c.status == "active",
        )
    ).one_or_none()
    if row is None:
        raise HTTPException(401, "Authentication required")
    return Actor(*row)


def _increment(db: Session, key: str, window: int, limit: int) -> bool:
    statement = insert(rate_buckets).values(bucket=key, window=window, attempts=1)
    statement = statement.on_conflict_do_update(
        index_elements=["bucket", "window"],
        set_={"attempts": rate_buckets.c.attempts + 1},
        where=rate_buckets.c.attempts < limit,
    ).returning(rate_buckets.c.attempts)
    return db.execute(statement).scalar_one_or_none() is not None


def allow_attempt(db: Session, key: str) -> bool:
    window = int(utcnow().timestamp() // 60)
    # Global ceiling protects password hashing and bounds the account bucket cardinality.
    if not _increment(db, "global", window, 60):
        return False
    db.execute(delete(rate_buckets).where(rate_buckets.c.window < window - 2))
    return _increment(db, digest(key), window, 5)


def _no_cache(response: Response) -> None:
    response.headers["Cache-Control"] = "no-store"


@router.post("/login", response_model=SessionResult)
def login(payload: Login, request: Request, response: Response, db: Db):
    require_origin(request)
    result = None
    with db.begin():
        allowed = allow_attempt(db, "login:" + payload.username)
        if allowed:
            row = (
                db.execute(
                    select(credentials, users.c.status)
                    .join(users, users.c.id == credentials.c.user_id)
                    .where(credentials.c.username == payload.username)
                    .with_for_update(of=credentials)
                )
                .mappings()
                .one_or_none()
            )
            valid = verify_password(
                payload.password.get_secret_value(), row["password_hash"] if row else None
            )
            code = payload.code.get_secret_value()
            if row and valid and row["status"] == "active" and code.isascii() and code.isdigit():
                step = matching_totp_step(row["totp_secret"], code, row["last_totp_step"])
                if step is not None:
                    db.execute(
                        update(credentials)
                        .where(credentials.c.user_id == row["user_id"])
                        .values(last_totp_step=step)
                    )
                    # Rotate only a valid supplied prior session; never reuse the token.
                    prior = request.cookies.get(COOKIE, "")
                    if len(prior) == 43:
                        db.execute(delete(sessions).where(sessions.c.token_hash == digest(prior)))
                    token, csrf = new_token(), new_token()
                    db.execute(
                        insert(sessions).values(
                            token_hash=digest(token),
                            user_id=row["user_id"],
                            csrf_hash=digest(csrf),
                            expires_at=utcnow() + timedelta(hours=8),
                        )
                    )
                    result = SessionResult(user_id=row["user_id"], csrf_token=csrf)
    if not allowed:
        raise HTTPException(429, "Try again later", headers={"Retry-After": "60"})
    if result is None:
        raise HTTPException(401, "Invalid credentials")
    response.set_cookie(
        COOKIE, token, max_age=8 * 3600, secure=True, httponly=True, samesite="strict", path="/"
    )
    _no_cache(response)
    return result


@router.get("/me")
def me(request: Request, response: Response, db: Db):
    with db.begin():
        actor = current_actor(db, request)
    _no_cache(response)
    return {"user_id": actor.user_id}


@router.post("/logout", status_code=204)
def logout(request: Request, response: Response, db: Db):
    with db.begin():
        actor = current_actor(db, request)
        require_csrf(request, actor)
        db.execute(delete(sessions).where(sessions.c.token_hash == actor.token_hash))
    response.delete_cookie(COOKIE, path="/", secure=True, httponly=True, samesite="strict")
    _no_cache(response)


@router.post("/recover", status_code=204)
def recover(payload: Recovery, request: Request, response: Response, db: Db):
    require_origin(request)
    token_hash = digest(payload.token.get_secret_value())
    with db.begin():
        allowed = allow_attempt(db, "recover:" + token_hash)
        if allowed:
            # Lock credential first, matching login's lock order; token is single use.
            user_id = db.execute(
                select(recovery_tokens.c.user_id).where(
                    recovery_tokens.c.token_hash == token_hash,
                    recovery_tokens.c.expires_at > utcnow(),
                )
            ).scalar_one_or_none()
            if user_id is not None:
                db.execute(
                    select(credentials.c.user_id)
                    .where(credentials.c.user_id == user_id)
                    .with_for_update()
                ).scalar_one()
                redeemed = db.execute(
                    delete(recovery_tokens)
                    .where(
                        recovery_tokens.c.token_hash == token_hash,
                        recovery_tokens.c.expires_at > utcnow(),
                    )
                    .returning(recovery_tokens.c.user_id)
                ).scalar_one_or_none()
                if redeemed is not None:
                    db.execute(
                        update(credentials)
                        .where(credentials.c.user_id == user_id)
                        .values(password_hash=hash_password(payload.password.get_secret_value()))
                    )
                    db.execute(delete(recovery_tokens).where(recovery_tokens.c.user_id == user_id))
                    db.execute(delete(sessions).where(sessions.c.user_id == user_id))
    if not allowed:
        raise HTTPException(429, "Try again later", headers={"Retry-After": "60"})
    # Generic success for invalid or used token; MFA enrollment remains unchanged.
    _no_cache(response)
