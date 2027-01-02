import json
from dataclasses import replace
from datetime import UTC, datetime, timedelta
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError
from sqlalchemy import delete, insert, select, update
from test_catalogue import catalogue_fixture, db_only  # noqa: F401

from app.core.settings import Settings
from app.main import app
from app.modules.channels import routes
from app.modules.channels.adapter import Eligibility, PreviewAdapter, check_eligibility
from app.modules.channels.models import conversation, inbox, outbox
from app.modules.identity.auth import COOKIE
from app.modules.identity.auth_models import sessions
from app.modules.identity.crypto import digest, new_token
from app.modules.identity.models import channel_connections, memberships

SECRET = "synthetic-channel-only-fixture-secret"


def eligible():
    now = datetime.now(UTC)
    return Eligibility(
        now=now,
        last_inbound=now - timedelta(hours=1),
        purpose="service",
        connection_active=True,
        global_paused=False,
        tenant_paused=False,
        human_takeover=False,
        opted_out=False,
        remaining_sends=1,
        branch_open=True,
        booking_allows=True,
    )


@pytest.mark.parametrize(
    ("changes", "reason"),
    [
        ({"connection_active": False}, "connection_disabled"),
        ({"global_paused": True}, "paused"),
        ({"tenant_paused": True}, "paused"),
        ({"human_takeover": True}, "human_takeover"),
        ({"opted_out": True}, "opted_out"),
        ({"remaining_sends": 0}, "send_cap"),
        ({"branch_open": False}, "branch_closed"),
        ({"booking_allows": False}, "booking_state"),
        ({"purpose": "marketing"}, "consent_required"),
        ({"purpose": "marketing", "consent": True}, "template_required"),
    ],
)
def test_policy_fail_closed(changes, reason):
    decision = check_eligibility(replace(eligible(), **changes))
    assert not decision.allowed and decision.reason == reason


def test_window_boundary_and_preview_receipt():
    c = eligible()
    assert check_eligibility(c).allowed
    expired = replace(c, last_inbound=c.now - timedelta(hours=24))
    assert check_eligibility(expired).reason == "consent_required"
    assert check_eligibility(replace(expired, consent=True)).reason == "template_required"
    assert check_eligibility(replace(expired, consent=True, template_approved=True)).allowed
    assert check_eligibility(replace(c, last_inbound=c.now + timedelta(seconds=1))).reason == (
        "invalid_time"
    )
    adapter = PreviewAdapter(SECRET)
    key = uuid4()
    assert adapter.fetch_status(key) is None
    first = adapter.send(key, c)
    assert first.status == "simulated"
    assert adapter.send(key, c) == first == adapter.fetch_status(key)
    with pytest.raises(ValueError, match="opted_out"):
        adapter.send(key, replace(c, opted_out=True))


def event(account="demo-account"):
    return {
        "account_id": account,
        "event_id": "demo-" + uuid4().hex,
        "conversation_ref": "demo-conversation",
        "occurred_at": datetime.now(UTC).isoformat(),
        "kind": "enquiry",
    }


def test_signature_and_normalisation():
    adapter = PreviewAdapter(SECRET)
    raw = json.dumps(event()).encode()
    sig = adapter.sign(raw)
    assert adapter.verify_inbound(raw, sig)
    assert not adapter.verify_inbound(raw + b" ", sig)
    assert not adapter.verify_inbound(b"x" * 4097, sig)
    assert adapter.normalise_event(raw).kind == "enquiry"
    with pytest.raises(ValidationError):
        adapter.normalise_event(json.dumps({**event(), "tenant_id": str(uuid4())}).encode())
    with pytest.raises(ValidationError):
        adapter.normalise_event(json.dumps(event("real-account")).encode())


