# Task 2.5 — non-SQL isolation, audit and privacy

No Redis, Qdrant, messaging, storage, or queue service enabled. The pure
contracts in security/boundaries.py are inputs to future adapters, not
production integrations: per-tenant/branch/member/access-version cache keys,
server-generated exact vector filters, job reauthorization with current
membership/version and consent, short-lived HMAC resource references.
Signed references must be checked with fresh scope on download; no public
bucket or download endpoint. No provider webhook or upload route: reject
until provider signatures, registered account mapping, replay ledger,
content scanning and quarantine are implemented.

Migration 0006_audit_append grants INSERT only to growth_app; forced RLS
limits it to exact scoped membership, tenant, branch and fixed read event.
The branch context endpoint appends an event in the same transaction.
Owner-maintenance access is restricted to offline operations. No raw request
body, credential, customer message or arbitrary reason text is recorded.
No runtime SELECT/UPDATE/DELETE on audit_events. Auth changes are currently
offline operator actions; durable privileged identity audit is a live gate.

API has strict host allowlist, no-store, no-sniff, no-referrer, frame/base
restrictions and generic validation errors. Interactive Swagger UI disabled
because scripts are blocked; /openapi.json remains available. Browser
same-origin forwarding, TLS, frontend CSP and real secret manager are future
release requirements. Do not expose the localhost service externally.

| Data | Purpose | Local retention / owner |
|---|---|---|
| Synthetic credentials and TOTP | Local identity learning | Offline operator removes after exercise |
| Opaque session/recovery hashes | Access and reset | 8h/15m expiry; operator purge |
| Rate buckets | Abuse cap | Older than two windows removed during attempts |
| Scope and audit IDs | Accountability | Retain through exercise, offline review and delete synthetic fixture |
| Business/customer/AI data | None now | Not authorized |

Synthetic deletion exercise covers originals, vectors, queued jobs, exports
and caches across versions; tenant-scoped tombstones are reapplied after a
simulated restore. It does not remove real records or run backups. Before
live data, define actual categories, lawful purpose, consent/contact route,
processors, retention and deletion owner with qualified review; implement
durable deletion tombstones and restore verification. Do not collect
government IDs, card or health records. No outbound actions in this phase.
