import asyncio
from unittest.mock import MagicMock, patch

from httpx import ASGITransport, AsyncClient
from sqlalchemy.exc import OperationalError

from app.main import app


def request(path: str):
    async def send():
        async with AsyncClient(
            transport=ASGITransport(app=app), base_url="http://testserver"
        ) as client:
            return await client.get(path)

    return asyncio.run(send())


def test_database_healthy():
    engine = MagicMock()
    with patch("app.main.get_engine", return_value=engine):
        response = request("/health/ready")
    assert response.status_code == 200
    assert response.json() == {"status": "ok"}
    query = engine.connect.return_value.__enter__.return_value.execute.call_args.args[0]
    assert str(query) == "SELECT 1"


def test_database_down_is_safe_and_liveness_is_independent(caplog):
    error = OperationalError("SELECT 1", {}, Exception("fake-sensitive-value"))
    with patch("app.main.get_engine", side_effect=error):
        response = request("/health/ready")
        assert request("/health/live").status_code == 200
    assert response.status_code == 503
    assert response.json() == {"status": "unavailable"}
    assert "fake-sensitive-value" not in response.text
    assert "fake-sensitive-value" not in caplog.text


def test_missing_database_settings():
    with patch("app.main.get_engine", side_effect=ValueError("configuration unavailable")):
        response = request("/health/ready")
    assert response.status_code == 503
