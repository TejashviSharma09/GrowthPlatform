"""PostgreSQL acceptance scenarios using synthetic catalogue and restricted API role."""

import json
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime, timedelta
from types import SimpleNamespace
from uuid import UUID, uuid4

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import delete, select, update
from test_catalogue import catalogue_fixture, db_only  # noqa: F401

from app.core.settings import Settings
from app.main import app
from app.modules.bookings.models import booking_event, payment_attempt, refund, reservation
from app.modules.capacity.models import allocation, resource, seat_claim, shared_session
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
from app.modules.payments import routes as payment_routes
from app.modules.payments.gateway import FakeGateway
from app.modules.payments.models import payment_inbox, receipt, review_case
from app.modules.quotes.models import quote_version

TEST_SECRET = "synthetic-only-local-signature-fixture"


@pytest.fixture
def phase4(catalogue_fixture, monkeypatch):  # noqa: F811
    owner, scope, ba2, other, bb, token = catalogue_fixture
    csrf = new_token()
    settings = Settings(
        checkout_mode="fake",
        fake_checkout_secret=TEST_SECRET,
        demo_sites={
            "studio-test": {
                "tenant_id": scope.tenant_id,
                "branch_id": scope.branch_id,
                "title": "Synthetic salon",
                "pack": "salon",
            }
        },
    )
    monkeypatch.setattr(site, "get_settings", lambda: settings)
    monkeypatch.setattr(payment_routes, "get_settings", lambda: settings)
    headers = {"Origin": settings.public_origin, "X-CSRF-Token": csrf}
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
    try:
        with TestClient(app, base_url="https://testserver") as client:
            client.cookies.set(COOKIE, token)
            yield SimpleNamespace(
                client=client,
                owner=owner,
                scope=scope,
                headers=headers,
                query=f"?tenant={scope.tenant_id}&branch={scope.branch_id}",
                foreign_query=f"?tenant={other}&branch={bb}",
                other_branch_query=f"?tenant={scope.tenant_id}&branch={ba2}",
                gateway=FakeGateway(TEST_SECRET),
            )
    finally:
        with owner.begin() as conn:
            for table in (
                review_case,
                receipt,
                payment_inbox,
                refund,
                payment_attempt,
                seat_claim,
                allocation,
                booking_event,
                reservation,
                shared_session,
                resource,
                quote_version,
                crm_outbox,
                lead_activity,
                lead,
                marketing_consent,
                customer_request,
            ):
                conn.execute(delete(table).where(table.c.tenant_id.in_([scope.tenant_id, other])))


def post(ctx, path, data):
    return ctx.client.post(path + ctx.query, json=data, headers=ctx.headers)


def patch(ctx, path, data):
    return ctx.client.patch(path + ctx.query, json=data, headers=ctx.headers)


def good(response, status=200):
    assert response.status_code == status, response.status_code
    return response.json()


def booking(ctx, mode, starts, ends, *, deposit=2000):
    offers = good(ctx.client.get("/v1/public/offers?site=studio-test"))["offers"]
    haircut = next(o for o in offers if o["slug"] == "haircut")
    request = good(
        ctx.client.post(
            "/v1/public/requests?site=studio-test",
            headers={**ctx.headers, "Idempotency-Key": str(uuid4())},
            json={
                "offer_revision": haircut["revision_id"],
                "form_revision": haircut["form_revision"],
                "contact": {"email": f"test-{uuid4().hex}@example.com"},
            },
        ),
        201,
    )
    leads = good(ctx.client.get("/v1/leads" + ctx.query))
    request_id = next(
        row["request_id"] for row in leads if row["reference"] == request["reference"]
    )
    quote = good(
        post(
            ctx,
            f"/v1/quotes/{request_id}",
            {
                "operation_key": str(uuid4()),
                "expected_version": 0,
                "quantity": 1,
                "deposit_bps": deposit,
                "cancellation_terms": "manual_review",
                "expires_at": (datetime.now(UTC) + timedelta(days=2)).isoformat(),
            },
        ),
        201,
    )
    path = f"/v1/quotes/{quote['id']}"
    good(patch(ctx, path, {"status": "sent"}))
    good(patch(ctx, path, {"status": "accepted", "acceptance_ref": "synthetic"}))
    body = {
        "quote_id": quote["id"],
        "operation_key": str(uuid4()),
        "mode": mode,
        "starts_at": starts.isoformat(),
        "ends_at": ends.isoformat(),
        "venue_timezone": "Asia/Kolkata",
    }
    result = good(post(ctx, "/v1/reservations", body), 201)
    assert good(post(ctx, "/v1/reservations", body), 201)["id"] == result["id"]
    assert (
        post(
            ctx, "/v1/reservations", {**body, "mode": "manual" if mode != "manual" else "shared"}
        ).status_code
        == 409
    )
    return result


