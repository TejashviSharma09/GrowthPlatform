# Task 1.6 — Development runbook and CI

> **Phase 2 update:** before using the API or Alembic, follow the
> [dedicated DB identity setup](../phase2/TRUST_BOUNDARIES.md). The Phase 1
> local_admin fallback is no longer accepted for runtime or migrations.

## First checkout

Install Git, OpenSSL, Docker Compose v2, Python 3.12.16, uv 0.13.15,
Node 24.24.0, npm 11.21.3. No external accounts or paid providers.
From a clean checkout follow [bootstrap](BOOTSTRAP.md),
[database](DATABASE.md), and [health](HEALTH.md). Keep Phase 0 dependencies
separate:

```bash
python -m venv .venv
.venv/bin/python -m pip install -r phase0/requirements.txt
.venv/bin/python scripts/check_governance.py
.venv/bin/python -m unittest discover -s tests -v
(cd api && uv lock --check && uv sync --frozen && uv run --no-sync ruff check . && uv run --no-sync ruff format --check . && uv run --no-sync pytest)
(cd web && npm ci && npm run lint && npm run typecheck && npm run build)
```

Run the two local servers. Run the healthy, database-down and recovery smoke
tests in [health](HEALTH.md). Only the explicitly disposable CI volume is
destroyed by CI; never apply that behavior to a local or real client DB.

## Stop, recover, troubleshoot

| Symptom | Action |
|---|---|
| Frozen lock is stale | Check intended manifest changes; regenerate lock deliberately, review diff and rerun checks |
| Port collision | Stop the existing local service using the configured port; do not bind to all interfaces |
| Database down | Check Compose status; restart with docker compose up -d --wait db; recheck readiness |
| DB password mismatch | Recover original local .env; don't overwrite existing data by changing the password file |
| Migration fails | Stop data writes; inspect failed migration on disposable DB, fix via new reviewed patch; never stamp over errors |
| API stopped | Restart API terminal; web proxy safely returns 503 until healthy |
| Optional provider startup error | Remove reserved keys or nonzero budget from environment; Phase 1 does not support those services |

Ctrl+C stops the API and web; `docker compose stop db` preserves the volume.
Review Git status and ignore rules before staging. Keep real data and backups
out of Git. Revert individual task commits for source rollback. A future
migration that changes data needs its own recovery plan.

## GitHub Actions

The phase1 job performs frozen installs, existing demo regression tests,
lint/type/build, disposable PostgreSQL migration and integration validation,
HTTP smoke with DB healthy/down/recovered, and a diff check. It uses
read-only repository permissions, no external provider secrets, and deletes
only its ephemeral CI database. Workflow actions use major-version tags;
review and pin reviewed commit SHAs during supply-chain hardening.
Actual GitHub run and branch protection are manual acceptance items.

After pushing the patches through a review branch, verify the Actions run and
require the stable phase1 check before merging if your repository settings
permit it. Do not require an independent reviewer if none is available.
