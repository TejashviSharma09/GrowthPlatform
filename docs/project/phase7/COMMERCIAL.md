# 7.4 — Optional commercial preview modules
All endpoints under /v1/operations/commercial, authenticated branch scope. No live
outbound, purchases, reward money transfers or AI forecasts. Owner approves promotions
and purchase drafts. All quantities/points are integers; local currency INR minor units.

- Loyalty: earn 1 point per INR 100 verified receipt (separate referral bonus);
  canonical branch-local request identity prevents self-referral. Operation keys and
  receipt-kind uniqueness prevent duplicate accrual. Serialize debit/reconciliation,
  deny overspend; any settled refund fully reverses associated rewards, even after
  redemption (negative balance blocks later spend). Expiry is manual account debit,
  not automated per-lot expiration. Reconcile explicit endpoint and before debit.
- Campaign: frozen canonical request ID audience, rights reference, test customer,
  template, cost per target and stop date. Owner approval; preview reruns suppression
  and global pause. Never sends; no creative rights verification or ad platform billing.
- Inventory: products in integer each/g/ml, batch openings, receipts, usage, waste and
  physical counts. kg/l quantities normalize to g/ml; per-serving usage multiplier.
  Latest count discrepancy only when no newer movements. Negative expected quantity
  reveals discrepancy, not auto-adjustment. Purchase draft requires owner approval and
  never orders. API batch import clients can replay operation keys.
- Forecast: 56 complete UTC days, 7-day held-out MAE prior-week versus four-week
  weekday mean; choose candidate only if strictly better. Sparse series uses manual
  rules. Max held-out absolute error is descriptive uncertainty, not confidence.
  Missing sync coverage can invalidate forecast; review ledger before using.
Downgrade discards commercial preview history. Backup before rollback.

- Staff time: append staff-attested minutes to existing scoped lead using
  POST /staff-time. Staff may record assigned work only; manager/owner may record
  their own work on any lead in branch. The owner report sums recorded minutes;
  no surveillance, timesheet inference or payroll claim.
