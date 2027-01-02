from datetime import UTC, datetime
from uuid import uuid4

from sqlalchemy import delete
from test_catalogue import catalogue_fixture, db_only  # noqa: F401
from test_phase4_acceptance import booking, good, interval, phase4, post  # noqa: F401

from app.modules.operations.models import outcome


@db_only
def test_reconcile_replay_and_correction(phase4):  # noqa: F811
    ctx = phase4
    try:
        booking(ctx, "manual", *interval())
        endpoint = "/v1/operations/ledger"
        assert good(post(ctx, endpoint + "/reconcile", {}))["inserted"] >= 2
        assert good(post(ctx, endpoint + "/reconcile", {}))["inserted"] == 0
        rows = good(ctx.client.get(endpoint + ctx.query))
        lead_id = next(r["lead_id"] for r in rows if r["event_type"] == "lead.created")
        data = {
            "lead_id": lead_id,
            "source_ref": str(uuid4()),
            "occurred_at": datetime.now(UTC).isoformat(),
            "event_type": "gym.trial_attended",
        }
        event = good(post(ctx, endpoint + "/pack-event", data))["id"]
        assert good(post(ctx, endpoint + "/pack-event", data))["id"] == event
        good(post(ctx, endpoint + "/" + event + "/reverse", {}))
        good(post(ctx, endpoint + "/" + event + "/reverse", {}))
        rows = good(ctx.client.get(endpoint + ctx.query))
        assert sum(r["event_type"] == "event.reversed" for r in rows) == 1
        assert ctx.client.get(endpoint + ctx.foreign_query).status_code == 404
    finally:
        with ctx.owner.begin() as conn:
            conn.execute(delete(outcome).where(outcome.c.tenant_id == ctx.scope.tenant_id))
