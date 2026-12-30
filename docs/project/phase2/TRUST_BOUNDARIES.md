# Task 2.1 — trust boundary persistence and database identities

Release: local synthetic only. The schema is independent of industry packs.
SQLAlchemy Core models declare persistence constraints, while the independent
Alembic migration freezes the schema change. UUIDs are allocated by the future
application use cases; there are no account creation endpoints.

| Entity | Owner / invariant |
|---|---|
| tenants | Global unique slug; slug is NOT authorization |
| users | Global identity placeholder; no credentials or email login yet |
| branches | Tenant-owned; composite tenant/ID uniqueness |
| memberships | User plus tenant, unique pair; role/status/access version constraints |
| branch_grants | Composite foreign keys ensure branch and membership share tenant |
| service_accounts | Tenant-owned; disabled by default; no tokens or execution privileges |
| channel_connections | Tenant-owned; optional same-tenant branch; unique provider/account mapping; disabled by default |
| audit_events | Tenant-owned; exactly one same-tenant actor; no unstructured payload |

Role labels alone never authorize an action. Customer identity, approved
support access, service account capabilities, secure provider mapping, session
revocation and audit immutability are later tasks. An access version is stored,
not yet enforced. No runtime table grants or RLS policies yet; therefore the
runtime cannot read/write the new identity and tenant tables.

## First local upgrade (existing Phase 1 volume or fresh disposable DB)

Stop API and web processes. Preserve an existing private .env and DB volume.
Follow the [Phase 1 runbook](../phase1/RUNBOOK.md) for dependencies and Compose,
but use these steps **before** executing the migration or starting the API:

```bash
chmod 600 .env
docker compose up -d --wait db
python scripts/provision_phase2_db.py
cd api
uv sync --frozen
uv run --no-sync alembic upgrade head
RUN_DB_TESTS=1 uv run --no-sync pytest
uv run --no-sync alembic check
```

The one-time script creates growth_owner (NOLOGIN table/schema owner),
growth_migrator (NOINHERIT login, can SET ROLE growth_owner), growth_app (restricted
login, no owner membership). It transfers an existing baseline Alembic table
to the owner and appends independent local URLs to private .env. It does not
delete existing data. Same command supports a fresh database before baseline
migration. Existing roles cause the provisioning transaction to fail rather
than silently overwrite credentials. Bootstrap local_admin is only for DB
administration; runtime and migration settings reject its username. Migration
connections assume the owner role at connection startup. Runtime gets only
schema usage and read of Alembic version for the existing health/test contract;
RLS and narrow data grants come later.

If credentials already exist, do not rerun the script. With a local admin,
inspect role ownership and recover credentials using psql password rotation.
If .env write fails after provisioning, recover the two login passwords via
local admin and set the dedicated URLs manually. Never include credentials in logs.
Do not use this provisioning helper for a customer or shared database.

## Verification and rollback

Implementation checks: Ruff lint/format passed; API pytest 27 passed and three
real-DB tests skipped; 24 Phase 0 regression tests passed; governance, offline
Alembic upgrade/downgrade SQL and clean patch application passed. Live Task 2.1
DB provisioning/migrations and CI remain pending.

- Offline SQL and pytest checks do not prove real PostgreSQL enforcement.
- DB integration tests run under actual growth_app and growth_migrator roles,
  deny runtime access and owner escalation, and prove cross-tenant FK failures.
- On an **empty disposable test DB only**, run downgrade to baseline and
  upgrade again, then rerun integration tests. Downgrade drops all eight tables;
  do not downgrade a populated database. Roles are retained across migrations.
- To revert the task on a disposable installation, downgrade before reverting
  code, retain the new roles or use a new disposable Compose project and private
  environment for Phase 1. Never destroy a local volume just to satisfy checks.
- No live data until sessions, authorization, RLS, privacy and exit gates pass.
