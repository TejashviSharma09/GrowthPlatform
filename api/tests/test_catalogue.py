import os
from datetime import UTC, datetime, timedelta
from types import SimpleNamespace
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import delete, insert, select, text, update
from sqlalchemy.exc import DBAPIError
from sqlalchemy.orm import Session

from app.core.database import build_engine
from app.core.settings import Settings
from app.main import app
from app.modules.catalogue.admin import PACKS, disable, revise_price, seed
from app.modules.catalogue.models import (
    branch_offer,
    form_revision,
    media_asset,
    modifier,
    offer,
    offer_revision,
    variant,
)
from app.modules.catalogue.service import visible_at
from app.modules.identity.auth import COOKIE
from app.modules.identity.auth_models import rate_buckets, sessions
from app.modules.identity.crypto import digest, new_token
from app.modules.identity.models import branch_grants, branches, memberships, tenants, users
from app.modules.identity.rls import bind_scope
from app.modules.identity.scope import Scope

TABLES = (branch_offer, form_revision, media_asset, modifier, variant, offer_revision, offer)
db_only = pytest.mark.skipif(os.getenv("RUN_DB_TESTS") != "1", reason="requires PostgreSQL")


def test_availability_boundaries_and_seed_prices():
    now = datetime.now(UTC)
    row = SimpleNamespace(enabled=True, published_at=now, active_from=now, active_until=None)
    assert visible_at(row, now)
    row.active_until = now
    assert not visible_at(row, now)
    row.active_until = None
    row.published_at = None
    assert not visible_at(row, now)
    assert dict((slug, price) for slug, _, price, _ in PACKS["salon"]) == {
        "haircut": 45000,
        "beard-service": 25000,
        "bridal-consultation": None,
    }
    assert PACKS["gym"][0][2] == 0


@pytest.fixture
def catalogue_fixture():
    owner = build_engine(Settings(), migration=True)
    a, b, ba, ba2, bb, bb2, u, m = [uuid4() for _ in range(8)]
    token = new_token()
    try:
        with Session(owner) as db, db.begin():
            # The disposable integration DB has one demo-wide limiter.
            # Reset between independent fixtures, never during a request race.
            db.execute(delete(rate_buckets).where(rate_buckets.c.bucket == "crm-public-global"))
            for t in (a, b):
                db.execute(insert(tenants).values(id=t, slug=str(t), name="Synthetic"))
            for t, br in ((a, ba), (a, ba2), (b, bb), (b, bb2)):
                db.execute(insert(branches).values(id=br, tenant_id=t, name="Synthetic"))
            db.execute(insert(users).values(id=u))
            db.execute(insert(memberships).values(id=m, tenant_id=a, user_id=u, role="staff"))
            db.execute(insert(branch_grants).values(tenant_id=a, branch_id=ba, membership_id=m))
            db.execute(
                insert(sessions).values(
                    user_id=u,
                    token_hash=digest(token),
                    csrf_hash=digest(new_token()),
                    expires_at=datetime.now(UTC) + timedelta(hours=1),
                )
            )
            seed(db, a, ba, "salon")
            seed(db, a, ba, "salon")
            seed(db, a, ba2, "gym")
            seed(db, b, bb, "salon")
            seed(db, b, bb2, "gym")
        yield owner, Scope(a, ba, m, u, "staff", 1), ba2, b, bb, token
    finally:
        with owner.begin() as conn:
            for table in TABLES:
                conn.execute(delete(table).where(table.c.tenant_id.in_([a, b])))
            conn.execute(delete(sessions).where(sessions.c.user_id == u))
            conn.execute(delete(branch_grants).where(branch_grants.c.membership_id == m))
            conn.execute(delete(memberships).where(memberships.c.id == m))
            conn.execute(delete(users).where(users.c.id == u))
            conn.execute(delete(branches).where(branches.c.tenant_id.in_([a, b])))
            conn.execute(delete(tenants).where(tenants.c.id.in_([a, b])))
        owner.dispose()


