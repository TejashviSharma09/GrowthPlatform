from dataclasses import replace
from uuid import uuid4

import pytest
from fastapi import HTTPException
from fastapi.testclient import TestClient

from app.core.database import get_session
from app.main import app
from app.modules.identity.scope import Action, Scope
from app.modules.security.boundaries import (
    JobEnvelope,
    Resource,
    SyntheticDeletionStore,
    cache_key,
    sign_file_reference,
    vector_filter,
    verify_file_reference,
)


def test_cache_vector_file_and_job_boundaries():
    a = Scope(*(uuid4() for _ in range(4)), "owner", 1)
    b = replace(a, tenant_id=uuid4(), branch_id=uuid4(), membership_id=uuid4())
    r = Resource(a.tenant_id, a.branch_id, uuid4(), 1)
    other = replace(r, tenant_id=b.tenant_id, branch_id=b.branch_id)
    assert cache_key("local", a, r) != cache_key("local", b, other)
    assert cache_key("local", a, r) != cache_key("local", replace(a, access_version=2), r)
    assert vector_filter(a, r)["must"][0]["match"]["value"] == str(a.tenant_id)
    with pytest.raises(HTTPException):
        vector_filter(b, r)
    key = b"x" * 32
    signature = sign_file_reference(key, a, r, 300, 1)
    assert verify_file_reference(key, a, r, 300, 1, signature)
    assert not verify_file_reference(key, b, other, 300, 1, signature)
    assert not verify_file_reference(key, a, r, 300, 300, signature)
    assert not verify_file_reference(key, a, r, 300, 1, "0" * 64)
    job = JobEnvelope(uuid4(), a.tenant_id, a.branch_id, a.membership_id, 1, Action.ROUTE_LEAD)
    job.authorize_execution(a, consent=True)
    with pytest.raises(PermissionError):
        job.authorize_execution(replace(a, access_version=2), consent=True)
    with pytest.raises(PermissionError):
        job.authorize_execution(a, consent=False)


def test_synthetic_deletion_reapplies_after_restore():
    a = Scope(*(uuid4() for _ in range(4)), "owner", 1)
    r = Resource(a.tenant_id, a.branch_id, uuid4(), 1)
    other = replace(r, tenant_id=uuid4())
    store = SyntheticDeletionStore()
    for name in store.SURFACES:
        store.records[name].update({r, other, replace(r, version=2)})
    store.delete(a, r)
    assert all(value == {other} for value in store.records.values())
    for name in store.SURFACES:
        store.records[name].add(r)
    store.reapply()
    assert all(value == {other} for value in store.records.values())


def test_api_headers_and_host_rejection():
    app.dependency_overrides[get_session] = lambda: None
    try:
        with TestClient(app, base_url="https://testserver") as client:
            response = client.get("/health/live")
            assert response.headers["cache-control"] == "no-store"
            assert response.headers["x-content-type-options"] == "nosniff"
            assert "frame-ancestors 'none'" in response.headers["content-security-policy"]
            assert client.get("/health/live", headers={"Host": "evil.example"}).status_code == 400
            assert client.post("/auth/login", json={"password": "fake-secret"}).status_code == 422
            assert (
                "fake-secret"
                not in client.post("/auth/login", json={"password": "fake-secret"}).text
            )
    finally:
        app.dependency_overrides.pop(get_session, None)
