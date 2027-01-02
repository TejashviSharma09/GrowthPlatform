# 5.1 — Preview dispatch increment

Local synthetic salon/gym only. Migration 0016 adds tenant control, recorded
synthetic conversation permission, delivery ledger and append-only state history.
A manager approves one manual-review item with a logical operation key; retries
match the original request or conflict. Owners can pause/resume the tenant and
record separate service/marketing consent and template evidence. Managers claim
a conversation for manual takeover; only its assignee or owner may resume it.
Opt-out is sticky and immediately suppresses queued/retry jobs.

The operator-triggered bounded dispatch endpoint is the worker entry point
(no unattended scheduler or service-account credentials). It serializes tenant
budget updates and locks the account before checking current policy. All effects
are local synthetic DB writes, never external calls in transactions.
The global switch PREVIEW_DISPATCH_ENABLED defaults false, tenant pause defaults
true, PREVIEW_DAILY_CAP defaults zero and counts simulated attempts across branches
per UTC day. MAX_DAILY_SENDS stays zero. Branch hours are existing synthetic
hours; only generic enquiries/marketing simulations are eligible, NOT booking
confirmations. Approved synthetic templates and consent are operator evidence,
not Meta approval. Real booking state binding is deferred until authorized live work.

Endpoints under /v1/channels/preview (all scoped session and CSRF for writes):
- PUT /tenant-pause (owner), {paused: true/false}
- PUT /conversations/{id}/permission (owner), purpose-separated consent/template booleans and demo evidence ref
- PUT /conversations/{id}/takeover, {enabled: true/false}
- POST /outbox/{id}/approve, {logical_key, purpose, scenario}
- POST /dispatch, bounded batch; GET /deliveries and /deliveries/{id}/history
- POST /deliveries/{id}/close-review: terminal manual closure, never replay ambiguity.

Simulated success records deterministic receipt; temporary failure retry delays
15/30 seconds plus 0–6 seconds jitter; maximum 3 attempts. Invalid credentials or
policy rejection pause the tenant. Ambiguous outcome has no verified receipt and
requires human closure. Record history and use queue for staff fallback.
No actual provider status lookup, cross-branch service account, live approval,
metrics exporter, data retention automation or scheduler is claimed. DB/CI and
operator acceptance remain required; delete preview data only on disposable DB.
Downgrade 0016 to 0015 drops dispatch data and control history.
