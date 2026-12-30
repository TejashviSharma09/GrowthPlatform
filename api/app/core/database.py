from collections.abc import Iterator
from functools import lru_cache

from fastapi import HTTPException
from sqlalchemy import Engine, create_engine
from sqlalchemy.orm import DeclarativeBase, Session
from sqlalchemy.pool import NullPool

from app.core.settings import Settings, get_settings


class Base(DeclarativeBase):
    pass


def build_engine(settings: Settings, *, migration: bool = False) -> Engine:
    pool_options = (
        {"poolclass": NullPool}
        if migration
        else {"pool_size": 5, "max_overflow": 0, "pool_timeout": 2, "pool_pre_ping": True}
    )
    return create_engine(
        settings.db_url(migration=migration),
        connect_args={"connect_timeout": 2, "options": "-c statement_timeout=2000"}
        if not migration
        else {"connect_timeout": 2, "options": "-c role=growth_owner"},
        hide_parameters=True,
        **pool_options,
    )


@lru_cache
def get_engine() -> Engine:
    return build_engine(get_settings())


def get_session() -> Iterator[Session]:
    # Use cases own commit and rollback boundaries; closing rolls back pending work.
    try:
        engine = get_engine()
    except ValueError:
        raise HTTPException(503, "Database unavailable") from None
    with Session(engine, expire_on_commit=False) as session:
        yield session
