"""Local identity storage. No raw passwords, session or recovery tokens."""

from sqlalchemy import (
    Column,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    String,
    Table,
    Uuid,
)

from app.modules.identity.models import created_at, metadata

credentials = Table(
    "auth_credentials",
    metadata,
    Column("user_id", Uuid, ForeignKey("users.id"), primary_key=True),
    Column("username", String(80), nullable=False, unique=True),
    Column("password_hash", String(200), nullable=False),
    Column("totp_secret", String(64), nullable=False),
    Column("last_totp_step", Integer, nullable=False, server_default="-1"),
)
sessions = Table(
    "auth_sessions",
    metadata,
    Column("token_hash", String(64), primary_key=True),
    Column("user_id", Uuid, ForeignKey("users.id"), nullable=False),
    Column("csrf_hash", String(64), nullable=False),
    Column("expires_at", DateTime(timezone=True), nullable=False),
    created_at(),
    Index("ix_auth_sessions_user", "user_id"),
    Index("ix_auth_sessions_expiry", "expires_at"),
)
recovery_tokens = Table(
    "auth_recovery_tokens",
    metadata,
    Column("token_hash", String(64), primary_key=True),
    Column("user_id", Uuid, ForeignKey("users.id"), nullable=False),
    Column("expires_at", DateTime(timezone=True), nullable=False),
    Index("ix_auth_recovery_user", "user_id"),
)
rate_buckets = Table(
    "auth_rate_buckets",
    metadata,
    Column("bucket", String(80), primary_key=True),
    Column("window", Integer, primary_key=True),
    Column("attempts", Integer, nullable=False),
)