def interval():
    start = datetime.now(UTC) + timedelta(hours=4)
    return start, start + timedelta(minutes=30)


def session(ctx, starts, ends):
    return good(
        post(
            ctx,
            "/v1/capacity/sessions",
            {
                "label": f"trial-{uuid4().hex}",
                "starts_at": starts.isoformat(),
                "ends_at": ends.isoformat(),
                "capacity": 1,
            },
        ),
        201,
    )


def claim(ctx, b, **data):
    return post(
        ctx,
        f"/v1/capacity/{b['id']}/hold",
        {
            "expected_version": b["version"],
            **data,
        },
    )


def checkout(ctx, b, operation_key=None):
    return post(
        ctx,
        "/v1/payments/checkout",
        {
            "operation_key": operation_key or str(uuid4()),
            "reservation_id": b["id"],
        },
    )


def signed_event(ctx, event, *, valid=True):
    raw = json.dumps(event, sort_keys=True, separators=(",", ":")).encode()
    return ctx.client.post(
        "/v1/payments/events" + ctx.query,
        content=raw,
        headers={
            **ctx.headers,
            "Content-Type": "application/json",
            "X-Demo-Signature": ctx.gateway.sign(raw) if valid else "0" * 64,
        },
    )


def event_for(order, **changes):
    return {
        "event_id": str(uuid4()),
        "kind": "captured",
        "merchant_ref": order["merchant_ref"],
        "order_ref": order["order_ref"],
        "payment_ref": f"demo-pay-{uuid4().hex}",
        "amount_minor": order["amount_minor"],
        "currency": "INR",
        **changes,
    }


def db_rows(ctx, table):
    with ctx.owner.connect() as conn:
        return [
            dict(row)
            for row in conn.execute(
                select(table).where(table.c.tenant_id == ctx.scope.tenant_id)
            ).mappings()
        ]


@db_only
def test_manual_booking_and_cross_scope(phase4):
    ctx = phase4
    start, end = interval()
    b = booking(ctx, "manual", start, end)
    path = f"/v1/reservations/{b['id']}"
    assert patch(ctx, path, {"expected_version": 1, "status": "confirmed"}).status_code == 422
    assert (
        ctx.client.patch(
            path + ctx.foreign_query,
            json={"expected_version": 1, "status": "cancelled"},
            headers=ctx.headers,
        ).status_code
        == 404
    )
    assert ctx.client.get("/v1/reservations" + ctx.other_branch_query).status_code == 404
    confirmed = good(
        patch(
            ctx,
            path,
            {
                "expected_version": 1,
                "status": "confirmed",
                "external_ref": "diary-test",
            },
        )
    )
    assert confirmed["status"] == "confirmed"
    cancelled = good(patch(ctx, path, {"expected_version": 2, "status": "cancelled"}))
    assert cancelled["status"] == "cancelled"
    assert patch(ctx, path, {"expected_version": 2, "status": "cancelled"}).status_code == 409
    journal = sorted(db_rows(ctx, booking_event), key=lambda r: r["version"])
    assert [r["status"] for r in journal] == ["requested", "confirmed", "cancelled"]


