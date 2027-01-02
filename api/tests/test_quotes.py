from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime, timedelta
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import delete, select, update
from sqlalchemy.exc import DBAPIError
from sqlalchemy.orm import Session
from test_catalogue import catalogue_fixture, db_only  # noqa: F401

from app.core.database import build_engine
from app.core.settings import Settings
from app.main import app
from app.modules.crm import site
from app.modules.crm.models import (
    crm_outbox,
    customer_request,
    lead,
    lead_activity,
    marketing_consent,
)
from app.modules.identity.auth import COOKIE
from app.modules.identity.auth_models import sessions
from app.modules.identity.crypto import digest, new_token
from app.modules.identity.models import memberships
from app.modules.identity.rls import bind_scope
from app.modules.quotes import routes as quote_routes
from app.modules.quotes.models import quote_version
from app.modules.quotes.money import Amounts, calculate


def test_quote_math_and_rounding():
    assert calculate(1_800_000, 1, 200_000, 0, 0, 2000) == Amounts(2_000_000, 2_000_000, 400_000)
    assert calculate(1, 1, 0, 0, 0, 5000).deposit_minor == 1
    assert calculate(0, 1, 0, 0, 0, 10000).deposit_minor == 0
    assert calculate(500, 2, 100, 20, 120, 2000) == Amounts(1120, 1000, 200)


@pytest.mark.parametrize(
    "args",
    [
        (1, 0, 0, 0, 0, 0),
        (1, 1, 0, 0, 2, 0),
        (1, 1, 0, 0, 0, 10001),
        (1.5, 1, 0, 0, 0, 0),
        (-1, 1, 0, 0, 0, 0),
    ],
)
def test_invalid_quote_money(args):
    with pytest.raises(ValueError):
        calculate(*args)


