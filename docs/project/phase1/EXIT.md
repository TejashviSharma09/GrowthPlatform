# Task 1.7 — Phase 1 exit and Phase 2 handoff

- Date: 2026-12-29
- Reviewed main: 7bb4ef19ae9c05b243b2abb6732c541067ebee7f
- Base: Phase 0 main plus Task 1.1; remaining Task 1.2–1.7 patches in order
- Release: synthetic local technical foundation; NOT a live pilot

## Evidence and acceptance

| Gate | Prepared / observed result |
|---|---|
| Architecture and task plan | Documented; founder acceptance pending |
| API locked install | Passed on a fresh worktree with cached packages |
| API Ruff lint/format and pytest | Passed; 25 tests passed, one real-DB integration test skipped |
| Frontend dependency lock, lint, TypeScript, production build | Passed on implementation and fresh worktrees; fresh npm ci used cached packages |
| Existing demo and governance checks | 24 existing tests passed after Task 1.1 |
| Sequential patch applications | Task 1.1–1.6 applied from exact main baseline; resulting Git tree matched implementation |
| Alembic single history and offline SQL | Passed; baseline has no business tables |
| DB-down unit behavior and running API/web HTTP smoke | Passed with missing DB configuration and refused local DB connection; generic 503 and independent liveness |
| Docker Compose configuration | YAML and loopback mapping inspected only |
| PostgreSQL healthy, upgrade/downgrade, real DB test, DB recovery | Pending: Docker/PostgreSQL not available in implementation environment |
| GitHub Actions workflow | Added and YAML inspected; no remote execution or branch-rule change |
| Manual browser click-through and founder review | Pending |

No dependencies or provider API calls were needed for the disposable demo
beyond its own existing requirements. API and web dependencies were resolved
from the registries and locked for reproducibility. The existing Phase 0
TestClient/HTTPX warning remains. ESLint 9 is deprecated upstream; it is locked
for peer compatibility pending a compatible maintained version.

## Closing conditions

Follow the [runbook](RUNBOOK.md), start the disposable database, execute
migration upgrade/downgrade/upgrade, and run RUN_DB_TESTS=1. Exercise the
healthy, stopped, and restarted DB smoke scenarios. Confirm a successful
GitHub Actions run on the applied code and verify appropriate branch rules.
Inspect the web readiness screen manually. Record the results and founder
acceptance before marking tasks COMPLETE.

**Commercial Phase 0 remains NOT VALIDATED.** No private customer evidence is
included. No real accounts, contact details, production credentials or live
data may be used until security, operational and commercial gates pass.

## Phase 2 entry

Use [Phase 2 roadmap](../../roadmap/05_Phase_2_Tenancy_and_Security.md) as the
next task specification:

1. Establish schema ownership, migration identity, restricted runtime identity,
   tenant/branch/identity tables and tenant-scoped constraints.
2. Implement trusted identity and membership/grant-based context and deny by
   default; do not trust request tenant selectors.
3. Add database RLS and transaction-local scope with integration and pooled
   connection reuse tests.
4. Verify cross-tenant and cross-branch negative cases, privacy controls,
   audit behavior, secure session/auth flows and incident/restore exercises.
5. Only afterwards begin catalogue/CRM business workflows.

Phase 1 deliberately has no auth, tenant isolation, customer models, payment,
messaging, AI/RAG, queues or production deployment. The localhost bootstrap
database owner is **not** an acceptable runtime identity for Phase 2.
Rollback uses the individual source commits; preserve local database volumes
and follow the migration recovery procedure. Do not make irreversible DB
changes merely to complete a checklist.