@db_only
def test_last_shared_slot_race_and_release(phase4):
    ctx = phase4
    start, end = interval()
    slot = session(ctx, start, end)
    bookings = [booking(ctx, "shared", start, end, deposit=0) for _ in range(2)]
    with ThreadPoolExecutor(max_workers=2) as pool:
        results = list(pool.map(lambda b: claim(ctx, b, session_id=slot["id"]), bookings))
    assert sorted(r.status_code for r in results) == [200, 409]
    winner = next(r.json() for r in results if r.status_code == 200)
    loser = next(b for b in bookings if b["id"] != winner["id"])
    assert db_rows(ctx, shared_session)[0]["reserved"] == 1
    confirmed = good(
        post(
            ctx,
            f"/v1/capacity/{winner['id']}/confirm",
            {
                "expected_version": winner["version"],
            },
        )
    )
    assert confirmed["status"] == "confirmed"
    good(
        patch(
            ctx,
            f"/v1/reservations/{winner['id']}",
            {
                "expected_version": confirmed["version"],
                "status": "cancelled",
            },
        )
    )
    assert db_rows(ctx, shared_session)[0]["reserved"] == 0
    assert good(claim(ctx, loser, session_id=slot["id"]))["status"] == "held"
    assert sum(row["active"] for row in db_rows(ctx, seat_claim)) == 1


@db_only
def test_exclusive_multi_resource_cleanup_and_conflict(phase4):
    ctx = phase4
    start, end = interval()
    chair = good(
        post(ctx, "/v1/capacity/resources", {"label": "chair", "cleanup_minutes": 15}), 201
    )
    staff = good(post(ctx, "/v1/capacity/resources", {"label": "staff", "cleanup_minutes": 0}), 201)
    first = booking(ctx, "exclusive", start, end)
    second = booking(ctx, "exclusive", end, end + timedelta(minutes=30))
    good(claim(ctx, first, resource_ids=[chair["id"]]))
    assert claim(ctx, second, resource_ids=[chair["id"], staff["id"]]).status_code == 409
    assert len(db_rows(ctx, allocation)) == 1
    # Multi-resource rollback must leave the independent staff resource available.
    good(claim(ctx, second, resource_ids=[staff["id"]]))
    assert len(db_rows(ctx, allocation)) == 2


@db_only
def test_checkout_twenty_retries_and_event_order_refunds(phase4):
    ctx = phase4
    start, end = interval()
    slot = session(ctx, start, end)
    b = booking(ctx, "shared", start, end)
    held = good(claim(ctx, b, session_id=slot["id"]))
    key = str(uuid4())
    with ThreadPoolExecutor(max_workers=4) as pool:
        responses = list(pool.map(lambda _: checkout(ctx, held, key), range(20)))
    orders = [good(r, 201) for r in responses]
    order = orders[0]
    assert {x["attempt_id"] for x in orders} == {order["attempt_id"]}
    assert len(db_rows(ctx, payment_attempt)) == 1
    event = event_for(order)
    assert signed_event(ctx, event, valid=False).status_code == 403
    assert (
        good(
            signed_event(
                ctx, {**event, "event_id": str(uuid4()), "amount_minor": event["amount_minor"] + 1}
            )
        )["result"]
        == "review"
    )
    assert (
        good(
            signed_event(ctx, {**event, "event_id": str(uuid4()), "merchant_ref": "wrong-merchant"})
        )["result"]
        == "review"
    )
    assert db_rows(ctx, receipt) == []
    with ThreadPoolExecutor(max_workers=4) as pool:
        callbacks = list(pool.map(lambda _: signed_event(ctx, event), range(20)))
    verified = [good(r) for r in callbacks]
    assert all(r["result"] == "applied" for r in verified)
    assert sum(not r["replay"] for r in verified) == 1
    assert good(signed_event(ctx, {**event, "event_id": str(uuid4())}))["result"] == "ignored"
    assert signed_event(ctx, {**event, "amount_minor": 1}).status_code == 409
    assert (
        good(signed_event(ctx, {**event, "event_id": str(uuid4()), "kind": "pending"}))["result"]
        == "ignored"
    )
    assert len(db_rows(ctx, receipt)) == 1
    assert db_rows(ctx, reservation)[0]["status"] == "confirmed"
    assert db_rows(ctx, payment_attempt)[0]["status"] == "captured"
    amount = order["amount_minor"]
    refund_body = {
        "payment_id": order["attempt_id"],
        "operation_key": str(uuid4()),
        "amount_minor": amount // 2,
    }
    r = good(post(ctx, "/v1/payments/refunds", refund_body), 201)
    assert good(post(ctx, "/v1/payments/refunds", refund_body), 201)["id"] == r["id"]
    assert (
        post(
            ctx,
            "/v1/payments/refunds",
            {
                **refund_body,
                "operation_key": str(uuid4()),
                "amount_minor": amount,
            },
        ).status_code
        == 409
    )
    path = f"/v1/payments/refunds/{r['id']}"
    assert patch(ctx, path, {"status": "submitted", "expected_version": 1}).status_code == 409
    good(patch(ctx, path, {"status": "approved", "expected_version": 1}))
    submitted = good(patch(ctx, path, {"status": "submitted", "expected_version": 2}))
    refund_event = {
        **event,
        "event_id": str(uuid4()),
        "kind": "refund_settled",
        "amount_minor": refund_body["amount_minor"],
        "refund_ref": submitted["external_ref"],
    }
    assert good(signed_event(ctx, refund_event))["result"] == "applied"
    assert (
        good(signed_event(ctx, {**refund_event, "event_id": str(uuid4())}))["result"] == "ignored"
    )
    assert db_rows(ctx, refund)[0]["status"] == "settled"
    assert db_rows(ctx, review_case)


