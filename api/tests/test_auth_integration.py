"""Real PostgreSQL + ASGI sessions; opt in on disposable local database only."""

import os
import time
from datetime import timedelta
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import delete, insert, select
from sqlalchemy.orm import Session

from app.core.database import build_engine
from app.core.settings import Settings
from app.main import app
from app.modules.identity.auth import COOKIE, _increment, utcnow
from app.modules.identity.auth_models import credentials, rate_buckets, recovery_tokens, sessions
from app.modules.identity.crypto import (
    digest,
    hash_password,
    new_token,
    new_totp_secret,
    totp_code,
    verify_password,
)
from app.modules.identity.models import users

pytestmark = pytest.mark.skipif(
    os.getenv("RUN_DB_TESTS") != "1", reason="requires disposable PostgreSQL"
)


def test_login_mfa_csrf_logout_recovery_and_revocation():
    settings = Settings()
    admin = build_engine(settings, migration=True)
    user = uuid4()
    name = "synthetic-" + user.hex
    password = "synthetic-integration-password"
    changed = "synthetic-recovered-password"
    secret = new_totp_secret()
    recovery = new_token()
    try:
        with admin.begin() as conn:
            conn.execute(insert(users).values(id=user))
            conn.execute(
                insert(credentials).values(
                    user_id=user,
                    username=name,
                    password_hash=hash_password(password),
                    totp_secret=secret,
                )
            )
            conn.execute(
                insert(recovery_tokens).values(
                    token_hash=digest(recovery),
                    user_id=user,
                    expires_at=utcnow() + timedelta(minutes=5),
                )
            )
        headers = {"Origin": settings.public_origin}
        with TestClient(app, base_url="https://testserver") as client:
            assert client.get("/auth/me").status_code == 401
            payload = {
                "username": name,
                "password": password,
                "code": totp_code(secret, int(time.time() // 30)),
            }
            assert client.post("/auth/login", json=payload).status_code == 403
            bad = {**payload, "password": "wrong-synthetic"}
            assert client.post("/auth/login", json=bad, headers=headers).status_code == 401
            response = client.post("/auth/login", json=payload, headers=headers)
            assert response.status_code == 200
            csrf = response.json()["csrf_token"]
            cookie = response.headers["set-cookie"].lower()
            assert "secure" in cookie and "httponly" in cookie and "samesite=strict" in cookie
            token = client.cookies.get(COOKIE)
            assert token is not None and token not in response.text
            assert client.get("/auth/me").json()["user_id"] == str(user)
            assert client.post("/auth/login", json=payload, headers=headers).status_code == 401
            assert client.post("/auth/logout", headers=headers).status_code == 403
            assert (
                client.post(
                    "/auth/logout",
                    headers={
                        **headers,
                        "X-CSRF-Token": csrf,
                    },
                ).status_code
                == 204
            )
            client.cookies.set(COOKIE, token)
            assert client.get("/auth/me").status_code == 401
            client.cookies.clear()
            # Seed a second existing session to verify recovery revokes it.
            token2 = new_token()
            with admin.begin() as conn:
                conn.execute(
                    insert(sessions).values(
                        token_hash=digest(token2),
                        csrf_hash=digest(new_token()),
                        user_id=user,
                        expires_at=utcnow() + timedelta(minutes=5),
                    )
                )
            client.cookies.set(COOKIE, token2)
            assert client.get("/auth/me").status_code == 200
            assert (
                client.post(
                    "/auth/recover",
                    headers=headers,
                    json={
                        "token": recovery,
                        "password": changed,
                    },
                ).status_code
                == 204
            )
            assert client.get("/auth/me").status_code == 401
            assert (
                client.post(
                    "/auth/recover",
                    headers=headers,
                    json={
                        "token": recovery,
                        "password": password,
                    },
                ).status_code
                == 204
            )
            with admin.connect() as conn:
                encoded = conn.execute(
                    select(credentials.c.password_hash).where(credentials.c.user_id == user)
                ).scalar_one()
                assert verify_password(changed, encoded)
                assert not verify_password(password, encoded)
    finally:
        with admin.begin() as conn:
            conn.execute(delete(recovery_tokens).where(recovery_tokens.c.user_id == user))
            conn.execute(delete(sessions).where(sessions.c.user_id == user))
            conn.execute(delete(credentials).where(credentials.c.user_id == user))
            conn.execute(delete(users).where(users.c.id == user))
            conn.execute(
                delete(rate_buckets).where(
                    rate_buckets.c.bucket.in_(
                        [
                            digest("login:" + name),
                            digest("recover:" + digest(recovery)),
                        ]
                    )
                )
            )
        admin.dispose()


def test_db_rate_bucket_ceiling():
    engine = build_engine(Settings())
    key = digest(str(uuid4()))
    window = int(time.time() // 60)
    try:
        with Session(engine) as db:
            with db.begin():
                assert all(_increment(db, key, window, 3) for _ in range(3))
                assert not _increment(db, key, window, 3)
                db.execute(delete(rate_buckets).where(rate_buckets.c.bucket == key))
    finally:
        engine.dispose()
