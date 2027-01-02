from datetime import UTC, datetime, timedelta
from uuid import uuid4

import pytest
from pydantic import ValidationError

from app.core.settings import Settings
from app.modules.channels.dispatch import outcome


def test_simulated_delivery_retry_and_ambiguous():
    now = datetime.now(UTC)
    key = uuid4()
    state, reason, due, ref = outcome("success", 1, key, now)
    assert (state, reason, due, ref) == (
        "simulated",
        "preview_receipt",
        now,
        f"demo-message-{key.hex}",
    )
    for attempt in (1, 2):
        state, reason, due, ref = outcome("transient", attempt, key, now)
        assert state == "retry" and reason == "temporary_failure" and ref is None
        assert (
            timedelta(seconds=15 * 2 ** (attempt - 1))
            <= due - now
            <= timedelta(seconds=15 * 2 ** (attempt - 1) + 6)
        )
    assert outcome("transient", 3, key, now)[:2] == ("failed", "retry_exhausted")
    assert outcome("ambiguous", 1, key, now)[:2] == ("review", "ambiguous_delivery")
    assert outcome("invalid_credentials", 1, key, now)[0] == "failed"
    assert outcome("rejected", 1, key, now)[0] == "failed"


def test_dispatch_settings_fail_closed():
    with pytest.raises(ValidationError):
        Settings(_env_file=None, preview_dispatch_enabled=True)
    settings = Settings(
        _env_file=None,
        outbound_mode="fake",
        fake_channel_secret="x" * 32,
        preview_dispatch_enabled=True,
        preview_daily_cap=3,
    )
    assert settings.max_daily_sends == 0
    assert settings.preview_daily_cap == 3
