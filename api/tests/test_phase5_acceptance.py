"""Synthetic PostgreSQL exit rehearsal, never calls a provider."""

import json
from datetime import UTC, datetime, timedelta
from uuid import UUID, uuid4

from sqlalchemy import delete, insert, select, update
from test_catalogue import catalogue_fixture, db_only  # noqa: F401
from test_phase4_acceptance import booking, good, interval, patch, phase4  # noqa: F401

from app.core.settings import Settings
from app.modules.bookings.models import reservation
from app.modules.catalogue.models import branch_offer
from app.modules.channels import dispatch, routes
from app.modules.channels.adapter import PreviewAdapter
from app.modules.channels.delivery_models import control, delivery, delivery_event, permission
from app.modules.channels.models import conversation, inbox, outbox
from app.modules.crm import site
from app.modules.feedback import routes as feedback_routes
from app.modules.feedback.models import feedback, review
from app.modules.identity.models import channel_connections, memberships
from app.modules.social import routes as social_routes
from app.modules.social.models import campaign, comment, event_log, metric
from app.modules.whatsapp.models import setup
from app.modules.whatsapp.routes import FLAGS

SECRET = "synthetic-phase-five-acceptance-key"


@db_only
def test_phase5_operator_rehearsal(phase4, monkeypatch):  # noqa: F811
    ctx = phase4
    scope = ctx.scope
    settings = Settings(
        _env_file=None,
        outbound_mode="fake",
        fake_channel_secret=SECRET,
        preview_dispatch_enabled=True,
        preview_daily_cap=10,
        demo_sites={
            "studio-test": {
                "tenant_id": scope.tenant_id,
                "branch_id": scope.branch_id,
                "title": "Synthetic salon",
                "pack": "salon",
            }
        },
    )
    for module in (routes, dispatch, social_routes, feedback_routes, site):
        monkeypatch.setattr(module, "get_settings", lambda: settings)
    monkeypatch.setattr(dispatch, "next_open", lambda now: now)
    accounts = {kind: f"demo-{kind}-{uuid4().hex}" for kind in ("wa", "ig", "gbp")}
    with ctx.owner.begin() as conn:
        conn.execute(
            update(memberships).where(memberships.c.id == scope.membership_id).values(role="owner")
        )
        for account in accounts.values():
            conn.execute(
                insert(channel_connections).values(
                    id=uuid4(),
                    tenant_id=scope.tenant_id,
                    branch_id=scope.branch_id,
                    provider="preview",
                    provider_account_id=account,
                    status="active",
                )
            )
        offer_id = conn.execute(
            select(branch_offer.c.offer_id)
            .where(
                branch_offer.c.tenant_id == scope.tenant_id,
                branch_offer.c.branch_id == scope.branch_id,
            )
            .limit(1)
        ).scalar_one()
    prefix = "/v1/channels/preview"
    wa = "/v1/whatsapp/preview"
    social = "/v1/social/preview"
    fb = "/v1/feedback/preview"
    signer = PreviewAdapter(SECRET)

    def call(method, path, payload=None, extra=""):
        return ctx.client.request(
            method, path + ctx.query + extra, json=payload, headers=ctx.headers
        )

    def event(path, payload):
        body = json.dumps(payload, sort_keys=True).encode()
        return ctx.client.post(
            path + ctx.query,
            content=body,
            headers={
                **ctx.headers,
                "X-Channel-Signature": signer.sign(body),
            },
        )

    def message(c, msg):
        return {
            "account_id": accounts["wa"],
            "event_id": "demo-" + uuid4().hex,
            "conversation_ref": c,
            "occurred_at": datetime.now(UTC).isoformat(),
            "message": msg,
        }

    try:
        good(
            call(
                "PUT",
                wa + "/setup",
                {
                    "account_id": accounts["wa"],
                    **dict.fromkeys(FLAGS, True),
                    "evidence": "demo-setup",
                },
            )
        )
        original = message("demo-first", "hours")
        assert not good(event(wa + "/events", original))["replay"]
        assert good(event(wa + "/events", original))["replay"]
        row = good(call("GET", prefix + "/queue"))[0]
        logical = str(uuid4())
        job = good(
            call(
                "POST",
                prefix + f"/outbox/{row['id']}/approve",
                {"logical_key": logical, "purpose": "service"},
            ),
            201,
        )
        assert good(call("POST", prefix + "/dispatch"))["processed"] == 0
        good(call("PUT", prefix + "/tenant-pause", {"paused": False}))
        assert good(call("POST", prefix + "/dispatch"))["processed"] == 1
        assert good(call("GET", prefix + "/deliveries"))[0]["state"] == "simulated"
        assert len(good(call("GET", prefix + f"/deliveries/{job['id']}/history"))) == 2

        good(event(wa + "/events", message("demo-second", "hours")))
        row = good(call("GET", prefix + "/queue"))[0]
        job = good(
            call(
                "POST",
                prefix + f"/outbox/{row['id']}/approve",
                {"logical_key": str(uuid4()), "purpose": "service"},
            ),
            201,
        )
        good(event(wa + "/events", message("demo-second", "please unsubscribe")))
        states = {r["id"]: r["state"] for r in good(call("GET", prefix + "/deliveries"))}
        assert states[job["id"]] == "suppressed"

        now = datetime.now(UTC)
        plan = good(
            call(
                "POST",
                social + "/campaigns",
                {
                    "operation_key": str(uuid4()),
                    "offer_id": str(offer_id),
                    "account_id": accounts["ig"],
                    "platform": "instagram",
                    "format": "photo",
                    "caption": "Synthetic offer",
                    "asset_ref": "demo-photo",
                    "rights_ref": "demo-rights",
                    "language": "en",
                    "site": "studio-test",
                    "keyword": "BRIDAL",
                    "scheduled_at": (now - timedelta(minutes=1)).isoformat(),
                    "expires_at": (now + timedelta(days=1)).isoformat(),
                },
            ),
            201,
        )
        base = social + f"/campaigns/{plan['id']}"
        assert call("POST", base + "/publish-preview").status_code == 409
        good(call("POST", base + "/approve"))
        published = good(call("POST", base + "/publish-preview"))
        data = {
            "account_id": accounts["ig"],
            "post_ref": published["post_ref"],
            "comment_ref": "demo-comment",
            "event_ref": "demo-comment-event",
            "occurred_at": now.isoformat(),
            "kind": "comment",
            "keyword": "BRIDAL",
        }
        assert good(event(base + "/events", data))["action"] == "private_reply_preview"
        assert good(event(base + "/events", data))["replay"]
        assert (
            good(event(base + "/events", {**data, "event_ref": "demo-second-event"}))["action"]
            == "duplicate_comment"
        )
        fact = {"evidence_ref": "demo-visit", "kind": "visit", "value": 1}
        good(call("POST", base + "/metrics", fact))
        assert good(call("POST", base + "/metrics", fact))["replay"]
        assert good(call("GET", base + "/metrics"))["visit"] == 1

        # Create genuine synthetic booking and use offline owner only to simulate
        # elapsed appointment time; normal transition still writes the journal.
        start, end = interval()
        book = booking(ctx, "manual", start, end, deposit=0)
        path = f"/v1/reservations/{book['id']}"
        good(
            patch(
                ctx,
                path,
                {"expected_version": 1, "status": "confirmed", "external_ref": "demo-diary"},
            )
        )
        with ctx.owner.begin() as conn:
            conn.execute(
                update(reservation)
                .where(reservation.c.id == UUID(book["id"]))
                .values(starts_at=now - timedelta(hours=2), ends_at=now - timedelta(hours=1))
            )
        good(patch(ctx, path, {"expected_version": 2, "status": "completed"}))
        href = good(
            call("POST", fb + f"/reservations/{book['id']}/link", extra="&site=studio-test")
        )["path"]
        page = ctx.client.get(href)
        assert page.status_code == 200 and "Private feedback" in page.text
        token = href.split("token=", 1)[1]
        answer = {"token": token, "score": "1", "category": "service"}
        r = ctx.client.post(fb + "/form", data=answer)
        assert r.status_code == 200 and feedback_routes.NEUTRAL in r.text
        assert ctx.client.post(fb + "/form", data=answer).status_code == 200
        assert ctx.client.post(fb + "/form", data={**answer, "score": "5"}).status_code == 409
        low = good(call("GET", fb + "/manager-queue"))
        assert len(low) == 1
        good(call("POST", fb + f"/manager-queue/{low[0]['id']}/resolve"))
        assert good(call("GET", fb + "/manager-queue")) == []

        review_row = good(
            call(
                "POST",
                fb + "/google-reviews",
                {
                    "account_id": accounts["gbp"],
                    "review_ref": "demo-review",
                    "rating": 1,
                },
            ),
            201,
        )
        revpath = fb + f"/google-reviews/{review_row['id']}"
        assert call("POST", revpath + "/publish-preview").status_code == 409
        good(call("POST", revpath + "/approve"))
        assert not good(call("POST", revpath + "/publish-preview"))["published"]
        assert ctx.client.get(fb + "/google-reviews" + ctx.foreign_query).status_code == 404
    finally:
        with ctx.owner.begin() as conn:
            for table in (
                review,
                feedback,
                metric,
                event_log,
                comment,
                campaign,
                setup,
                delivery_event,
                delivery,
                permission,
                control,
                outbox,
                inbox,
                conversation,
                channel_connections,
            ):
                conn.execute(delete(table).where(table.c.tenant_id == scope.tenant_id))
