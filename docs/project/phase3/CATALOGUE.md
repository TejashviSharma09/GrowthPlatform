# Task 3.1 — Configurable catalogue (local synthetic demo)

Entry: reviewed main `85be0bbde07ce9f66c0bb32c370d54a7fb0f7dac`.
[CI run 52758572522](https://github.com/TejashviSharma09/GrowthPlatform/actions/runs/52758572522)
passed frozen installations, PostgreSQL provisioning, migration/drift tests, DB
integration, downgrade/re-upgrade and smoke checks. Operational rehearsals,
founder acceptance and commercial gates remain open.

Release: synthetic local demo; generic salon and gym packs, not live operation.
Task acceptance: scoped catalogue reads, integer prices, enquiry vs. free,
branch assignment, version preservation, unavailable old links, negative
authorization and database constraints. No payment, public identity, uploads,
real data, live integrations or client-side price authority.

## Model and invariants

- `offer`: stable tenant-owned slug and identity.
- `offer_revision`: immutable-after-publish name, currency, price (minor
  units), tax treatment, duration, mode and version. Currency is INR-only for
  this demo; fixed zero is free, NULL is enquiry-only.
- `variant`, `modifier`, `form_revision` and `media_asset`: children of
  the exact revision. Composite foreign keys prevent cross-tenant or
  cross-offer references. Media stores metadata only, not files or URLs.
- `branch_offer`: branch + offer primary key, active interval [from, until),
  enabled status and selected published revision. Stable slugs are never
  reused in the seed. No hard deletion needed to disable an offer.
- Forced PostgreSQL RLS on every table; runtime has SELECT only. Assignment
  visibility comes from transaction-bound tenant + branch scope. Other rows
  visible only via assigned offer/current revision. Application checks
  authenticated membership before binding scope. No anonymous route.
- Publishing: offline owner builds a draft, creates child records, seals it
  and switches one branch in a single transaction. Revision/child guards
  prevent changing published snapshots. Price revision requires expected
  version, locks offer then assignment, allocates next version, copies
  children and preserves previous snapshot. Seed is repeat-safe and cannot
  revert a price revision or re-enable an offer.
- Offline owner can delete synthetic fixtures; this is not a live retention
  or quote history guarantee against database maintenance. Durable quote
  foreign keys and deletion policy are required in Phase 4.
- Date/window values are UTC timestamps; scheduling calendars, localization,
  estimate calculation, form answer validation, media delivery, caches and
  public verified site resolution follow later. No frontend dependencies.
  Admin CLI uses the existing migration role and is local-only; no runtime
  admin CRUD is exposed. Disable is an idempotent single SQL mutation.
  A stale price change is rejected and must be explicitly re-issued.

## Apply and verify

From repository root with existing private local DB credentials:

```bash
git apply --check /path/to/GrowthPlatform-phase3-task3.1.patch
git apply /path/to/GrowthPlatform-phase3-task3.1.patch
docker compose up -d --wait db
cd api
uv sync --frozen
uv run ruff check .
uv run ruff format --check .
uv run alembic upgrade head
uv run alembic check
RUN_DB_TESTS=1 uv run pytest -v
cd ..
python3 scripts/check_governance.py
git diff --check
```

Use existing synthetic account and tenant/branch from Phase 2 (see
[identity setup](../phase2/IDENTITY.md)). From api directory:

```bash
uv run python -m app.modules.catalogue.admin seed TENANT_UUID BRANCH_UUID salon
# For a separate synthetic gym branch:
uv run python -m app.modules.catalogue.admin seed TENANT_UUID GYM_BRANCH_UUID gym
uv run python -m app.modules.catalogue.admin revise-price TENANT_UUID BRANCH_UUID haircut --expected-version 1 --price-minor 50000
uv run python -m app.modules.catalogue.admin disable TENANT_UUID BRANCH_UUID haircut
```

Authenticated GET /tenants/{tenant_id}/branches/{branch_id}/catalogue
(offset=0, limit=50; maximum 100) lists available services. GET the same
path plus /haircut for detail. Unauthenticated is 401; denied scope or
unknown offer is 404; a disabled/expired previously published offer is 410.
Use the Phase 2 local authenticated session cookie; no credentials in Git.
The GET responses are no-store and do not need CSRF tokens.

Expected fixtures: haircut 45000 INR paise, beard 25000, trial 0, bridal
NULL with "Request an estimate". After price revision haircut is 50000 with
version 2; historical revision remains 45000. After disable, old link is 410.
Automated PostgreSQL tests cover exact seed repetition, branch and tenant scope,
no runtime deletion, unbound scope and pooled reuse, immutable versions and
stale change conflict. The same tests run in existing CI.

Recovery: if migration fails, inspect sanitized error and roll back the
transaction. On a disposable DB only, downgrade to 0006_audit_append and
upgrade again; downgrade drops all seven catalogue tables and trigger
functions. Never downgrade a populated database without backup and review.
No need to rerun role provisioning on an existing Phase 2 database.

Task 3.1 remains READY_FOR_REVIEW until new CI/DB evidence and founder
acceptance. Next: 3.2 mobile journey; only synthetic data.