@db_only
def test_preview_is_scoped_and_disabled_link_returns_gone(catalogue_fixture):
    owner, scope, ba2, b, bb, token = catalogue_fixture
    path = f"/tenants/{scope.tenant_id}/branches/{scope.branch_id}/catalogue"
    with TestClient(app, base_url="https://testserver") as client:
        assert client.get(path).status_code == 401
        client.cookies.set(COOKIE, token)
        response = client.get(path)
        assert response.status_code == 200
        assert response.headers["cache-control"] == "no-store"
        assert {x["slug"]: x["price_minor"] for x in response.json()} == {
            "haircut": 45000,
            "beard-service": 25000,
            "bridal-consultation": None,
        }
        assert (
            client.get(path + "/bridal-consultation").json()["price_label"] == "Request an estimate"
        )
        assert client.get(path, params={"limit": 1}).json()[0]["slug"] == "beard-service"
        assert client.get(path, params={"limit": 101}).status_code == 422
        assert client.get(f"/tenants/{scope.tenant_id}/branches/{ba2}/catalogue").status_code == 404
        assert client.get(f"/tenants/{b}/branches/{bb}/catalogue").status_code == 404
        assert client.get(path + "/trial-class").status_code == 404
        with Session(owner) as db, db.begin():
            disable(db, scope.tenant_id, scope.branch_id, "haircut")
            seed(db, scope.tenant_id, scope.branch_id, "salon")
        assert client.get(path + "/haircut").status_code == 410
        assert len(client.get(path).json()) == 2


@db_only
def test_rls_and_immutable_revision(catalogue_fixture):
    owner, scope, _, b, _, _ = catalogue_fixture
    runtime = build_engine(Settings())
    try:
        with Session(runtime) as db:
            with db.begin():
                for table in TABLES:
                    assert db.execute(select(table)).all() == []
                bind_scope(db, scope)
                for table in TABLES:
                    assert all(
                        row.tenant_id == scope.tenant_id for row in db.execute(select(table))
                    )
                assert set(db.execute(select(offer.c.slug)).scalars()) == {
                    "haircut",
                    "beard-service",
                    "bridal-consultation",
                }
                for table in TABLES:
                    with pytest.raises(DBAPIError) as error, db.begin_nested():
                        db.execute(text(f"DELETE FROM {table.name}"))
                    assert error.value.orig.sqlstate == "42501"
            with db.begin():
                assert db.execute(select(offer)).all() == []
        with owner.begin() as conn:
            rid = conn.execute(
                select(offer_revision.c.id).where(
                    offer_revision.c.tenant_id == scope.tenant_id,
                    offer_revision.c.name == "Haircut",
                )
            ).scalar_one()
            with pytest.raises(DBAPIError) as error, conn.begin_nested():
                conn.execute(
                    update(offer_revision).where(offer_revision.c.id == rid).values(price_minor=1)
                )
            assert error.value.orig.sqlstate == "23514"
            with pytest.raises(DBAPIError) as error, conn.begin_nested():
                conn.execute(
                    update(modifier)
                    .where(modifier.c.revision_id == rid)
                    .values(price_delta_minor=1)
                )
            assert error.value.orig.sqlstate == "23514"
            with pytest.raises(DBAPIError), conn.begin_nested():
                conn.execute(
                    update(branch_offer)
                    .where(branch_offer.c.tenant_id == b)
                    .values(revision_id=rid)
                )
    finally:
        runtime.dispose()


@db_only
def test_new_revision_preserves_history_and_rejects_stale_update(catalogue_fixture):
    owner, scope, _, _, _, token = catalogue_fixture
    with Session(owner) as db, db.begin():
        original = (
            db.execute(
                select(offer_revision).where(
                    offer_revision.c.tenant_id == scope.tenant_id,
                    offer_revision.c.name == "Haircut",
                )
            )
            .mappings()
            .one()
        )
        new = revise_price(db, scope.tenant_id, scope.branch_id, "haircut", 1, 50000)
        assert new != original["id"]
        assert (
            db.execute(
                select(offer_revision.c.price_minor).where(offer_revision.c.id == original["id"])
            ).scalar_one()
            == 45000
        )
        assert (
            db.execute(
                select(modifier.c.price_delta_minor).where(modifier.c.revision_id == new)
            ).scalar_one()
            == 10000
        )
        with pytest.raises(ValueError, match="Revision conflict"):
            revise_price(db, scope.tenant_id, scope.branch_id, "haircut", 1, 55000)
        seed(db, scope.tenant_id, scope.branch_id, "salon")
    with TestClient(app, base_url="https://testserver") as client:
        client.cookies.set(COOKIE, token)
        path = f"/tenants/{scope.tenant_id}/branches/{scope.branch_id}/catalogue/haircut"
        data = client.get(path).json()
        assert data["version"] == 2
        assert data["price_minor"] == 50000
