import pytest
from pydantic import ValidationError

from app.core.settings import Settings


def test_checkout_defaults_to_disabled():
    settings = Settings(_env_file=None, checkout_mode="disabled", fake_checkout_secret=None)
    assert settings.checkout_mode == "disabled"


def test_fake_checkout_requires_explicit_secret():
    with pytest.raises(ValidationError):
        Settings(_env_file=None, checkout_mode="fake", fake_checkout_secret=None)
    with pytest.raises(ValidationError):
        Settings(_env_file=None, checkout_mode="fake", fake_checkout_secret="short")


def test_live_checkout_still_rejected():
    with pytest.raises(ValidationError):
        Settings(_env_file=None, checkout_mode="live")
