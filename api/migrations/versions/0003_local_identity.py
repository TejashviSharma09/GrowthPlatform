"""Local synthetic identity and opaque sessions."""

import sqlalchemy as sa
from alembic import op

revision = "0003_local_identity"
down_revision = "0002_trust_boundaries"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "auth_credentials",
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("username", sa.String(length=80), nullable=False),
        sa.Column("password_hash", sa.String(length=200), nullable=False),
        sa.Column("totp_secret", sa.String(length=64), nullable=False),
        sa.Column("last_totp_step", sa.Integer(), server_default="-1", nullable=False),
        sa.ForeignKeyConstraint(
            ["user_id"],
            ["users.id"],
        ),
        sa.PrimaryKeyConstraint("user_id"),
        sa.UniqueConstraint("username"),
    )
    op.create_table(
        "auth_sessions",
        sa.Column("token_hash", sa.String(length=64), nullable=False),
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("csrf_hash", sa.String(length=64), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(
            ["user_id"],
            ["users.id"],
        ),
        sa.PrimaryKeyConstraint("token_hash"),
    )
    op.create_table(
        "auth_recovery_tokens",
        sa.Column("token_hash", sa.String(length=64), nullable=False),
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(
            ["user_id"],
            ["users.id"],
        ),
        sa.PrimaryKeyConstraint("token_hash"),
    )
    op.create_table(
        "auth_rate_buckets",
        sa.Column("bucket", sa.String(length=80), nullable=False),
        sa.Column("window", sa.Integer(), nullable=False),
        sa.Column("attempts", sa.Integer(), nullable=False),
        sa.PrimaryKeyConstraint("bucket", "window"),
    )
    op.create_index("ix_auth_sessions_expiry", "auth_sessions", ["expires_at"], unique=False)
    op.create_index("ix_auth_sessions_user", "auth_sessions", ["user_id"], unique=False)
    op.create_index("ix_auth_recovery_user", "auth_recovery_tokens", ["user_id"], unique=False)
    op.execute("GRANT SELECT (id, status) ON users TO growth_app")
    op.execute(
        "GRANT SELECT, UPDATE (password_hash, last_totp_step) ON auth_credentials TO growth_app"
    )
    op.execute("GRANT SELECT, INSERT, DELETE ON auth_sessions TO growth_app")
    op.execute("GRANT SELECT, DELETE ON auth_recovery_tokens TO growth_app")
    op.execute("GRANT SELECT, INSERT, UPDATE, DELETE ON auth_rate_buckets TO growth_app")


def downgrade() -> None:
    op.execute("REVOKE SELECT (id, status) ON users FROM growth_app")
    op.drop_table("auth_rate_buckets")
    op.drop_table("auth_recovery_tokens")
    op.drop_table("auth_sessions")
    op.drop_table("auth_credentials")
