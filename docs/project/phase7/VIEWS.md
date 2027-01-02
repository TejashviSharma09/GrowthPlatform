# 7.3 — Staff, manager, owner views
Existing /staff login and tenant/branch selectors expose three new views. The server
checks role on each request; staff see only personal/unassigned open work, managers
see branch counts and pending approvals, owners see monetary and cohort metrics.
SQL aggregates use rolling elapsed days, 7-day lead maturity and 30-day repeat
observation; response time excludes generic acknowledgements (elapsed, not staffed,
minutes). Attendance conversion is per eligible lead; no-show is per reservation.
Cash uses receipt/refund events, not quote/deposit estimates. Report detail supports
period/cohort filters and bounded pagination. Digest is deterministic on demand; no
Sunday job or LLM is scheduled. Task 7.4 adds staff-attested time logging and sums minutes by source; source-filtered
ad spend is unavailable without verified campaign attribution. Manual reconcile
before reporting; last sync is the latest received event in the filtered period.
Repeat uses synthetic branch-local email equivalence, not a global customer identity.
