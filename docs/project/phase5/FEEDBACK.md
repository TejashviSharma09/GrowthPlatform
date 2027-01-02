# 5.4 Feedback and Google review preview

Migration 0019 adds one feedback row per completed scoped reservation and fake
review drafts. Manager POST /v1/feedback/preview/reservations/{id}/link?site=...
issues a 15-minute HMAC-signed URL path for a completed synthetic reservation.
Use loopback API URL as a QR target on a local demo (QR image generation is
external/manual). Run API with --no-access-log to avoid recording capability
URLs. Never publish this loopback demo or expose tokens. A real QR deployment
requires a public HTTPS backend, token revocation/rate limits and reviewed
privacy/retention policy. Form is an accessible native HTML form, no JS or PII.
Five rating choices and a category. Token binds site+booking; scope derives
from registered site. Unique reservation row accepts identical replay and
rejects changed answers. Low scores <=3 appear in manager queue, with manual
resolution. All scores receive identical neutral public-review wording;
no incentives, coercion, or gating. External Google review link remains manual
until client-owned listing is verified; never infer a link.

Register demo-gbp-* as a preview account. POST /google-reviews imports a fake
review ID and rating (no raw text or author details), dedupes and produces
a fixed privacy-safe reply. Owner POST /google-reviews/{id}/approve then
POST /google-reviews/{id}/publish-preview simulates a result, always
published=false. The account must remain active. GET lists drafts. Actual
Business Profile access, OAuth, review fetching and sending are blocked pending
authorized client account and current provider requirements. No actual provider
receipt, real cost estimate, or pilot acceptance; zero real sends.

# Phase 5 exit

Synthetic deliverables for 5.1–5.4 prepared, with an additional end-to-end
PostgreSQL acceptance scenario in tests/test_phase5_acceptance.py. Run all unit/integration/CI and
browser checks, validate signed callbacks and duplicate events, policy expiry,
opt-out before dispatch, retries, takeover and disabled account. Rehearse
pause/resume and inspect durable history. Actual authorized provider test,
provider cost and receipts, current policy checks, production security,
retention, founder approval and Phase 0 commercial gate remain outstanding.
Use manual queue, not live automation. Do not mark COMPLETE until acceptance.
Downgrade 0019 -> 0018 removes feedback/review data on disposable DB only.
