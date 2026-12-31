# 4.2 Reservation, payment attempt and refund lifecycle

Demo only; salon/gym. Manager/owner and CSRF on every mutation.
Migration 0011_bookings adds four scoped tables; financial state graphs are
separate from booking status. No payment can be captured or refunded by the
manual reservation API. A reservation starts from an accepted unexpired quote,
one reservation per quote, with UUID operation replay and stale version checks.

POST /v1/reservations with quote_id, operation_key, mode (manual/exclusive/shared),
starts_at, ends_at, venue_timezone (IANA). Times must be offset-aware instants;
store UTC and preserve timezone. Only manual confirmation is enabled here:
PATCH /v1/reservations/{id} with status confirmed, expected_version and
external_ref (staff verifies the diary). No real external availability call.
Cancel, complete, no_show, expire, needs_review through the same versioned
route; terminal states cannot reopen. GET list and GET /{id}/journal for
authorized branch. One durable journal row per transition, including cancellation.
Held/confirmed occupy local capacity in 4.3; no inventory claimed yet.

Payment attempt is one logical deposit per reservation in this demo. Refund
records are independent and contain approval and settlement references.
Financial mutation routes are introduced in 4.4, never by a browser success.
No hotels, provider integration, invoice, public booking or frontend.

Verify syntax, Ruff, migration 0011, PostgreSQL and pytest. Downgrade ONLY
empty disposable DB to 0010_quotes; drops booking/financial records. Next 4.3.
