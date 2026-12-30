# Task 1.3 — Local database and migrations

> **Phase 2 update:** before using the API or Alembic, follow the
> [dedicated DB identity setup](../phase2/TRUST_BOUNDARIES.md). The Phase 1
> local_admin fallback is no longer accepted for runtime or migrations.

Install Docker with Compose v2 and OpenSSL. From the repository root generate
a disposable local password **once** if .env does not exist:

```bash
(umask 077; set -o noclobber; printf 'LOCAL_DB_PASSWORD=%s\n' "$(openssl rand -hex 24)" > .env)
docker compose config --quiet
docker compose up -d --wait db
docker compose exec -T db psql -U local_admin -d growth -c 'SELECT 1'
(cd api && uv sync --frozen && uv run --no-sync alembic upgrade head)
(cd api && RUN_DB_TESTS=1 uv run --no-sync pytest)
```

The root .env is read explicitly by Pydantic Settings even when commands run
from api/. Use loopback only. The local password is shared for bootstrap only;
explicit DATABASE_URL and MIGRATION_DATABASE_URL override their respective
fallbacks. Use postgresql+psycopg URLs with encoded passwords; no query options.
Phase 2 must introduce separate migration and restricted runtime identities
before business data. This local-admin configuration is not production-safe.

The first revision creates only Alembic's version bookkeeping; there are no
business tables yet. To learn reversible migrations in a disposable DB:

```bash
(cd api && uv run --no-sync alembic downgrade base && uv run --no-sync alembic upgrade head)
(cd api && uv run --no-sync alembic upgrade head --sql)
```

Session creation is lazy; sessions close and roll back uncommitted changes.
Use case services will own transactions. The app does not connect on import.
Use one migration history; do not call metadata.create_all at startup.

Stop with `docker compose stop db`; restart with `docker compose up -d --wait db`.
These commands preserve devdb. Changing .env later does not change a password
in an initialized volume; recover the original secret or deliberately reset
the disposable database only after confirming no useful data. Never run
`docker compose down -v` on a database containing needed data.
Rollback source with the task commit; do not delete the volume.
