# Phase 7 • Customer retention, business intelligence and operations

**Pilot minimum** — Record outcomes, show overdue work and give the owner a reconciled report. Add scheduled promotions only after staff reliably record completion and permission.

## 7.1 Create an event and outcome ledger

Capture tenant, branch, event ID, entity ID, event type, source, source reference, occurred and received time, currency, amount, actor and workflow version. Use unique source event keys. Preserve corrections as linked reversal or adjustment events. Keep personally identifying data in separately controlled records.

Track `lead.created`, `lead.contacted`, `quote.sent`, `booking.confirmed`, `visit.completed`, `payment.captured`, `payment.refunded`, `contact.opted_out` and pack-specific outcomes. A booking, a deposit and a visit describe different events. Reconcile imported and local transactions by verified reference before summing.

## 7.2 Implement a small rules engine

Every rule needs a trigger, eligibility query, delay, quiet hours, purpose, template, stop conditions, approval requirement, frequency cap and owner. Build a dry-run audience showing inclusion and exclusion reasons. Deduplicate by tenant, rule version, customer and trigger occurrence. Recheck conditions when the task runs.

| Pack | Example trigger | Next step | Stop immediately when |
|---|---|---|---|
| Salon | Agreed service interval elapsed | Offer a rebooking option | Future booking or refusal |
| Gym | Attended trial yesterday | Staff reviews a membership follow-up | Membership purchased |
| Restaurant | Party quote pending for two days | Call task before venue hold expires | Declined, booked or expired |
| Café | Repeat order interval elapsed | Preview a loyalty reminder | Recent return or exhausted budget |
| Hotel | Confirmed arrival approaching | Offer verified check-in details | Reservation changed or cancelled |
| Trips | Supplier quote near expiry | Ask staff to refresh price | Supplier withdrawn or paid |

A revoked permission stops applicable outbound messaging for every pack. For reminders already promised to a customer, verify purpose separately. A global pause must prevent sends regardless of rule state.

## 7.3 Build three views

- **Staff** — My due work, unassigned requests, callback context, escalation and one-tap outcome recording.
- **Manager** — Branch workload, missed appointments, capacity, failed sends, complaint resolution and approvals.
- **Owner** — Qualified enquiries, conversions, net receipts, staff time, campaign spend and unresolved issues by source and period.

| Metric | Definition | Common error |
|---|---|---|
| Response time | Median and p90 from enquiry to first meaningful response, label business-hour treatment | Counting a generic acknowledgement |
| Conversion | Distinct eligible leads with verified outcome divided by eligible leads in a mature cohort | Mixing new leads with older sales |
| No-show rate | No-shows divided by attended plus no-shows | Counting cancelled or future visits |
| Repeat rate | Customers returning within the window divided by customers with full observation time | Ignoring immature cohorts |
| Net collections | Captured amounts less refunds for the reporting basis | Counting deposits twice |
| Unresolved rate | Mature leads without outcome divided by mature leads | Treating unknown as lost |

Display denominator, time zone, source coverage and last sync. Return “insufficient data” for zero denominators. For a Sunday owner digest, compute totals in SQL, link every figure to the filtered records and let the language model summarise only those figures.

## 7.4 Optional commercial modules

- **Loyalty / referrals** — Append earned, redeemed, reversed and expired entries. Prevent concurrent overspend and self-referrals. Reverse rewards consistently after refunds.
- **Campaigns** — Review audience count, estimated cost, creative rights, test recipient and stop date. Freeze an approved version. Rerun suppression checks on dispatch.
- **Inventory** — Import product IDs, units, batches and movements. Normalise recipe quantities. Compare opening + receipts − usage − waste against counts. Show discrepancies before recommending reorder. Require approval for purchasing.
- **Forecasts** — Compare against a simple prior-week or seasonal baseline on held-out dates. Report error and uncertainty. Retain rules when data is sparse or the model adds no measurable value.

**Exit test** — Seed 10 qualified leads, of which 4 were booked. Mark 3 attended, 1 as a no-show and the other 6 leads lost. With all outcomes known, attendance conversion is 30% and no-show rate is 25%. Verify the daily report matches, the paid member leaves the follow-up queue and replaying events changes no totals.

---

[Start here](00_Start_Here.md) · [Previous guide](09_Phase_6_AI_and_Qdrant.md) · [Next guide](11_Phase_8_Testing_and_CI.md)
