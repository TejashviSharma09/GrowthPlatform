"""Failure rehearsals use existing fake providers and disposable DB fixtures."""

from dataclasses import replace
from uuid import uuid4

import httpx
import pytest
from sqlalchemy import update
from test_catalogue import catalogue_fixture, db_only  # noqa: F401
from test_phase4_acceptance import good, patch, phase4  # noqa: F401

from app.core.settings import Settings
from app.modules.ai import routes
from app.modules.ai.foundation import CallBudget, ChatProvider, generate
from app.modules.crm import site
from app.modules.identity.models import memberships, users
from app.modules.identity.scope import Action
from app.modules.security.boundaries import JobEnvelope


def test_provider_timeout_falls_back_without_spending_again():
    def timeout(request):
        raise httpx.ReadTimeout("synthetic timeout", request=request)

    provider = ChatProvider(
        "openai", "synthetic", "synthetic", enabled=True, transport=httpx.MockTransport(timeout)
    )
    try:
        budget = CallBudget(calls=1)
        result = generate([provider], "synthetic", budget)
        assert result.draft.handoff and result.usage.provider == "fake"
        assert budget.calls == 0
    finally:
        provider.close()


@pytest.mark.parametrize("pack", ["salon", "gym"])
@db_only
def test_disabled_ai_lead_to_report(phase4, monkeypatch, pack):  # noqa: F811
    ctx = phase4
    # The fixture supplies both packs; give the gym branch to the authorized
    # member only within this test, then remove the grant before fixture teardown.
    from sqlalchemy import delete, insert

    from app.modules.identity.models import branch_grants

    branch = ctx.scope.branch_id
    if pack == "gym":
        from urllib.parse import parse_qs
        from uuid import UUID

        branch = UUID(parse_qs(ctx.other_branch_query[1:])["branch"][0])
        with ctx.owner.begin() as conn:
            conn.execute(
                insert(branch_grants).values(
                    tenant_id=ctx.scope.tenant_id,
                    branch_id=branch,
                    membership_id=ctx.scope.membership_id,
                )
            )
    ctx.query = f"?tenant={ctx.scope.tenant_id}&branch={branch}"
    settings = Settings(
        _env_file=None,
        demo_sites={
            "phase8-test": {
                "tenant_id": ctx.scope.tenant_id,
                "branch_id": branch,
                "title": "Synthetic pack",
                "pack": pack,
            }
        },
    )
    monkeypatch.setattr(site, "get_settings", lambda: settings)
    monkeypatch.setattr(routes, "get_settings", lambda: settings)
    try:
        ai = f"/tenants/{ctx.scope.tenant_id}/branches/{branch}/ai/draft"
        assert ctx.client.post(ai, json={"question": "hours?"}).status_code == 503
        catalogue = good(ctx.client.get("/v1/public/offers?site=phase8-test"))
        assert catalogue["pack"] == pack and catalogue["next_contact"]
        offer = catalogue["offers"][0]
        body = {
            "offer_revision": offer["revision_id"],
            "form_revision": offer["form_revision"],
            "contact": {"email": "phase8@example.com"},
        }
        headers = ctx.headers | {"Idempotency-Key": str(uuid4())}
        receipt = good(
            ctx.client.post("/v1/public/requests?site=phase8-test", json=body, headers=headers), 201
        )
        assert (
            good(
                ctx.client.post("/v1/public/requests?site=phase8-test", json=body, headers=headers),
                201,
            )
            == receipt
        )
        row = good(ctx.client.get("/v1/leads" + ctx.query))[0]
        path = "/v1/leads/" + row["id"]
        for version, state in enumerate(("assigned", "contacted", "qualified", "won"), 1):
            payload = {"expected_version": version, "status": state}
            if state == "assigned":
                payload["assignee"] = str(ctx.scope.membership_id)
            elif state == "won":
                payload["outcome_ref"] = "synthetic-completion"
            good(patch(ctx, path, payload))
        with ctx.owner.begin() as conn:
            conn.execute(
                update(memberships)
                .where(memberships.c.id == ctx.scope.membership_id)
                .values(role="owner")
            )
        assert good(ctx.client.get("/v1/reports/lead-funnel" + ctx.query))["counts"]["won"] == 1
        assert ctx.client.get("/v1/leads" + ctx.foreign_query).status_code == 404
        with ctx.owner.begin() as conn:
            conn.execute(
                update(users).where(users.c.id == ctx.scope.user_id).values(status="disabled")
            )
        assert ctx.client.get("/v1/leads" + ctx.query).status_code == 401
        job = JobEnvelope(
            uuid4(), ctx.scope.tenant_id, branch, ctx.scope.membership_id, 1, Action.READ_BRANCH
        )
        with pytest.raises(PermissionError):
            job.authorize_execution(
                replace(ctx.scope, branch_id=branch, access_version=2), consent=True
            )
    finally:
        if pack == "gym":
            with ctx.owner.begin() as conn:
                conn.execute(
                    delete(branch_grants).where(
                        branch_grants.c.branch_id == branch,
                        branch_grants.c.membership_id == ctx.scope.membership_id,
                    )
                )