@db_only
def test_capture_after_hold_expiry(phase4):
    ctx = phase4
    start, end = interval()
    slot = session(ctx, start, end)
    held = good(claim(ctx, booking(ctx, "shared", start, end), session_id=slot["id"]))
    order = good(checkout(ctx, held), 201)
    # Controlled fixture-only time acceleration: maintenance role edits the deadline.
    with ctx.owner.begin() as conn:
        conn.execute(
            update(reservation)
            .where(reservation.c.id == UUID(held["id"]))
            .values(hold_until=datetime.now(UTC) - timedelta(seconds=1))
        )
    assert good(signed_event(ctx, event_for(order)))["result"] == "review"
    assert db_rows(ctx, reservation)[0]["status"] == "expired"
    assert db_rows(ctx, shared_session)[0]["reserved"] == 0
    assert len(db_rows(ctx, receipt)) == 1
    assert db_rows(ctx, review_case)[0]["reason"] == "late_capture"
    assert good(post(ctx, "/v1/capacity/expire", {}))["expired"] == 0


@db_only
def test_cancellation_races_capture(phase4):
    ctx = phase4
    start, end = interval()
    slot = session(ctx, start, end)
    held = good(claim(ctx, booking(ctx, "shared", start, end), session_id=slot["id"]))
    order = good(checkout(ctx, held), 201)
    path = f"/v1/reservations/{held['id']}"
    with ThreadPoolExecutor(max_workers=2) as pool:
        cancel = pool.submit(
            patch,
            ctx,
            path,
            {
                "expected_version": held["version"],
                "status": "cancelled",
            },
        )
        capture = pool.submit(signed_event, ctx, event_for(order))
        assert cancel.result().status_code in {200, 409}
        assert capture.result().status_code == 200
    final = db_rows(ctx, reservation)[0]
    if final["status"] == "confirmed":
        good(patch(ctx, path, {"expected_version": final["version"], "status": "cancelled"}))
    else:
        assert final["status"] == "cancelled"
        assert db_rows(ctx, review_case)
    assert db_rows(ctx, shared_session)[0]["reserved"] == 0
    assert len(db_rows(ctx, receipt)) == 1
    assert sum(row["status"] == "cancelled" for row in db_rows(ctx, booking_event)) == 1
