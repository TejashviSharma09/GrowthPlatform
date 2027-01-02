from decimal import Decimal
from functools import lru_cache
from pathlib import Path
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, Field, SecretStr, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict
from sqlalchemy.engine import URL, make_url
from sqlalchemy.exc import ArgumentError

ROOT = Path(__file__).resolve().parents[3]


class DemoSite(BaseModel):
    tenant_id: UUID
    branch_id: UUID
    title: str = Field(min_length=1, max_length=100)
    pack: Literal["salon", "gym"]


class Settings(BaseSettings):
    """Local/test only. Production configuration is not supported yet."""

    model_config = SettingsConfigDict(
        env_file=ROOT / ".env",
        env_file_encoding="utf-8",
        extra="ignore",
        hide_input_in_errors=True,
    )

    app_env: Literal["local", "test"] = "local"
    public_origin: Literal["http://127.0.0.1:3000", "http://localhost:3000"] = (
        "http://127.0.0.1:3000"
    )
    demo_sites: dict[str, DemoSite] = Field(default_factory=dict)
    outbound_mode: Literal["disabled", "fake"] = "disabled"
    fake_channel_secret: SecretStr | None = None
    preview_daily_cap: int = Field(default=0, ge=0, le=100)
    preview_dispatch_enabled: bool = False
    max_daily_sends: int = Field(default=0, ge=0, le=0)
    ai_provider: Literal["disabled", "fake"] = "disabled"
    ai_daily_budget: Decimal = Field(default=Decimal("0"), ge=0, le=0)
    redis_url: SecretStr | None = None
    qdrant_url: SecretStr | None = None
    qdrant_api_key: SecretStr | None = None
    embedding_model: str | None = None
    openai_api_key: SecretStr | None = None
    deepseek_api_key: SecretStr | None = None
    meta_app_secret: SecretStr | None = None
    whatsapp_verify_token: SecretStr | None = None
    razorpay_webhook_secret: SecretStr | None = None
    checkout_mode: Literal["disabled", "fake"] = "disabled"
    fake_checkout_secret: SecretStr | None = None

    local_db_password: SecretStr | None = None
    database_url: SecretStr | None = None
    migration_database_url: SecretStr | None = None

    @model_validator(mode="after")
    def reject_live_integrations(self) -> "Settings":
        for name in (
            "redis_url",
            "qdrant_url",
            "qdrant_api_key",
            "embedding_model",
            "openai_api_key",
            "deepseek_api_key",
            "meta_app_secret",
            "whatsapp_verify_token",
            "razorpay_webhook_secret",
        ):
            value = getattr(self, name)
            if isinstance(value, SecretStr):
                value = value.get_secret_value()
            if value:
                raise ValueError(f"{name} is not enabled in the local foundation")
        if self.fake_channel_secret is not None and (
            self.outbound_mode != "fake" or len(self.fake_channel_secret.get_secret_value()) < 32
        ):
            raise ValueError("Channel preview requires fake mode and a local signing secret")
        if (self.preview_dispatch_enabled or self.preview_daily_cap) and (
            self.outbound_mode != "fake" or self.fake_channel_secret is None
        ):
            raise ValueError("Preview dispatch requires fake channel configuration")
        if self.checkout_mode == "fake":
            secret = self.fake_checkout_secret
            if secret is None or len(secret.get_secret_value()) < 32:
                raise ValueError("Fake checkout requires an explicit local signing secret")
        elif self.fake_checkout_secret is not None:
            raise ValueError("Fake checkout secret requires fake checkout mode")
        return self

    def db_url(self, *, migration: bool = False) -> URL:
        configured = self.migration_database_url if migration else self.database_url
        if configured is not None:
            try:
                url = make_url(configured.get_secret_value())
            except (ArgumentError, ValueError):
                raise ValueError("Invalid local database URL") from None
        else:
            raise ValueError("Local database configuration is missing")
        if (
            url.drivername != "postgresql+psycopg"
            or url.host not in {"127.0.0.1", "localhost", "::1"}
            or not url.database
            or url.username != ("growth_migrator" if migration else "growth_app")
            or not url.password
            or url.query
        ):
            raise ValueError("Expected a local PostgreSQL URL with the dedicated database identity")
        return url


@lru_cache
def get_settings() -> Settings:
    return Settings()
