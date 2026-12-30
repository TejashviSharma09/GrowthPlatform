import asyncio
from decimal import Decimal
from unittest.mock import patch

import pytest
from pydantic import ValidationError

from app.core.settings import Settings
from app.main import app


def test_safe_defaults():
    settings = Settings(_env_file=None)
    assert settings.outbound_mode == "disabled"
    assert settings.max_daily_sends == 0
    assert settings.ai_provider == "disabled"
    assert settings.ai_daily_budget == Decimal(0)


def test_fake_mode_and_zero_decimal_budget_from_env(monkeypatch):
    monkeypatch.setenv("AI_PROVIDER", "fake")
    monkeypatch.setenv("OUTBOUND_MODE", "fake")
    monkeypatch.setenv("MAX_DAILY_SENDS", "0")
    monkeypatch.setenv("AI_DAILY_BUDGET", "0")
    settings = Settings(_env_file=None)
    assert settings.outbound_mode == settings.ai_provider == "fake"
    assert settings.max_daily_sends == settings.ai_daily_budget == 0


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("app_env", "production"),
        ("outbound_mode", "live"),
        ("max_daily_sends", 1),
        ("ai_provider", "openai"),
        ("ai_daily_budget", "0.01"),
        ("public_origin", "https://example.com"),
        ("redis_url", "redis://fake"),
        ("qdrant_url", "https://fake"),
        ("openai_api_key", "fake-secret"),
        ("deepseek_api_key", "fake-secret"),
        ("meta_app_secret", "fake-secret"),
        ("razorpay_webhook_secret", "fake-secret"),
    ],
)
def test_unsupported_mode_or_credentials_fail_closed(field, value):
    with pytest.raises(ValidationError) as exc:
        Settings(_env_file=None, **{field: value})
    assert "fake-secret" not in str(exc.value)


def test_startup_rejects_invalid_policy():
    def invalid_settings():
        return Settings(_env_file=None, outbound_mode="live")

    async def start():
        async with app.router.lifespan_context(app):
            pytest.fail("invalid settings allowed startup")

    with patch("app.main.get_settings", side_effect=invalid_settings):
        with pytest.raises(ValidationError):
            asyncio.run(start())
