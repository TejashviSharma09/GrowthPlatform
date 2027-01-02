"""Intentional schema changes require review of the committed OpenAPI diff."""

import json
from pathlib import Path

from app.main import app


def test_openapi_matches_reviewed_contract():
    expected = json.loads(
        (Path(__file__).resolve().parents[1] / "contracts/openapi.json").read_text()
    )
    assert app.openapi() == expected
