# Phase 9 • Deploy and operate the first production release

**Target** — A single VPS behind Nginx, immutable containers, private data services and independently stored backups. A single host is a single point of failure. Agree downtime and data-loss tolerances before selling. Use a managed database if the required recovery level exceeds your operating capacity.

## 9.1 Provision safely

1. Create separate staging and production projects, domains, storage, provider credentials and databases. Choose region, retention and subprocessors with the customer. Record a service owner and a recovery contact.
2. Start with a supported Linux server. Use a non-root deployment account, key-based administrative access restricted to trusted sources, tested recovery access and a patch schedule. Restrict Docker administration to trusted operators. Permit public web traffic on 80/443 only. Verify published Docker ports independently of host firewall expectations.
3. Configure DNS, certificates with automatic renewal, HTTPS redirection, request-size limits, timeouts and trusted proxy headers. Strip untrusted forwarding headers. Verify hostnames before tenant selection.
4. Serve Next.js at `/`. Route `/api/` to FastAPI, removing that prefix. Preserve raw callback bytes. Keep database, Redis, Qdrant and internal metrics off the public internet. Expose only generic health status externally.
5. Store secrets outside Git, images and CI output. Grant each container only its required credentials. Use a separate one-off migration credential. Test rotation and restrict access to deployment settings.

## 9.2 Define the production Compose contract

Create a standalone `infra/compose.prod.yaml`. Keep local development mounts, debug settings and published database ports out of it. Build and scan in CI. Use digest-pinned images, non-root application users, restart policies, resource budgets, health checks and persistent data volumes. The following is a service specification for the implementation team.

| Service | Contract | Failure behaviour |
|---|---|---|
| proxy | Public TLS and validated upstreams | Maintenance page and alert |
| web | Built Next.js production server, private port 3000 | Previous compatible image |
| api | FastAPI served by Uvicorn on internal port 8000, no reload | Readiness fails when essential DB unavailable |
| migrate | Same release code, one-off Alembic upgrade with privileged role | Halt rollout on error |
| worker | Celery tasks, graceful shutdown and bounded concurrency | Queue retained, durable outbox replay |
| scheduler | One active scheduler with lease and unique occurrences | Catch up safely after outage |
| db | Private PostgreSQL or managed endpoint | Stop unsafe writes and restore or fail over |
| redis | Private cache and broker when required | Pause automation and recover pending jobs |
| qdrant | Optional authenticated private search | Disable semantic features and use SQL |

**Budget worksheet** — Request current monthly quotes for CPU/RAM, database, media, backups, email, monitoring and messaging. Sum fixed costs and measure per-tenant usage. For initial load testing, try 2 vCPU and 4 GB RAM for the web/API with data services elsewhere. Measure before running Qdrant or several data services on the same host. This is a sizing experiment, not a capacity guarantee.

## 9.3 Rehearse the release

These example commands assume the above services, a configured release manifest, independent data services already healthy and the backend's health paths. Execute in staging first. Keep dispatch in dry-run until smoke checks pass. Adjust the service list to the installed capabilities.

```bash
set -euo pipefail
: "${PUBLIC_BASE_URL:?set the HTTPS origin}"
deployment=(docker compose --env-file /etc/growth/release.env -f infra/compose.prod.yaml)
"${deployment[@]}" config --quiet
"${deployment[@]}" pull
"${deployment[@]}" run --rm --no-deps migrate
"${deployment[@]}" up -d --wait --no-deps api web
"${deployment[@]}" up -d --wait proxy
curl -fsS "$PUBLIC_BASE_URL/api/health/live"
curl -fsS "$PUBLIC_BASE_URL/api/health/ready"
```

Before migrating, capture a verified recovery point and record previous image digests. Use additive changes first, dual-compatible reads, resumable backfills and separate later removal of old columns. A migration must run once per release. Avoid starting it in every web worker.

Run a synthetic enquiry on a restricted test tenant. Check staff visibility, denial from another account, report output and suppression of real sends. Then update enabled workers and scheduler with the same digests, start with one opted-in tenant and monitor before expansion. A single-host replacement may require a short maintenance window.

## 9.4 Recovery and incident runbook

| Signal | Immediate response | Recovery check |
|---|---|---|
| Error spike after release | Pause new features and dispatch. Redeploy last compatible digest manifest. | Repeat synthetic journey and compare error rate |
| Migration failed | Stop rollout. Inspect schema and migration history. Use reviewed forward fix. | Confirm schema compatibility before resuming |
| Duplicate sends or charges | Pause affected adapter. Preserve IDs. Reconcile externally. | Verify one effect per logical operation |
| Possible cross-tenant disclosure | Disable affected route or account, preserve restricted evidence and initiate incident plan | Recheck access, affected scope and notification obligations |
| Queue age rises | Inspect provider limits and worker capacity. Stop nonessential campaigns. | Catch up without duplicate delivery |
| Disk pressure | Pause bulk jobs. Inspect logs and volumes. Expand capacity safely. | Check database writes and backup completion |

**Rollback boundary** — An application rollback cannot undo sent messages, captured payments or destructive schema changes. Never overwrite production with an old backup without reconciling intervening transactions. When schema compatibility is lost, pause writes and use a reviewed recovery plan.

## 9.5 Backups, monitoring and launch evidence

- Define RPO (maximum tolerable lost data) and RTO (target time to restore). For a request-only pilot, test a starting goal of 24 hours and 4 hours respectively. For payments, agree tighter recovery, continuous archiving where appropriate and independent gateway reconciliation before activation.
- Encrypt off-host backups. Include database, media, configuration references, pack revisions and key recovery procedures. Rebuild vectors from authorised sources where possible. Alert on backup age and test restoration before launch and monthly.
- Restore to a clean isolated target with outbound jobs disabled. Apply deletion records, verify tenant counts, permissions, sample references and payment totals. Measure actual time and data gap. Obtain approval before switching traffic.
- Monitor availability, p95 latency, errors, failed callbacks, aged tasks, unconfirmed financial events, storage, certificate expiry and provider spend. Assign a contact for each alert. Avoid customer content in telemetry.
- Record release time, operator, digests, schema, backup ID, rollback result, smoke evidence and next review. Keep a manual fallback available to staff during outages.

**References** — [Docker Compose production](https://docs.docker.com/compose/how-tos/production/), [Docker port binding](https://docs.docker.com/engine/network/port-publishing/), [PostgreSQL backups](https://www.postgresql.org/docs/current/backup.html), [FastAPI deployment](https://fastapi.tiangolo.com/deployment/docker/).

---

[Start here](00_Start_Here.md) · [Previous guide](11_Phase_8_Testing_and_CI.md) · [Next guide](13_Phase_10_Scale_and_SaaS.md)
