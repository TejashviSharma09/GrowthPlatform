# Task 3.3 — Public requests and CRM

Local synthetic demo only. Apply after 3.2. Migration 0008 creates requests,
separate marketing permission, leads, activities, outbox and a historical
form-revision foreign key. All five records are inserted in one transaction;
no external delivery. Runtime grants are scoped through forced RLS. Public
sessions do not receive lead visibility. Staff resolve membership per request;
mutations require origin and CSRF, version checks, row locks and authorized
assignment. Owner/manager report is branch-scoped. A won outcome requires a
manual reference, not an assertion that payment was verified.

## Local setup

From api directory run `uv run alembic upgrade head` and `uv run alembic check`.
Seed with Task 3.1 admin using a real synthetic tenant and branch UUID. Set
DEMO_SITES in root .env as JSON (do not copy the literal ellipses):

    DEMO_SITES={"salon":{"tenant_id":"...","branch_id":"...","title":"Studio Bloom","pack":"salon"}}

Add gym key with its own seeded branch. Restart the API and web process; visit
http://127.0.0.1:3000/studio/salon and /staff. The server resolves the site key
from the allowlisted local operator mapping, not request tenant UUIDs or
forwarded host. Keep both API and web bound to loopback. Production verified
domain provisioning/trusted reverse proxy is not implemented.

Use only reserved example.com/org/net contact addresses. The UI sends no
client-computed total. Server estimates recalculate price/duration from the
current version, options and form. Unknown site is 404, changed options 409.
Same key + normalized payload returns identical reference/due; changed
payload under key returns 409. The browser retains the same key on retry
within the open page; refreshing loses the attempt state. No public lookup
of contact or lead records. Public submissions have a demo-wide 60/minute
limit; proper production rate and abuse controls remain deferred.

Staff sign in via existing local password/MFA (secure HttpOnly cookie);
CSRF token is kept in memory. Input tenant and branch IDs; manager/owner
can assign to authorized membership, advance state, snooze, record loss
reason and manually attested result. Branch access is checked on each API
call. A stale version returns 409. Use /staff from the same configured
PUBLIC_ORIGIN used by FastAPI. The proxy forwards only fixed allowlisted
paths to loopback; no arbitrary upstream URL. TLS and hardened real browser
session lifecycle remain live-release gates.

API routes: GET /v1/public/offers?site=salon, POST /v1/public/estimates and
/v1/public/requests (same site query), GET /v1/leads?tenant=...&branch=...,
PATCH /v1/leads/{id}, POST /v1/leads/{id}/activities,
GET /v1/reports/lead-funnel (same tenant/branch query). Staff GET responses
are no-store. Form schema currently accepts only optional preferred_date;
other forms fail closed. No real customer/account/contact data.

Verify Ruff, pytest, migration drift and DB tests with RUN_DB_TESTS=1;
npm lint/typecheck/build. Exercise duplicate same-key submissions, revised
catalogue, wrong scope, CSRF, assignment and stale version, then compare
funnel counts. Rollback only on disposable database: downgrade to
0007_catalogue (destroys CRM rows), then revert patch.
