# Task 2.4 — forced PostgreSQL row-level security

Migration 0005_forced_rls enables and forces RLS on all seven tenant-owned
tables (including tenants). The offline owner has an explicit maintenance
policy, needed for migrations and the narrow membership lookup; growth_app
cannot assume that role. Runtime receives only SELECT on tenants and
branches, with exact tenant and branch transaction-local settings; all other
tenant tables have no runtime grants. Authentication tables are global
identity boundary tables, not tenant business storage.

Request flow: resolve cookie -> scoped membership function -> authorize action
-> bind validated scope with set_config(..., true) -> repository query with
explicit tenant and branch WHERE clauses -> commit/rollback clears scope.
The branch context endpoint now reads the name through RLS. Missing context
returns no records. This is defense-in-depth against missed query filters,
not protection from arbitrary SQL execution by growth_app, which can set its
own GUC values. Never accept context from headers or raw query parameters.

Integration tests exercise real role, unauthorized HTTP requests, staff grant
scope, revoked membership, DB row filters and reused connection with no scope.
Run `RUN_DB_TESTS=1 uv run pytest` after migration; also test rollback and
upgrade in CI on disposable data. Downgrade revokes runtime grants before
disabling policies. No business mutations are enabled.
