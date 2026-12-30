import os
from datetime import timedelta
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import delete, insert, select, text, update
from sqlalchemy.orm import Session

from app.core.database import build_engine
from app.core.settings import Settings
from app.main import app
from app.modules.identity.auth import COOKIE, utcnow
from app.modules.identity.auth_models import sessions
from app.modules.identity.crypto import digest, new_token
from app.modules.identity.models import (
    audit_events,
    branch_grants,
    branches,
    memberships,
    tenants,
    users,
)
from app.modules.identity.rls import bind_scope
from app.modules.identity.scope import Scope

pytestmark = pytest.mark.skipif(
    os.getenv("RUN_DB_TESTS") != "1", reason="requires disposable PostgreSQL"
)


@pytest.fixture
def scope_fixture():
    engine = build_engine(Settings(), migration=True)
    a, b, ba, ba2, bb, u, m = [uuid4() for _ in range(7)]
    token = new_token()
    try:
        with engine.begin() as conn:
            conn.execute(
                insert(tenants),
                [
                    {"id": a, "slug": str(a), "name": "Synthetic A"},
                    {"id": b, "slug": str(b), "name": "Synthetic B"},
                ],
            )
            conn.execute(
                insert(branches),
                [
                    {"id": ba, "tenant_id": a, "name": "A1"},
                    {"id": ba2, "tenant_id": a, "name": "A2"},
                    {"id": bb, "tenant_id": b, "name": "B1"},
                ],
            )
            conn.execute(insert(users).values(id=u))
            conn.execute(
                insert(memberships).values(
                    id=m,
                    tenant_id=a,
                    user_id=u,
                    role="staff",
                )
            )
            conn.execute(insert(branch_grants).values(tenant_id=a, branch_id=ba, membership_id=m))
            conn.execute(
                insert(sessions).values(
                    token_hash=digest(token),
                    csrf_hash=digest(new_token()),
                    user_id=u,
                    expires_at=utcnow() + timedelta(hours=1),
                )
            )
        yield engine, Scope(a, ba, m, u, "staff", 1), b, ba2, bb, token
    finally:
        with engine.begin() as conn:
            conn.execute(delete(sessions).where(sessions.c.user_id == u))
            conn.execute(delete(audit_events).where(audit_events.c.tenant_id.in_([a, b])))
            conn.execute(delete(branch_grants).where(branch_grants.c.membership_id == m))
            conn.execute(delete(memberships).where(memberships.c.id == m))
            conn.execute(delete(users).where(users.c.id == u))
            conn.execute(delete(branches).where(branches.c.tenant_id.in_([a, b])))
            conn.execute(delete(tenants).where(tenants.c.id.in_([a, b])))
        engine.dispose()


def test_rls_scope_and_same_connection_pool_reuse(scope_fixture):
    _, scope, _, _, _, _ = scope_fixture
    engine = build_engine(Settings())
    try:
        with Session(engine) as db:
            with db.begin():
                pid = db.execute(text("SELECT pg_backend_pid()")).scalar_one()
                assert db.execute(select(branches.c.id)).scalars().all() == []
                bind_scope(db, scope)
                assert db.execute(select(branches.c.id)).scalars().all() == [scope.branch_id]
                assert db.execute(select(tenants.c.id)).scalars().all() == [scope.tenant_id]
            with db.begin():
                assert db.execute(text("SELECT pg_backend_pid()")).scalar_one() == pid
                assert db.execute(select(branches.c.id)).scalars().all() == []
                assert db.execute(select(tenants.c.id)).scalars().all() == []
    finally:
        engine.dispose()


def test_http_scope_rejects_other_branches_tenants_and_revocation(scope_fixture):
    engine, scope, b, ba2, bb, token = scope_fixture
    with TestClient(app, base_url="https://testserver") as client:
        client.cookies.set(COOKIE, token)

        def url(t, br):
            return f"/tenants/{t}/branches/{br}/context"

        assert client.get(url(scope.tenant_id, scope.branch_id)).status_code == 200
        with engine.connect() as conn:
            assert conn.execute(
                select(audit_events.c.action).where(
                    audit_events.c.membership_id == scope.membership_id
                )
            ).scalars().all() == ["branch.context.read"]
        assert client.get(url(scope.tenant_id, ba2)).status_code == 404
        assert client.get(url(b, bb)).status_code == 404
        with engine.begin() as conn:
            conn.execute(
                update(memberships)
                .where(memberships.c.id == scope.membership_id)
                .values(
                    status="revoked",
                    access_version=2,
                )
            )
        assert client.get(url(scope.tenant_id, scope.branch_id)).status_code == 404


def test_audit_is_append_only_and_rejects_wrong_scope(scope_fixture):
    _, scope, b, _, bb, _ = scope_fixture
    from sqlalchemy.exc import DBAPIError

    engine = build_engine(Settings())
    try:
        with Session(engine) as db:
            with db.begin():
                bind_scope(db, scope)
                with pytest.raises(DBAPIError), db.begin_nested():
                    db.execute(
                        insert(audit_events).values(
                            id=uuid4(),
                            tenant_id=b,
                            membership_id=scope.membership_id,
                            action="branch.context.read",
                            target_type="branch",
                            target_id=bb,
                            reason_code="authorized_read",
                        )
                    )
                for sql in (
                    "SELECT * FROM audit_events",
                    "DELETE FROM audit_events",
                    "UPDATE audit_events SET action = 'tamper'",
                ):
                    with pytest.raises(DBAPIError) as error, db.begin_nested():
                        db.execute(text(sql))
                    assert error.value.orig.sqlstate == "42501"
    finally:
        engine.dispose()
