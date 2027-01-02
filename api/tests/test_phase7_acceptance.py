"""Synthetic Phase 7 exit scenario under the restricted runtime role."""

from datetime import UTC, datetime, timedelta
from uuid import UUID, uuid4

from sqlalchemy import delete, insert, update
from test_catalogue import catalogue_fixture, db_only  # noqa: F401
from test_phase4_acceptance import good, phase4, post  # noqa: F401

from app.modules.crm.models import lead
from app.modules.identity.models import memberships
from app.modules.operations import rule_routes
from app.modules.operations.commercial_models import movement, purchase, stock
from app.modules.operations.models import outcome
from app.modules.operations.rule_models import task


@db_only
def test_phase7_exit(phase4, monkeypatch):  # noqa: F811
    ctx = phase4
    now = datetime.now(UTC)
    base = "/v1/operations"
    try:
        offer = next(
            x
            for x in good(ctx.client.get("/v1/public/offers?site=studio-test"))["offers"]
            if x["slug"] == "haircut"
        )
        for _ in range(10):
            good(
                ctx.client.post(
                    "/v1/public/requests?site=studio-test",
                    headers={**ctx.headers, "Idempotency-Key": str(uuid4())},
                    json={
                        "offer_revision": offer["revision_id"],
                        "form_revision": offer["form_revision"],
                        "contact": {"email": f"phase7-{uuid4().hex}@example.com"},
                    },
                ),
                201,
            )
        leads = good(ctx.client.get("/v1/leads" + ctx.query))
        assert len(leads) == 10
        with ctx.owner.begin() as c:
            for i, row in enumerate(leads):
                ident = UUID(row["id"])
                c.execute(
                    update(lead)
                    .where(lead.c.id == ident)
                    .values(
                        created_at=now - timedelta(days=10), status="qualified" if i < 4 else "lost"
                    )
                )
                kinds = ["lead.qualified"]
                if i < 4:
                    kinds += ["booking.confirmed", "visit.completed" if i < 3 else "visit.no_show"]
                else:
                    kinds += ["lead.lost"]
                visit = uuid4()
                for kind in kinds:
                    c.execute(
                        insert(outcome).values(
                            id=uuid4(),
                            tenant_id=ctx.scope.tenant_id,
                            branch_id=ctx.scope.branch_id,
                            entity_id=visit if kind.startswith(("booking.", "visit.")) else ident,
                            lead_id=ident,
                            event_type=kind,
                            source="synthetic_fixture",
                            source_ref=uuid4(),
                            occurred_at=now - timedelta(days=8 if kind == "lead.qualified" else 2),
                            actor_id=ctx.scope.membership_id,
                            workflow_version=1,
                        )
                    )
        assert ctx.client.get(base + "/owner" + ctx.query).status_code == 403
        with ctx.owner.begin() as c:
            c.execute(
                update(memberships)
                .where(memberships.c.id == ctx.scope.membership_id)
                .values(role="owner")
            )
        good(post(ctx, base + "/ledger/reconcile", {}))
        assert good(post(ctx, base + "/ledger/reconcile", {}))["inserted"] == 0
        report = good(ctx.client.get(base + "/owner" + ctx.query))
        assert report["qualified"] == 10
        assert report["booked"] == 4
        assert report["conversion"]["percent"] == 30
        assert report["no_show"]["percent"] == 25
        assert report["unresolved"]["percent"] == 0
        assert good(ctx.client.get(base + "/manager" + ctx.query))["counts"]["task_approvals"] == 0
        daytime = now.replace(hour=6, minute=0)
        monkeypatch.setattr(rule_routes, "clock", lambda: daytime)
        payload = {
            "lead_id": leads[0]["id"],
            "source_ref": str(uuid4()),
            "occurred_at": (daytime - timedelta(days=2)).isoformat(),
            "event_type": "gym.trial_attended",
        }
        trigger = good(post(ctx, base + "/ledger/pack-event", payload))["id"]
        queued = good(post(ctx, base + "/rules/queue", {"rule": "gym", "trigger_id": trigger}))[
            "id"
        ]
        assert (
            good(post(ctx, base + "/rules/queue", {"rule": "gym", "trigger_id": trigger}))["id"]
            == queued
        )
        good(
            post(
                ctx,
                base + "/ledger/pack-event",
                payload
                | {
                    "source_ref": str(uuid4()),
                    "event_type": "gym.membership_purchased",
                    "occurred_at": (daytime - timedelta(hours=1)).isoformat(),
                },
            )
        )
        result = good(post(ctx, base + "/rules/tasks/" + queued + "/review", {}))
        assert result["status"] == "suppressed"
        assert result["reason"] == "stop_condition"
        commerce = base + "/commercial/inventory"
        product = good(
            post(ctx, commerce + "/products", {"sku": "coffee", "unit": "g", "reorder_at": 25})
        )["id"]
        data = {
            "product_id": product,
            "operation_key": str(uuid4()),
            "batch": "batch1",
            "kind": "opening",
            "quantity": 1,
            "unit": "kg",
        }
        good(post(ctx, commerce + "/movements", data))
        good(post(ctx, commerce + "/movements", data))
        good(
            post(
                ctx,
                commerce + "/movements",
                data
                | {
                    "operation_key": str(uuid4()),
                    "kind": "usage",
                    "quantity": 20,
                    "unit": "g",
                    "servings": 5,
                },
            )
        )
        good(
            post(
                ctx,
                commerce + "/movements",
                data
                | {"operation_key": str(uuid4()), "kind": "count", "quantity": 890, "unit": "g"},
            )
        )
        inventory = good(ctx.client.get(commerce + "/" + product + ctx.query))
        assert inventory["expected_total"] == 900
        assert inventory["batches"][0]["discrepancy"] == -10
        order = good(
            post(
                ctx,
                commerce + "/purchases",
                {"product_id": product, "operation_key": str(uuid4()), "quantity": 1000},
            )
        )["id"]
        assert (
            good(post(ctx, commerce + "/purchases/" + order + "/approve", {}))["ordered"] is False
        )
        assert ctx.client.get(base + "/owner" + ctx.foreign_query).status_code == 404
    finally:
        with ctx.owner.begin() as c:
            for table in (purchase, movement, stock, task, outcome):
                c.execute(delete(table).where(table.c.tenant_id == ctx.scope.tenant_id))


