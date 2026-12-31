# Task 3.4 — Follow-up, import and exit

The local synthetic schedule is Monday–Saturday, 10:00–19:00 Asia/Kolkata.
Lead due time is one business hour after receipt, rolling the remaining
minutes into the next open day. Sunday is closed. No invented seat inventory
or actual branch calendar. New requests preserve the original due in their
receipt even after staff snooze. Existing pre-3.4 requests retain their
original due time; no destructive rewrite.

A manager/owner can choose a verified backup membership and run overdue
handover from /staff. The transaction locks bounded batches with SKIP LOCKED,
updates the assignee and version, and appends a handover activity. It skips
closed and already-assigned-to-backup rows. The staff queue is the source of
truth; this is an explicitly invoked local operation rather than a scheduler.
Outbox acknowledgement is manual and records an activity without any external
side effect. There is no worker, email, SMS, WhatsApp, CRM synchronization
or live marketing. A future worker must reload authority and implement
provider-level idempotency before external effects.

## CSV import

In /staff enter authorized tenant and branch, paste synthetic CSV, map
email/service slug/optional date header, run dry run, inspect accepted count
and rejected rows (including possible duplicates), then commit. Start with:

    email,offer,preferred_date
    test@example.com,haircut,
    test@example.com,haircut,
    invalid,beard-service,

The API accepts a UUID batch ID, CSV up to 32,000 characters and at most
100 rows, explicit mapping and dry_run flag. The preview validates
current offer/form and synthetic email, rejects malformed and possible
duplicate same-contact/same-offer rows, does not merge identities, and
returns sanitized row-number/reason CSV (no user-controlled spreadsheet
formulas). Commit requires identical plan hash and uses one transaction.
Batch receipt is durable; same batch/payload returns original receipt,
changed input under batch ID returns 409. Existing web enquiries may still
be legitimate repeated requests, so possible duplicates are review signals,
not identity equivalence. Concurrent web creation is not guaranteed to
be deduped across unrelated idempotency keys. Imported consent is always
false. No live contact info, no CSV file retention.

POST /v1/imports, /v1/leads/handover and /v1/outbox/ack use tenant and branch
query selectors, validated staff cookie + CSRF and manager/owner policy.
Migration 0009 adds import receipt RLS and limited outbox acknowledgement
column grants. No new external dependencies. Rollback only on disposable
DB: downgrade to 0008_crm (drops batch receipts), revert task commit.

## Exit checklist

| Acceptance | Evidence / status |
|---|---|
| Catalogue and immutable revisions | Existing Task 3.1 regression tests |
| Mobile search, filters, saved comparison and accessible form | Next build and manual browser checklist; keyboard/throttled mobile review pending |
| Same-key concurrent submit exactly one lead | PostgreSQL integration test; CI/local execution pending |
| Scope, price and form validations, no auto marketing | API tests, DB integration pending |
| Staff handover, stale edit and manual report reconciliation | API DB tests; local/CI execution pending |
| Business hours and CSV mapping bounds | Unit tests |
| CSV dry-run, commit/replay, duplicates, outbox acknowledgement | PostgreSQL integration test; execution pending |
| Production readiness and commercial validation | NOT VALIDATED |

Verify after all patches:
```bash
docker compose up -d --wait db
cd api
uv sync --frozen
uv run ruff check .
uv run ruff format --check .
uv run alembic upgrade head
uv run alembic check
RUN_DB_TESTS=1 uv run pytest -v
cd ../web
npm ci
npm run lint
npm run typecheck
npm run build
cd ..
python3 scripts/check_governance.py
git diff --check
```

Then exercise the browser with a seeded salon and separate gym branch.
Confirm staff sees the request only within authorized scope and owner
funnel matches the queue. Verify stale versions, disabled offer and wrong
branch response. Test keyboard-only intake, narrow Android viewport with
network throttling, and actual secure cookie login at configured origin.
Simulate timeout by retrying same payload/key; check DB for one request,
consent, lead, initial activity and outbox event. Record evidence privately.

Phase 4 can begin after Phase 3 database/CI and founder acceptance.
Do not treat this local prototype as production-ready. Production verified
domains, TLS/session deployment, native calendar configuration, actual
automated queues, independent security review and field validation remain
outside this demo. No production data or credentials.
