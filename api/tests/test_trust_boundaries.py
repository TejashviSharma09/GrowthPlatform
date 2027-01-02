import os
from uuid import uuid4

import pytest
from sqlalchemy import insert, text
from sqlalchemy.exc import DBAPIError, IntegrityError

from app.core.database import build_engine
from app.core.settings import Settings
from app.modules.bookings import models as booking_models  # noqa: F401
from app.modules.capacity import models as capacity_models  # noqa: F401
from app.modules.catalogue import models as catalogue_models  # noqa: F401
from app.modules.channels import delivery_models  # noqa: F401
from app.modules.channels import models as channel_models  # noqa: F401
from app.modules.crm import models as crm_models  # noqa: F401
from app.modules.feedback import models as feedback_models  # noqa: F401
from app.modules.identity import auth_models  # noqa: F401
from app.modules.identity.models import (
    audit_events,
    branch_grants,
    branches,
    channel_connections,
    memberships,
    metadata,
    service_accounts,
    tenants,
    users,
)
from app.modules.payments import models as payment_models  # noqa: F401
from app.modules.quotes import models as quote_models  # noqa: F401
from app.modules.social import models as social_models  # noqa: F401
from app.modules.whatsapp import models as whatsapp_models  # noqa: F401

DB_ONLY = pytest.mark.skipif(
    os.getenv("RUN_DB_TESTS") != "1", reason="requires provisioned disposable PostgreSQL"
)


def test_database_identity_selection_is_fail_closed():
    for settings, migration in [
        (Settings(_env_file=None, local_db_password="fake"), False),
        (
            Settings(
                _env_file=None,
                database_url="postgresql+psycopg://local_admin:fake@127.0.0.1/growth",
            ),
            False,
        ),
        (
            Settings(
                _env_file=None,
                migration_database_url="postgresql+psycopg://growth_app:fake@localhost/growth",
            ),
            True,
        ),
    ]:
        with pytest.raises(ValueError):
            settings.db_url(migration=migration)


def test_schema_registered_and_has_composite_grants():
    assert set(metadata.tables) == {
        "tenants",
        "branches",
        "users",
        "memberships",
        "branch_grants",
        "service_accounts",
        "channel_connections",
        "audit_events",
        "auth_credentials",
        "auth_sessions",
        "auth_recovery_tokens",
        "auth_rate_buckets",
        "offer",
        "offer_revision",
        "variant",
        "modifier",
        "media_asset",
        "form_revision",
        "branch_offer",
        "customer_request",
        "marketing_consent",
        "lead",
        "lead_activity",
        "crm_outbox",
        "crm_import_batch",
        "quote_version",
        "reservation",
        "booking_event",
        "payment_attempt",
        "refund",
        "capacity_resource",
        "capacity_session",
        "capacity_allocation",
        "capacity_seat_claim",
        "payment_inbox",
        "payment_receipt",
        "payment_review",
        "channel_conversation",
        "channel_inbox",
        "channel_outbox",
        "channel_tenant_control",
        "channel_permission",
        "channel_delivery",
        "channel_delivery_event",
        "whatsapp_preview_setup",
        "social_campaign",
        "social_comment",
        "social_event",
        "social_metric",
        "customer_feedback",
        "google_review_preview",
        "ai_preview_run",
        "outcome_event",
        "retention_task",
        "loyalty_entry",
        "retention_campaign",
        "inventory_product",
        "inventory_movement",
        "inventory_purchase_preview",
        "staff_work_time",
    }
    assert {tuple(fk.column_keys) for fk in branch_grants.foreign_key_constraints} == {
        ("tenant_id", "membership_id"),
        ("tenant_id", "branch_id"),
    }


@DB_ONLY
def test_restricted_runtime_cannot_read_or_write_identity_or_assume_owner():
    engine = build_engine(Settings())
    try:
        with engine.connect() as conn:
            assert conn.execute(text("SELECT current_user")).scalar_one() == "growth_app"
            assert conn.execute(
                text(
                    "SELECT NOT (rolsuper OR rolbypassrls OR rolcreaterole OR rolcreatedb) "
                    "FROM pg_roles WHERE rolname = current_user"
                )
            ).scalar_one()
            for table in (
                "memberships",
                "branch_grants",
                "service_accounts",
                "channel_connections",
            ):
                assert conn.execute(
                    text(
                        "SELECT NOT has_table_privilege(current_user, :name, "
                        "'SELECT,INSERT,UPDATE,DELETE')"
                    ),
                    {"name": table},
                ).scalar_one()
            for command in (
                "SELECT * FROM memberships",
                "SET ROLE growth_owner",
                "CREATE TABLE prohibited_test (id int)",
            ):
                with pytest.raises(DBAPIError) as error, conn.begin_nested():
                    conn.execute(text(command))
                assert error.value.orig.sqlstate == "42501"
    finally:
        engine.dispose()


@DB_ONLY
def test_database_rejects_cross_tenant_references_and_duplicate_membership():
    engine = build_engine(Settings(), migration=True)
    try:
        with engine.connect() as conn:
            transaction = conn.begin()
            try:
                assert conn.execute(text("SELECT current_user")).scalar_one() == "growth_owner"
                assert conn.execute(text("SELECT session_user")).scalar_one() == "growth_migrator"
                a, b, user, member, branch_a, branch_b, worker = (uuid4() for _ in range(7))
                conn.execute(
                    insert(tenants),
                    [
                        {"id": a, "slug": str(a), "name": "Synthetic A"},
                        {"id": b, "slug": str(b), "name": "Synthetic B"},
                    ],
                )
                conn.execute(insert(users).values(id=user))
                conn.execute(
                    insert(branches),
                    [
                        {"id": branch_a, "tenant_id": a, "name": "A"},
                        {"id": branch_b, "tenant_id": b, "name": "B"},
                    ],
                )
                conn.execute(
                    insert(memberships).values(
                        id=member,
                        tenant_id=a,
                        user_id=user,
                        role="staff",
                    )
                )
                conn.execute(
                    insert(service_accounts).values(
                        id=worker,
                        tenant_id=b,
                        name="Synthetic worker",
                    )
                )
                conn.execute(
                    insert(branch_grants).values(
                        tenant_id=a,
                        membership_id=member,
                        branch_id=branch_a,
                    )
                )
                bad = [
                    insert(branch_grants).values(
                        tenant_id=a,
                        membership_id=member,
                        branch_id=branch_b,
                    ),
                    insert(branch_grants).values(
                        tenant_id=b,
                        membership_id=member,
                        branch_id=branch_b,
                    ),
                    insert(memberships).values(
                        id=uuid4(),
                        tenant_id=a,
                        user_id=user,
                        role="owner",
                    ),
                    insert(channel_connections).values(
                        id=uuid4(),
                        tenant_id=a,
                        branch_id=branch_b,
                        provider="fake",
                        provider_account_id="synthetic",
                    ),
                    insert(audit_events).values(
                        id=uuid4(),
                        tenant_id=a,
                        service_account_id=worker,
                        action="synthetic",
                        target_type="branch",
                        target_id=branch_a,
                        reason_code="test",
                    ),
                ]
                for statement in bad:
                    with pytest.raises(IntegrityError), conn.begin_nested():
                        conn.execute(statement)
            finally:
                transaction.rollback()
    finally:
        engine.dispose()
