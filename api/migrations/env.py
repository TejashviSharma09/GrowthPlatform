from alembic import context

from app.core.database import Base, build_engine
from app.core.settings import get_settings
from app.modules.ai import run_models  # noqa: F401
from app.modules.bookings import models as booking_models  # noqa: F401 - register metadata
from app.modules.capacity import models as capacity_models  # noqa: F401 - register metadata
from app.modules.catalogue import models as catalogue_models  # noqa: F401 - register metadata
from app.modules.channels import delivery_models  # noqa: F401
from app.modules.channels import models as channel_models  # noqa: F401 - register metadata
from app.modules.crm import models as crm_models  # noqa: F401 - register metadata
from app.modules.feedback import models as feedback_models  # noqa: F401
from app.modules.identity import auth_models, models  # noqa: F401 - register persistence metadata
from app.modules.operations import (
    commercial_models,  # noqa: F401
    rule_models,  # noqa: F401
)
from app.modules.operations import models as operations_models  # noqa: F401
from app.modules.payments import models as payment_models  # noqa: F401 - register metadata
from app.modules.quotes import models as quote_models  # noqa: F401 - register metadata
from app.modules.social import models as social_models  # noqa: F401
from app.modules.whatsapp import models as whatsapp_models  # noqa: F401

target_metadata = Base.metadata


def run_migrations_offline() -> None:
    # No credentials are required to render PostgreSQL migration SQL.
    context.configure(
        dialect_name="postgresql", target_metadata=target_metadata, literal_binds=True
    )
    with context.begin_transaction():
        context.run_migrations()


def run_migrations_online() -> None:
    engine = build_engine(get_settings(), migration=True)
    try:
        with engine.connect() as connection:
            context.configure(connection=connection, target_metadata=target_metadata)
            with context.begin_transaction():
                context.run_migrations()
    finally:
        engine.dispose()


if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()
