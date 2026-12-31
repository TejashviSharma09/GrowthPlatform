# 4.3 Local capacity

Demo salon exclusive resources (chair, specialist), gym shared sessions.
Only use local allocation if this app controls all competing inventory writes.
Manual diary remains separate. No live integration or hotel stay allocation.

Before applying migration 0012_capacity on an existing disposable DB run
as local admin:
```bash
docker compose exec -T db psql -X -v ON_ERROR_STOP=1 -U local_admin -d growth \
  -c 'CREATE EXTENSION IF NOT EXISTS btree_gist WITH SCHEMA public;'
```
Fresh setup provisioner installs the trusted extension. No elevation for runtime.
Extension remains on downgrade; dropping it may break unrelated objects.

Create /v1/capacity/resources (label, cleanup_minutes) and /sessions
(label, starts_at, ends_at, capacity) with authorized tenant/branch selectors
and CSRF. GET /v1/capacity lists inventory. Request exclusive/shared reservation
via 4.2; POST /v1/capacity/{booking_id}/hold with expected_version and unique
resource_ids OR session_id. Quote quantity defines shared seats, never client count.
Exclusive intervals include cleanup; PostgreSQL exclusion prevents overlap,
multi-resource claims are all-or-nothing and ordered. Shared session uses
conditional UPDATE, exact interval matching, positive counts and limits.
A 15-minute hold cannot outlive slot start or quote expiry.

POST /v1/capacity/{id}/confirm with expected_version for zero-deposit hold.
For nonzero deposit, 4.4 verified capture is required. Staff manual booking
uses diary reference, not local inventory. POST /v1/capacity/expire bounded
SKIP LOCKED batch: explicit expired transition and release. Until swept,
expired holds conservatively block availability; never oversell.
Cancellation, expiration, completion, no-show and needs_review release once
in the same transaction; journal is the cancellation work record. No worker
or external side effect. No reschedule/reacquire of terminal reservation.
Downgrade only disposable DB to 0011_bookings; loses allocations/counters.
