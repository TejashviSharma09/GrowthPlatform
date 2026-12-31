# Phase 4.1 — Version the quote (synthetic demo)

Release: local demo; salon first, gym reuse. No live launch. Phase 3 main CI
passed, but browser and founder acceptance remain open.

## Contract

Managers and owners (authorized tenant and branch, session cookie and CSRF for
writes) create a quote from an existing CRM customer request ID found in
GET /v1/leads. GET /v1/quotes?tenant=...&branch=...&request_id=... returns bounded
history, newest version first. POST /v1/quotes/{request_id}?tenant=...&branch=...
creates an immutable commercial snapshot. The fixed service bundle unit price
comes from the original server-computed request estimate, not current catalogue
or client total. Its immutable request retains the selected options. Enquiry
prices require an explicit authorized staff amount; a zero-priced service is
not an enquiry. One service bundle per quote; quantities, travel, fee and
discount are supported; separate heterogeneous line items are deferred. All
amounts are paise, tax is included or not applicable; exclusive tax is refused
until a tax policy exists. No tax breakdown/invoice or statutory calculation.
The only demo cancellation policy is manual review, no actual refund promise.

POST body example (choose a future expiry within 30 days):

    {
      "operation_key": "<fresh UUID>",
      "expected_version": 0,
      "quantity": 1,
      "travel_minor": 200000,
      "fee_minor": 0,
      "discount_minor": 0,
      "deposit_bps": 2000,
      "cancellation_terms": "manual_review",
      "expires_at": "<future ISO-8601 UTC timestamp>"
    }

For an enquiry-only service supply enquiry_unit_minor. The server computes
subtotal, total, deposit (basis points, rounded half-up to paise) and balance.
Deposit is part of the total. Begin revisions at expected_version=0 and use the
latest version number for further changes. Reuse operation_key with identical
body on retry; it returns the same version identity and current state. Changed
body or request under the same key is 409. New version supersedes old draft or
sent snapshot; accepted versions cannot be amended in this task.

PATCH /v1/quotes/{quote_id}?tenant=...&branch=... with {"status":"sent"} records
approval by the scoped manager/owner, but does not send any communication.
PATCH with {"status":"accepted","acceptance_ref":"demo-confirm-v2"} records a
manual synthetic acceptance of that exact version and actor. It does not prove
customer authentication. Decline sent quotes with status declined; explicitly
expire drafts/sent quotes at or after expiry. Expired/superseded versions cannot
be accepted. Replaying the same final transition/reference is a no-op. No public
acceptance links are issued: public authenticated quote delivery is deferred.

## Integrity and limits

Transaction advisory locks serialize operation-key replay and same-request
versions/transitions, with unique keys and partial unique active-version index.
Each write resolves signed-in membership. Forced RLS and tenant/branch FK protect
records; runtime grants permit lifecycle fields only, not financial term updates
or deletion. Runtime RLS follows the existing trusted scope-setting pattern;
manager authorization is enforced in the API. Approval and acceptance actors
and timestamps persist on the snapshot. No external call, reservation, payment,
invoice, lead won transition, receipt, capacity hold or marketing side effect.
No frontend changes; exercise with an authenticated API client. No new dependencies.

## Checks

From the root start disposable DB and provision identities as in Phase 2 docs.
Use frozen API install, ruff lint/format, Alembic upgrade/check and full pytest
with RUN_DB_TESTS=1. Verify zero money, rounding, fixed and enquiry pricing,
tenant/branch denial, CSRF, twenty retries, stale version, immutable amounts,
approval and exact-version acceptance. Downgrade disposable DB to 0009_crm_followup
drops quote history: back up before migrations and never downgrade valuable
data blindly. No live deployment or payment provider enabled.

Next: 4.2 reservation, payment-attempt and refund state machines. Capacity
and gateway work follow separately.
