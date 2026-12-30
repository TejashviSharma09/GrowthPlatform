# Task 2.6 — Phase 2 exit and acceptance

Baseline main 4dba9667651f40225e8be887c53913403717d426 includes Task 2.1 and
[successful CI](https://github.com/TejashviSharma09/GrowthPlatform/actions/runs/52753975218).
Remaining patches prepared sequentially. Local synthetic only; do not mark
complete from patch creation. No live customer data or paid pilot authorized.

## Apply and verify

Apply each patch in numerical order on the Task 2.1 tree; after each patch:
```bash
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

No dependency changes, no need to reprovision existing roles. Use same Docker
context as Task 2.1. If .env already has dedicated URLs do NOT rerun provisioning.
Start the database with docker compose up -d --wait db. In CI only, downgrade
base/upgrade on disposable DB and rerun full integration suite; never downgrade
populated local volumes. Old Phase 0 tests use their separate virtualenv.

## Acceptance matrix

| Evidence | Owner / status |
|---|---|
| Exact sequential patch application and static/unit checks | implementation checks |
| Real PostgreSQL migrations, schema drift and downgrade/re-upgrade | CI / local operator pending |
| Auth MFA/replay, cookie, CSRF, login/logout, recovery/revocation, rate limits | CI integration pending |
| Cross-tenant, cross-branch, denied runtime privileges and connection reuse | CI integration pending |
| Append-only audit, scoped row and denial checks | CI integration pending |
| Synthetic deletion across stores and simulated restore | unit rehearsal; durable live data deletion not implemented |
| Dated incident tabletop, backup/restore and founder acceptance | pending manual exercises |
| Commercial validation and live security/deployment | NOT VALIDATED |

## Incident tabletop (record date and evidence privately)

1. Scenario: synthetic member A reports a possible B record exposure.
2. Disable the affected route/adapter, stop side effects, revoke relevant
   sessions and isolate local credentials; preserve restricted evidence.
3. Review audit IDs, access scopes, DB grants and code changes. Confirm
   observed impact without exposing private records. Consult qualified
   privacy/legal professionals for any actual notification obligations.
4. Rotate affected credentials using an authorized local admin; revalidate
   cookie revocation, context and negative tests.
5. Restore only to a disposable environment; reapply deletion tombstones,
   rerun isolation tests and compare scoped results. Never overwrite
   original production data while investigating.
6. Record date, operator, scope, containment, recovery evidence, unresolved
   risks and decision. Failed isolation blocks release.

## Remaining live-release blockers

- Maintained production IdP/session solution, secure MFA enrollment/reset,
  privileged identity-change audit, credential encryption and reviewed rate
  limits. Local synthetic identity adapter is not approved for real accounts.
- Public verified-host and signed customer route identity, callback signatures,
  real provider account binding, job authority reload, real Redis/files/Qdrant
  adapter enforcement, upload quarantine. No such live endpoints are enabled.
- Browser same-origin routing and TLS, full frontend CSP, secret manager,
  operational monitoring, durable deletion/retention and backup verification.
- Real PostgreSQL tests and remote CI on these patches, independent security
  review and founder acceptance. No commercial evidence assumed.

Phase 3 technical learning can follow after recorded DB/CI acceptance; repeat
scope, narrow grants, forced RLS and regression tests for each new entity.
Live release requires the separate commercial and operational gates.