@db_only
def test_loyalty_receipt_refund_and_campaign(phase4):  # noqa: F811
    from test_phase4_acceptance import (
        booking,
        checkout,
        claim,
        db_rows,
        event_for,
        interval,
        patch,
        session,
        signed_event,
    )

    from app.modules.crm.models import marketing_consent
    from app.modules.operations.commercial_models import points, promotion, work_time
    from app.modules.payments.models import receipt

    ctx = phase4
    root = "/v1/operations/commercial"
    try:
        starts, ends = interval()
        slot = session(ctx, starts, ends)
        b = booking(ctx, "shared", starts, ends, deposit=10000)
        held = good(claim(ctx, b, session_id=slot["id"]))
        order = good(checkout(ctx, held), 201)
        event = event_for(order)
        good(signed_event(ctx, event))
        receipt_id = str(db_rows(ctx, receipt)[0]["id"])
        req = good(ctx.client.get("/v1/leads" + ctx.query))[0]["request_id"]
        earn = {"operation_key": str(uuid4()), "receipt_id": receipt_id}
        earned = good(post(ctx, root + "/loyalty/earn", earn))
        assert earned["points"] == 4
        assert good(post(ctx, root + "/loyalty/earn", earn))["id"] == earned["id"]
        assert (
            post(
                ctx,
                root + "/loyalty/earn",
                earn | {"operation_key": str(uuid4()), "referrer_request": req},
            ).status_code
            == 422
        )
        spend = {
            "operation_key": str(uuid4()),
            "customer_request": req,
            "points": 3,
            "kind": "redeemed",
        }
        good(post(ctx, root + "/loyalty/debit", spend))
        assert (
            post(
                ctx, root + "/loyalty/debit", spend | {"operation_key": str(uuid4()), "points": 2}
            ).status_code
            == 409
        )
        refund_body = {
            "payment_id": order["attempt_id"],
            "operation_key": str(uuid4()),
            "amount_minor": order["amount_minor"] // 2,
        }
        refund = good(post(ctx, "/v1/payments/refunds", refund_body), 201)
        path = "/v1/payments/refunds/" + refund["id"]
        good(patch(ctx, path, {"status": "approved", "expected_version": 1}))
        submitted = good(patch(ctx, path, {"status": "submitted", "expected_version": 2}))
        good(
            signed_event(
                ctx,
                event
                | {
                    "event_id": str(uuid4()),
                    "kind": "refund_settled",
                    "amount_minor": refund_body["amount_minor"],
                    "refund_ref": submitted["external_ref"],
                },
            )
        )
        assert good(post(ctx, root + "/loyalty/reconcile", {}))["reversed"] == 1
        assert good(post(ctx, root + "/loyalty/reconcile", {}))["reversed"] == 0
        assert good(ctx.client.get(root + "/loyalty/" + req + ctx.query))["points"] == -3
        with ctx.owner.begin() as c:
            c.execute(
                update(marketing_consent)
                .where(marketing_consent.c.request_id == UUID(req))
                .values(opt_in=True)
            )
            c.execute(
                update(memberships)
                .where(memberships.c.id == ctx.scope.membership_id)
                .values(role="owner")
            )
        data = {
            "operation_key": str(uuid4()),
            "customers": [req],
            "test_customer": req,
            "rights_ref": "synthetic_rights",
            "template_code": "rebook",
            "unit_cost_minor": 20,
            "stop_at": (datetime.now(UTC) + timedelta(days=3)).isoformat(),
        }
        campaign = good(post(ctx, root + "/campaigns", data))
        assert campaign["audience_count"] == 1
        assert good(post(ctx, root + "/campaigns", data))["id"] == campaign["id"]
        path = root + "/campaigns/" + campaign["id"]
        good(post(ctx, path + "/approve", {}))
        with ctx.owner.begin() as c:
            c.execute(
                update(marketing_consent)
                .where(marketing_consent.c.request_id == UUID(req))
                .values(opt_in=False)
            )
        preview = good(post(ctx, path + "/preview", {}))
        assert preview["paused"] and not preview["sent"]
        assert preview["audience"][0]["eligible"] is False
        lead_id = good(ctx.client.get("/v1/leads" + ctx.query))[0]["id"]
        time = {
            "operation_key": str(uuid4()),
            "lead_id": lead_id,
            "minutes": 25,
            "occurred_at": (datetime.now(UTC) - timedelta(minutes=30)).isoformat(),
        }
        ident = good(post(ctx, root + "/staff-time", time))["id"]
        assert good(post(ctx, root + "/staff-time", time))["id"] == ident
        good(post(ctx, "/v1/operations/ledger/reconcile", {}))
        report = good(ctx.client.get("/v1/operations/owner" + ctx.query))
        assert report["staff_minutes"] == 25
        assert report["collections"]["net_minor"] == order["amount_minor"] // 2
    finally:
        with ctx.owner.begin() as c:
            for table in (work_time, promotion, points, outcome):
                c.execute(delete(table).where(table.c.tenant_id == ctx.scope.tenant_id))
