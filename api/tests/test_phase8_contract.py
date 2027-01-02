"""Phase 8 public contract and offline policy regression."""

from uuid import uuid4

from fastapi.testclient import TestClient

from app.core.database import get_session
from app.main import app


def test_public_contract_does_not_expose_staff_fields():
    schema = app.openapi()
    for endpoint, status, expected in (
        (
            "estimates",
            "200",
            {
                "offer_revision",
                "form_revision",
                "price_minor",
                "duration_minutes",
                "currency",
                "tax_treatment",
            },
        ),
        ("requests", "201", {"reference", "status", "due_at"}),
    ):
        response = schema["paths"][f"/v1/public/{endpoint}"]["post"]["responses"][status]
        ref = response["content"]["application/json"]["schema"]["$ref"].split("/")[-1]
        assert set(schema["components"]["schemas"][ref]["properties"]) == expected


def test_validation_never_echoes_private_input(monkeypatch):
    monkeypatch.setitem(app.dependency_overrides, get_session, lambda: None)
    with TestClient(app) as client:
        response = client.post(
            "/v1/public/requests?site=synthetic",
            headers={"Idempotency-Key": str(uuid4()), "Origin": "http://127.0.0.1:3000"},
            json={"contact": {"email": "invalid-private-marker"}},
        )
    assert response.status_code == 422
    assert response.json() == {"detail": "Invalid request"}
    assert response.headers["cache-control"] == "no-store"
