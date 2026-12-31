from concurrent.futures import ThreadPoolExecutor
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError
from sqlalchemy import delete, func, select, update
from test_catalogue import catalogue_fixture, db_only  # noqa: F401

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
from app.modules.crm.service import Contact, RequestBody, payload_digest
from app.modules.identity.auth import COOKIE
from app.modules.identity.auth_models import sessions
from app.modules.identity.crypto import digest, new_token
from app.modules.identity.models import memberships


def test_contact_and_payload_contract():
    assert Contact(email="Demo@EXAMPLE.COM").email == "Demo@example.com"
    with pytest.raises(ValidationError):
        Contact(email="demo@real-business.example")
    payload = dict(
        offer_revision=uuid4(), form_revision=uuid4(), contact={"email": "a@example.com"}
    )
    body = RequestBody(**payload)
    assert body.marketing_opt_in is False
    assert payload_digest(body, "web") != payload_digest(body, "csv")
    with pytest.raises(ValidationError):
        RequestBody(**payload, total=1)
    choice = uuid4()
    with pytest.raises(ValidationError):
        RequestBody(**payload, modifier_ids=[choice, choice])


@db_only
def test_public_retry_scope_and_staff_conflict(catalogue_fixture, monkeypatch):  # noqa: F811
    owner, scope, ba2, other, bb, token = catalogue_fixture
    csrf = new_token()
    settings = Settings(
        demo_sites={
            "studio-test": dict(
                tenant_id=scope.tenant_id,
                branch_id=scope.branch_id,
                title="Synthetic Salon",
                pack="salon",
            ),
            "gym-test": dict(
                tenant_id=scope.tenant_id, branch_id=ba2, title="Synthetic Gym", pack="gym"
            ),
        }
    )
    monkeypatch.setattr(site, "get_settings", lambda: settings)
    headers = {"Origin": settings.public_origin, "Idempotency-Key": str(uuid4())}
    url = "/v1/public/requests?site=studio-test"
    query = f"?tenant={scope.tenant_id}&branch={scope.branch_id}"
    try:
        with TestClient(app, base_url="https://testserver") as client:
            assert client.get("/v1/public/offers?site=missing").status_code == 404
            result = client.get("/v1/public/offers?site=studio-test").json()
            haircut = next(o for o in result["offers"] if o["slug"] == "haircut")
            assert {o["slug"] for o in result["offers"]} == {
                "haircut",
                "beard-service",
                "bridal-consultation",
            }
            assert (
                client.get("/v1/public/offers?site=gym-test").json()["offers"][0]["price_minor"]
                == 0
            )
            body = dict(
                offer_revision=haircut["revision_id"],
                form_revision=haircut["form_revision"],
                contact={"email": "demo@example.com"},
                modifier_ids=[haircut["modifiers"][0]["id"]],
            )
            assert client.post(url, json=body).status_code in {403, 422}
            estimate = client.post(
                "/v1/public/estimates?site=studio-test",
                json={k: v for k, v in body.items() if k != "contact"},
                headers=headers,
            )
            assert estimate.status_code == 200
            assert estimate.json()["price_minor"] == 55000
            # Two independent request threads use the same key.
            with ThreadPoolExecutor(max_workers=2) as pool:
                responses = list(
                    pool.map(lambda _: client.post(url, json=body, headers=headers), range(2))
                )
            assert [r.status_code for r in responses] == [201, 201]
            assert responses[0].json() == responses[1].json()
            assert (
                client.post(
                    url, json={**body, "marketing_opt_in": True}, headers=headers
                ).status_code
                == 409
            )
            assert (
                client.post(
                    "/v1/public/requests?site=gym-test", json=body, headers=headers
                ).status_code
                == 409
            )
            assert client.get("/v1/leads" + query).status_code == 401
            client.cookies.set(COOKIE, token)
            rows = client.get("/v1/leads" + query).json()
            assert len(rows) == 1
            assert rows[0]["price_minor"] == 55000
            assert client.get(f"/v1/leads?tenant={other}&branch={bb}").status_code == 404
            assert client.get(f"/v1/leads?tenant={scope.tenant_id}&branch={ba2}").status_code == 404
            with owner.begin() as conn:
                assert (
                    conn.execute(
                        select(func.count())
                        .select_from(crm_outbox)
                        .where(crm_outbox.c.tenant_id == scope.tenant_id)
                    ).scalar_one()
                    == 1
                )
                assert (
                    conn.execute(
                        select(marketing_consent.c.opt_in).where(
                            marketing_consent.c.tenant_id == scope.tenant_id
                        )
                    ).scalar_one()
                    is False
                )
                conn.execute(
                    update(memberships)
                    .where(memberships.c.id == scope.membership_id)
                    .values(role="owner")
                )
                conn.execute(
                    update(sessions)
                    .where(sessions.c.user_id == scope.user_id)
                    .values(csrf_hash=digest(csrf))
                )
            patch = {
                "status": "assigned",
                "expected_version": 1,
                "assignee": str(scope.membership_id),
            }
            path = "/v1/leads/" + rows[0]["id"] + query
            assert client.patch(path, json=patch, headers=headers).status_code == 403
            headers["X-CSRF-Token"] = csrf
            assert client.patch(path, json=patch, headers=headers).status_code == 200
            assert client.patch(path, json=patch, headers=headers).status_code == 409
            assert client.get("/v1/reports/lead-funnel" + query).json()["counts"]["assigned"] == 1
    finally:
        with owner.begin() as conn:
            for table in (crm_outbox, lead_activity, lead, marketing_consent, customer_request):
                conn.execute(delete(table).where(table.c.tenant_id.in_([scope.tenant_id, other])))
