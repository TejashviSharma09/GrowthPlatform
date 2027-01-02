# 5.1 — Channel adapter, first increment (synthetic demo)

## Entry review

Main d7bba1aba0ddea145655348a6215321dbc0c57fa contains Phase 4 tasks 4.1–4.5.
The latest CI run (52968346691) failed before database checks on I001 in the
payment model. Local pinned-compatible Ruff also found 16 files needing format;
two old schema assertions still expected Phase 3. The prerequisite repair
corrects formatting/imports and updates the exact table inventory and migration
head assertions. No booking or financial behavior is intentionally changed.
Phase 4 stays READY_FOR_REVIEW until PostgreSQL, CI and founder acceptance.
Phase 0 commercial validation has not been recorded.

## Scope and acceptance

Release: local synthetic learning/demo only; salon and gym use the same
channel module. No live WhatsApp, Instagram, Google Business Profile, campaigns,
real customer data, outbound network, or production posture.

- Preview adapter: signed bounded JSON, strict provider-neutral normalized
  event, deterministic simulated receipt and status lookup, pure fail-closed
  eligibility contract. The fake receipt cache is process-local and is tested
  independently; it is NOT a delivery worker.
- Existing channel registry: offline owner registers provider=preview, a
  demo-prefixed account ID and exact branch. The API role cannot read registry
  directly. Its narrowly granted resolver returns only active connection ID
  matching authorized manager/owner scope and membership version.
- Authenticated local callback validates raw HMAC before decoding JSON; requires
  manager/owner session, origin and CSRF. Tenant/branch selectors are not
  authority. It is intentionally not an internet-facing provider webhook.
- Within one explicit transaction, account-scoped advisory lock serializes
  events, compares duplicate body hash, updates conversation and stores one
  inbox receipt plus manual-review outbox row. Identical retries return same
  receipt; changed bodies return 409. Acknowledgment follows commit.
- Assignee is initiating authorized manager/owner on first event. Conversation
  references are account-local, never linked to a telephone, email or other
  platform. Only synthetic references and enum event codes are persisted.
  Opt-out and explicit human request are sticky; earlier events cannot rewind
  last inbound time. Manual queue exposes the current suppression/takeover
  flags even when preview is disabled.
- Migration 0015 forces RLS; grants only insert/read and specific conversation
  updates, with tenant/branch predicates and composite record references.
  No API delete or outbox mutation; no automatic reply can leave the app.
- Pure eligibility checks connection, pauses, takeover, opt-out, cap, branch
  hours, booking suitability, time, purpose, consent and approval. Values are
  injected in unit tests; the running app retains a zero send cap.
  The 24-hour boundary is a synthetic roadmap scenario, not verified provider
  policy or permission to send.

## Verification

From repository root, run governance and Phase 0 tests. In api, run frozen
install, Ruff lint/format, pytest, offline migration compilation and actual
PostgreSQL upgrade + alembic check. Run RUN_DB_TESTS=1 pytest on provisioned
disposable DB, including tests/test_channel_preview.py. The new integration test
checks bad signature, branch/tenant isolation, foreign registered account,
deduplication, payload conflict, sticky opt-out, disabled connection and queue
access. Live-postgres test and migration round-trip remain required.

Rollback 0015 on disposable data only:
`uv run --no-sync alembic downgrade 0014_phase4_integrity`.
This drops the three preview tables (including staff queue history) and
resolver, not the original registry. Back up valuable data; prefer reviewed
forward migration. Disable preview by unsetting FAKE_CHANNEL_SECRET and
OUTBOUND_MODE=disabled; queue remains available to authenticated managers.

## Subsequent increment

See [dispatch](DISPATCH.md) for the synthetic worker and remaining live release
gates. This initial increment is unchanged except for later suppression and
queue linkage. Track overall acceptance in the Phase 5 tracker.
