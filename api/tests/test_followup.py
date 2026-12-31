from datetime import UTC, datetime
from uuid import uuid4
from zoneinfo import ZoneInfo

import pytest
from fastapi import HTTPException
from fastapi.testclient import TestClient
from sqlalchemy import delete, func, select, update
from test_catalogue import catalogue_fixture, db_only  # noqa: F401

from app.core.settings import Settings
from app.main import app
from app.modules.crm.hours import business_due, contact_label
from app.modules.crm.imports import ImportCommand, read_csv
from app.modules.crm.models import (
    crm_import_batch,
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

IST = ZoneInfo("Asia/Kolkata")


def test_due_time_crosses_closing_and_sunday():
    saturday = datetime(2027, 1, 2, 18, 30, tzinfo=IST)
    monday = datetime(2027, 1, 4, 10, 30, tzinfo=IST)
    assert business_due(saturday) == monday.astimezone(UTC)
    assert business_due(datetime(2027, 1, 3, 12, tzinfo=IST)) == datetime(
        2027, 1, 4, 11, tzinfo=IST
    ).astimezone(UTC)
    assert "Closed" in contact_label(datetime(2027, 1, 3, 12, tzinfo=IST))
    assert "Open now" in contact_label(monday)


def test_csv_mapping_bounds_and_invalid_headers():
    payload = dict(batch_id=uuid4(), mapping={"email": "email", "offer": "service"})
    cmd = ImportCommand(**payload, csv_text="email,service\na@example.com,haircut")
    assert read_csv(cmd)[0][1]["email"] == "a@example.com"
    with pytest.raises(HTTPException):
        read_csv(ImportCommand(**payload, csv_text="email,email,service\na,b,c"))
    with pytest.raises(HTTPException):
        read_csv(
            ImportCommand(**payload, csv_text="email,service\n" + "a@example.com,haircut\n" * 101)
        )


@db_only
def test_import_preview_commit_replay_handover_and_outbox(catalogue_fixture):  # noqa: F811
    owner, scope, _, other, _, token = catalogue_fixture
    csrf = new_token()
    query = f"?tenant={scope.tenant_id}&branch={scope.branch_id}"
    headers = {"Origin": Settings().public_origin, "X-CSRF-Token": csrf}
    payload = {
        "batch_id": str(uuid4()),
        "csv_text": (
            "email,service\na@example.com,haircut\na@example.com,haircut\ninvalid,beard-service"
        ),
        "mapping": {"email": "email", "offer": "service"},
        "dry_run": True,
    }
    try:
        with owner.begin() as conn:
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
        with TestClient(app, base_url="https://testserver") as client:
            client.cookies.set(COOKIE, token)
            path = "/v1/imports" + query
            preview = client.post(path, json=payload, headers=headers)
            assert preview.status_code == 200
            result = preview.json()
            assert result["accepted"] == 1 and len(result["rejected"]) == 2
            assert client.get("/v1/leads" + query).json() == []
            commit = {**payload, "dry_run": False, "expected_plan_hash": result["plan_hash"]}
            done = client.post(path, json=commit, headers=headers)
            assert done.status_code == 200 and done.json()["committed"]
            assert client.post(path, json=commit, headers=headers).json() == done.json()
            assert (
                client.post(
                    path,
                    json={**commit, "csv_text": "email,service\nb@example.com,haircut"},
                    headers=headers,
                ).status_code
                == 409
            )
            with owner.begin() as conn:
                assert (
                    conn.execute(
                        select(marketing_consent.c.opt_in).where(
                            marketing_consent.c.tenant_id == scope.tenant_id
                        )
                    ).scalar_one()
                    is False
                )
                conn.execute(
                    update(lead)
                    .where(lead.c.tenant_id == scope.tenant_id)
                    .values(due_at=datetime(2020, 1, 1, tzinfo=UTC))
                )
            handover = "/v1/leads/handover" + query
            backup = {"backup_membership_id": str(scope.membership_id)}
            assert client.post(handover, json=backup, headers=headers).json()["handed_over"] == 1
            assert client.post(handover, json=backup, headers=headers).json()["handed_over"] == 0
            ack = "/v1/outbox/ack" + query
            assert client.post(ack, json={}, headers=headers).json()["acknowledged"] == 1
            assert client.post(ack, json={}, headers=headers).json()["acknowledged"] == 0
            assert (
                client.get("/v1/reports/lead-funnel" + query + "&source=csv").json()["counts"][
                    "assigned"
                ]
                == 1
            )
            with owner.begin() as conn:
                assert (
                    conn.execute(
                        select(func.count())
                        .select_from(crm_import_batch)
                        .where(crm_import_batch.c.tenant_id == scope.tenant_id)
                    ).scalar_one()
                    == 1
                )
    finally:
        with owner.begin() as conn:
            for table in (
                crm_import_batch,
                crm_outbox,
                lead_activity,
                lead,
                marketing_consent,
                customer_request,
            ):
                conn.execute(delete(table).where(table.c.tenant_id.in_([scope.tenant_id, other])))