@db_only
def test_versioned_quote(catalogue_fixture, monkeypatch):  # noqa: F811
    owner, scope, ba2, other, bb, token = catalogue_fixture
    csrf = new_token()
    settings = Settings(
        demo_sites={
            "studio-test": dict(
                tenant_id=scope.tenant_id,
                branch_id=scope.branch_id,
                title="Synthetic Salon",
                pack="salon",
            )
        }
    )
    monkeypatch.setattr(site, "get_settings", lambda: settings)
    headers = {
        "Origin": settings.public_origin,
        "X-CSRF-Token": csrf,
        "Idempotency-Key": str(uuid4()),
    }
    query = f"?tenant={scope.tenant_id}&branch={scope.branch_id}"
    try:
        with owner.begin() as conn:
            conn.execute(
                update(sessions)
                .where(sessions.c.user_id == scope.user_id)
                .values(csrf_hash=digest(csrf))
            )
        with TestClient(app, base_url="https://testserver") as client:
            offers = client.get("/v1/public/offers?site=studio-test").json()["offers"]
            haircut = next(o for o in offers if o["slug"] == "haircut")
            response = client.post(
                "/v1/public/requests?site=studio-test",
                json={
                    "offer_revision": haircut["revision_id"],
                    "form_revision": haircut["form_revision"],
                    "contact": {"email": "quote@example.com"},
                },
                headers=headers,
            )
            assert response.status_code == 201
            client.cookies.set(COOKIE, token)
            request_id = client.get("/v1/leads" + query).json()[0]["request_id"]
            path = f"/v1/quotes/{request_id}" + query
            payload = {
                "operation_key": str(uuid4()),
                "expected_version": 0,
                "quantity": 2,
                "travel_minor": 1000,
                "fee_minor": 500,
                "discount_minor": 1500,
                "deposit_bps": 2000,
                "cancellation_terms": "manual_review",
                "expires_at": (datetime.now(UTC) + timedelta(days=2)).isoformat(),
            }
            assert client.post(path, json=payload, headers=headers).status_code == 403
            with owner.begin() as conn:
                conn.execute(
                    update(memberships)
                    .where(memberships.c.id == scope.membership_id)
                    .values(role="manager")
                )
            assert client.post(path, json=payload).status_code == 403
            assert (
                client.post(path, json={**payload, "total_minor": 1}, headers=headers).status_code
                == 422
            )
            assert (
                client.post(
                    path, json={**payload, "enquiry_unit_minor": 1}, headers=headers
                ).status_code
                == 422
            )
            with ThreadPoolExecutor(max_workers=4) as pool:
                responses = list(
                    pool.map(lambda _: client.post(path, json=payload, headers=headers), range(20))
                )
            assert all(r.status_code == 201 for r in responses)
            first = responses[0].json()
            assert all(r.json() == first for r in responses)
            assert first["unit_minor"] == 45000
            assert first["total_minor"] == 90000 and first["deposit_minor"] == 18000
            assert (
                client.post(path, json={**payload, "quantity": 1}, headers=headers).status_code
                == 409
            )
            first_path = f"/v1/quotes/{first['id']}" + query
            assert (
                client.patch(
                    first_path,
                    json={"status": "accepted", "acceptance_ref": "demo"},
                    headers=headers,
                ).status_code
                == 409
            )
            assert (
                client.patch(first_path, json={"status": "sent"}, headers=headers).status_code
                == 200
            )
            second_payload = {
                **payload,
                "operation_key": str(uuid4()),
                "expected_version": 1,
                "quantity": 1,
            }
            second = client.post(path, json=second_payload, headers=headers)
            assert second.status_code == 201
            assert (
                client.patch(
                    first_path,
                    json={"status": "accepted", "acceptance_ref": "demo"},
                    headers=headers,
                ).status_code
                == 409
            )
            second_path = f"/v1/quotes/{second.json()['id']}" + query
            assert (
                client.patch(second_path, json={"status": "sent"}, headers=headers).status_code
                == 200
            )
            accepted = {"status": "accepted", "acceptance_ref": "demo-accepted-v2"}
            done = client.patch(second_path, json=accepted, headers=headers)
            assert done.status_code == 200
            assert done.json()["accepted_by"] == str(scope.membership_id)
            assert client.patch(second_path, json=accepted, headers=headers).json() == done.json()
            assert (
                client.post(
                    path,
                    json={**second_payload, "operation_key": str(uuid4()), "expected_version": 2},
                    headers=headers,
                ).status_code
                == 409
            )
            history = client.get("/v1/quotes" + query + f"&request_id={request_id}").json()
            assert [r["status"] for r in history] == ["accepted", "superseded"]
            for t, b in ((other, bb), (scope.tenant_id, ba2)):
                assert (
                    client.get(
                        f"/v1/quotes?tenant={t}&branch={b}&request_id={request_id}"
                    ).status_code
                    == 404
                )
            # A separate enquiry captures a manager-entered unit price and expires.
            bridal = next(o for o in offers if o["slug"] == "bridal-consultation")
            response = client.post(
                "/v1/public/requests?site=studio-test",
                json={
                    "offer_revision": bridal["revision_id"],
                    "form_revision": bridal["form_revision"],
                    "contact": {"email": "bridal@example.com"},
                },
                headers={**headers, "Idempotency-Key": str(uuid4())},
            )
            assert response.status_code == 201
            enquiry_id = next(
                row["request_id"]
                for row in client.get("/v1/leads" + query).json()
                if row["price_minor"] is None
            )
            enquiry_path = f"/v1/quotes/{enquiry_id}" + query
            enquiry = {
                **payload,
                "operation_key": str(uuid4()),
                "quantity": 1,
            }
            assert client.post(enquiry_path, json=enquiry, headers=headers).status_code == 422
            enquiry["enquiry_unit_minor"] = 1_800_000
            result = client.post(enquiry_path, json=enquiry, headers=headers)
            assert result.status_code == 201
            assert result.json()["unit_minor"] == 1_800_000
            enquiry_quote = f"/v1/quotes/{result.json()['id']}" + query
            assert (
                client.patch(enquiry_quote, json={"status": "sent"}, headers=headers).status_code
                == 200
            )
            future = datetime.now(UTC) + timedelta(days=3)

            class FutureClock(datetime):
                @classmethod
                def now(cls, tz=None):
                    return future.astimezone(tz)

            monkeypatch.setattr(quote_routes, "datetime", FutureClock)
            assert client.patch(enquiry_quote, json=accepted, headers=headers).status_code == 409
            assert (
                client.patch(enquiry_quote, json={"status": "expired"}, headers=headers).status_code
                == 200
            )
        runtime = build_engine(Settings())
        try:
            with Session(runtime) as db, db.begin():
                assert db.execute(select(quote_version)).all() == []
                bind_scope(db, scope)
                assert len(db.execute(select(quote_version)).all()) == 3
                with pytest.raises(DBAPIError), db.begin_nested():
                    db.execute(update(quote_version).values(total_minor=1))
        finally:
            runtime.dispose()
    finally:
        with owner.begin() as conn:
            for table in (
                quote_version,
                crm_outbox,
                lead_activity,
                lead,
                marketing_consent,
                customer_request,
            ):
                conn.execute(delete(table).where(table.c.tenant_id.in_([scope.tenant_id, other])))