def test_configuration_and_disabled_gateway(monkeypatch):
    with pytest.raises(ValidationError):
        Settings(_env_file=None, fake_channel_secret=SECRET)
    with pytest.raises(ValidationError):
        Settings(_env_file=None, outbound_mode="fake", fake_channel_secret="short")
    settings = Settings(_env_file=None, outbound_mode="fake", fake_channel_secret=SECRET)
    assert settings.max_daily_sends == 0
    monkeypatch.setattr(routes, "get_settings", lambda: Settings(_env_file=None))
    with TestClient(app) as client:
        assert (
            client.post(
                "/v1/channels/preview/events", headers={"X-Channel-Signature": "a" * 64}
            ).status_code
            == 503
        )


@db_only
def test_durable_preview_and_isolation(catalogue_fixture, monkeypatch):  # noqa: F811
    owner, scope, ungranted, foreign, foreign_branch, token = catalogue_fixture
    csrf = new_token()
    account = "demo-" + uuid4().hex
    foreign_account = "demo-" + uuid4().hex
    connection = uuid4()
    settings = Settings(_env_file=None, outbound_mode="fake", fake_channel_secret=SECRET)
    monkeypatch.setattr(routes, "get_settings", lambda: settings)
    with owner.begin() as conn:
        conn.execute(
            update(memberships)
            .where(memberships.c.id == scope.membership_id)
            .values(role="manager")
        )
        conn.execute(
            update(sessions)
            .where(sessions.c.user_id == scope.user_id)
            .values(csrf_hash=digest(csrf))
        )
        for ident, tenant, branch, name in (
            (connection, scope.tenant_id, scope.branch_id, account),
            (uuid4(), foreign, foreign_branch, foreign_account),
        ):
            conn.execute(
                insert(channel_connections).values(
                    id=ident,
                    tenant_id=tenant,
                    branch_id=branch,
                    provider="preview",
                    provider_account_id=name,
                    status="active",
                )
            )
    query = f"?tenant={scope.tenant_id}&branch={scope.branch_id}"
    path = "/v1/channels/preview/events"
    headers = {"Origin": settings.public_origin, "X-CSRF-Token": csrf}
    signed = PreviewAdapter(SECRET)
    try:
        with TestClient(app, base_url="https://testserver") as client:
            client.cookies.set(COOKIE, token)

            def post(body, suffix=query, valid=True):
                raw = json.dumps(body, sort_keys=True).encode()
                return client.post(
                    path + suffix,
                    content=raw,
                    headers={
                        **headers,
                        "X-Channel-Signature": signed.sign(raw) if valid else "a" * 64,
                    },
                )

            body = event(account)
            assert post(body, valid=False).status_code == 403
            assert post(event(foreign_account)).status_code == 404
            assert post(body, f"?tenant={foreign}&branch={foreign_branch}").status_code == 404
            assert post(body, f"?tenant={scope.tenant_id}&branch={ungranted}").status_code == 404
            first = post(body)
            assert first.status_code == 200 and not first.json()["replay"]
            replay = post(body)
            assert replay.json()["replay"] and replay.json()["id"] == first.json()["id"]
            assert post({**body, "kind": "opt_out"}).status_code == 409
            assert post({**event(account), "kind": "opt_out"}).status_code == 200
            assert post(event(account)).status_code == 200
            rows = client.get("/v1/channels/preview/queue" + query).json()
            assert len(rows) == 3
            assert all(row["opted_out"] and row["human_takeover"] for row in rows)
            with owner.begin() as conn:
                conn.execute(
                    update(channel_connections)
                    .where(channel_connections.c.id == connection)
                    .values(status="disabled")
                )
            assert post(event(account)).status_code == 404
            assert len(client.get("/v1/channels/preview/queue" + query).json()) == 3
        with owner.begin() as conn:
            assert (
                len(conn.execute(select(inbox).where(inbox.c.connection_id == connection)).all())
                == 3
            )
    finally:
        with owner.begin() as conn:
            for table in (outbox, inbox, conversation, channel_connections):
                conn.execute(delete(table).where(table.c.tenant_id.in_([scope.tenant_id, foreign])))
