# 4.5 Acceptance and exit

Phase 4 synthetic backend deliverables are prepared. Do not mark COMPLETE
until actual database/CI and founder review evidence is recorded. Phase 3
manual UX and commercial validation remain open. 0014 strengthens exact
receipt-to-capture FK and review assignee FK. No live checkout or deployment.

| Scenario | Automated test / expected result |
|---|---|
| Manual confirmation, stale cancellation, cross branch | test_manual_booking_and_cross_scope |
| Last available shared seat | test_last_shared_slot_race_and_release: one hold, one 409, release once |
| Exclusive cleanup overlap and partial rollback | test_exclusive_multi_resource_cleanup_and_conflict |
| Twenty identical checkout retries and twenty callback retries | test_checkout_twenty_retries_and_event_order_refunds: one attempt/receipt |
| Capture before pending, duplicate event with different ID | Same test: captured stays captured, one receipt |
| Wrong merchant, wrong amount, bad signature, changed event body | Same test: review cases or rejection |
| Partial refund, cap, approval, signed settlement, duplicate settlement | Same test |
| Payment after hold expires | test_capture_after_hold_expiry: receipt + release + review |
| Cancellation race with callback | test_cancellation_races_capture: one receipt and cancellation journal, no negative counter |
| Fake provider disabled and raw body integrity | test_checkout_settings/test_fake_gateway |
| Independent states | test_booking_states |

Run from api:
```bash
uv sync --frozen
uv run --no-sync ruff check .
uv run --no-sync ruff format --check .
uv run --no-sync alembic upgrade head
uv run --no-sync alembic check
uv run --no-sync pytest -v
RUN_DB_TESTS=1 uv run --no-sync pytest -v tests/test_phase4_acceptance.py
RUN_DB_TESTS=1 uv run --no-sync pytest -v
```

CI includes upgrade/downgrade/upgrade on a disposable database; btree_gist
must be preinstalled by local admin (see CAPACITY). Never downgrade valuable
data. 0014 can downgrade to 0013_checkout (constraints only). 0013 to 0012
drops inbox/receipts/review; 0012 to 0011 drops capacity/counters; 0011 to 0010
drops lifecycle records. Backup and reviewed forward migration otherwise.

Reconcile scoped review records daily; a signed fake capture confirms only
valid held local capacity, never a cancelled or expired booking. Outside
demo: real customer authorization/hosted checkout, merchant-provider account
mapping, external inventory adapters, actual settlement/refund feed and worker,
operational alerts, calendar UX, multi-service line items, taxes, signed paid
pilot and live security/restore rehearsal. Phase 5 may begin as synthetic
technical learning only after review. No claims of production acceptance.
