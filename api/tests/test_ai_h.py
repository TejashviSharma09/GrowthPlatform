from uuid import uuid4

import pytest
from fastapi import HTTPException
from sqlalchemy import delete
from test_catalogue import catalogue_fixture, db_only  # noqa: F401
from test_phase4_acceptance import phase4  # noqa: F401

from app.core.settings import Settings
from app.modules.ai import routes
from app.modules.ai.durable import digest, transition
from app.modules.ai.run_models import run


def test_review_state_machine_and_digest():
    assert transition("pending", "approve") == "approved"
    assert transition("approved", "complete") == "completed"
    assert transition("pending", "reject") == "rejected"
    with pytest.raises(HTTPException):
        transition("pending", "complete")
    with pytest.raises(HTTPException):
        transition("rejected", "approve")
    assert digest({"a": 1, "b": 2}) == digest({"b": 2, "a": 1})
    assert digest({"a": 1}) != digest({"a": 2})


@db_only
def test_durable_preview_api(phase4, monkeypatch):  # noqa: F811
    ctx = phase4
    monkeypatch.setattr(
        routes, "get_settings", lambda: Settings(_env_file=None, ai_provider="fake")
    )
    prefix = f"/tenants/{ctx.scope.tenant_id}/branches/{ctx.scope.branch_id}/ai"
    payload = {"question": "haircut price", "offer_slug": "haircut", "operation_key": str(uuid4())}
    try:
        assert ctx.client.post(prefix + "/runs", json=payload).status_code == 403
        response = ctx.client.post(prefix + "/runs", json=payload, headers=ctx.headers)
        assert response.status_code == 200, response.text
        row = response.json()
        assert row["state"] == "pending"
        again = ctx.client.post(prefix + "/runs", json=payload, headers=ctx.headers)
        assert again.json()["id"] == row["id"]
        path = prefix + "/runs/" + row["id"]
        assert ctx.client.get(path).json()["digest"] == row["digest"]
        approval = {"action": "approve", "version": 1, "digest": row["digest"]}
        assert ctx.client.post(path + "/review", json=approval).status_code == 403
        approved = ctx.client.post(path + "/review", json=approval, headers=ctx.headers)
        assert approved.status_code == 200, approved.text
        assert approved.json()["state"] == "approved"
        assert (
            ctx.client.post(path + "/review", json=approval, headers=ctx.headers).json()["version"]
            == 2
        )
    finally:
        with ctx.owner.begin() as conn:
            conn.execute(delete(run).where(run.c.tenant_id == ctx.scope.tenant_id))
