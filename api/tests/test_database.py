import os

import pytest
from alembic.config import Config
from alembic.script import ScriptDirectory
from sqlalchemy import text

from app.core.database import build_engine
from app.core.settings import Settings


def test_local_url_and_secret_redaction():
    settings = Settings(
        _env_file=None,
        database_url="postgresql+psycopg://growth_app:fake-password@127.0.0.1:55432/growth",
    )
    url = settings.db_url()
    assert url.drivername == "postgresql+psycopg"
    assert url.host == "127.0.0.1"
    assert url.port == 55432
    assert "fake-password" not in repr(settings)
    assert "fake-password" not in str(url)


@pytest.mark.parametrize(
    "url",
    [
        "sqlite:///local.db",
        "postgresql+psycopg://growth_app:fake@remote.example/growth",
        "postgresql+psycopg://growth_app:fake@127.0.0.1/growth?host=remote.example",
        "not a url",
    ],
)
def test_nonlocal_and_invalid_database_urls_rejected(url):
    settings = Settings(_env_file=None, database_url=url)
    with pytest.raises(ValueError):
        settings.db_url()


def test_migration_history_has_one_head():
    script = ScriptDirectory.from_config(Config("alembic.ini"))
    assert script.get_current_head() == "0023_commercial_preview"


@pytest.mark.skipif(os.getenv("RUN_DB_TESTS") != "1", reason="requires disposable local PostgreSQL")
def test_postgres_connection_and_migration():
    engine = build_engine(Settings())
    try:
        with engine.connect() as conn:
            assert conn.execute(text("SELECT 1")).scalar_one() == 1
            assert conn.execute(text("SELECT version_num FROM alembic_version")).scalar_one() == (
                "0023_commercial_preview"
            )
    finally:
        engine.dispose()
