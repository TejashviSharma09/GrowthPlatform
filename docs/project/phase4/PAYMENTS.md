# 4.4 Fake checkout and reconciliation only

No merchant onboarding, live hosted checkout, payment credentials or internet
calls: roadmap requires sold pilot approval first. Runtime remains disabled
unless private local .env sets CHECKOUT_MODE=fake and FAKE_CHECKOUT_SECRET
to a newly generated random 32+ character value. Never commit it. Existing
provider secrets remain rejected. Fake adapter yields deterministic order and
refund references, no checkout URL or card collection, no real money.

Migration 0013_checkout adds scoped verified inbox, receipt, review records.
POST /v1/payments/checkout with reservation_id and operation_key; amount
derived from the accepted quote's deposit, requires valid local hold or manual
diary reservation. Commits attempt before fake order recovery. Same operation
returns the same attempt; different key for same reservation is 409. One
logical deposit only; no installment or retry-charging of failed attempts.

POST /v1/payments/events: staff-authenticated synthetic callback (session,
Origin and CSRF), tenant and branch selectors; X-Demo-Signature HMAC-SHA256 hex
of exact raw JSON bytes with private fake secret. Body <=4096 bytes. Event:
event_id, merchant_ref, order_ref, kind (pending/captured/failed/unknown/
disputed/refund_settled/refund_unknown), amount_minor, currency,
payment_ref for capture/dispute/refund, refund_ref for refund events.
Not a real public provider webhook or hosted checkout. Never trust browser
success. Verified inbox inserted before applying effects, atomic commit
before response; same event ID/body replay no-op, new event ID with same
capture reference no duplicate receipt. Raw body never persisted. Wrong
merchant/order/amount/currency or conflicting capture creates assigned review.
Capture confirms valid local held inventory with receipt and booking journal
in one transaction. Late capture records funds and release/review; terminal
booking not reopened. Manual booking requires diary verification independently.
Late pending/failure cannot downgrade captured; dispute creates review.

POST /v1/payments/refunds with payment_id, operation_key, amount_minor;
locks attempt and reserves cumulative amount including unsettled refunds.
PATCH /v1/payments/refunds/{id} with status approved then submitted and
expected_version. No refund settlement via staff mutation; signed
refund_settled event must match order/payment/refund reference and amount.
Ambiguous refund uses refund_unknown; reserve amount pending reconciliation.
Failed before submission may release refund budget. No provider calls.

GET /v1/payments/reconcile (limit/offset) shows scoped attempts, refunds,
receipts and assigned review cases. Review daily manually; compare synthetic
provider event evidence, investigate unknowns and resolve review via
POST /v1/payments/review/{case_id}/resolve with resolution_ref (reference only,
not financial mutation). No live settlement feed, scheduler, external emails,
actual invoice, customer identity or automatic refund. No claim of PCI or
production readiness. Downgrade only disposable DB to 0012_capacity.
