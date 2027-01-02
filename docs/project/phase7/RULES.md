# 7.2 — Versioned human-review rules
GET /v1/operations/rules/{salon|gym|restaurant|cafe|hotel|trips}/audience
shows bounded candidates with explicit reasons. POST /rules/queue accepts rule and
trigger_id; POST /rules/tasks/{id}/review rechecks current conditions, never sends.
Rule versions, branch-local canonical request identity, occurrence uniqueness,
transaction lock and 7-day caps prevent duplicate work; 09:00–18:00 IST quiet hours.
Marketing requires CRM opt-in and enabled fake channel preview/unpaused control.
Service and supplier tasks are internal review only (no service permission inferred).
Hotel arrival and supplier expiry use staff-attested triggers; restaurant uses pending
quote and expiry; salon and café use attested intervals. No automatic scheduler,
external send, cross-branch identity matching or channel consent mapping. Refusal
is an attested stop; source channel opt-out cannot be attributed to CRM without
verified mapping, so no actual marketing dispatch is allowed. Membership purchase
and return facts stop work on review. Downgrade removes task history.
